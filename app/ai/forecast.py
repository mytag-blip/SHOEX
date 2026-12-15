"""
Demand forecasting & restock alerts for SHOEX.

Sales per size/colour variant are sparse (a few pairs a week spread over ~400 variants), so forecasting
each variant directly would predict zeros. We use the top-down approach common in retail:

1. Weekly pairs sold per PRODUCT (non-cancelled orders, from order_details) over the last HISTORY_WEEKS.
2. One-off bulk orders are clipped (a week above 3x the median selling week counts as that cap), then
   the weekly demand is forecast with the method that won the backtest among: damped Holt linear
   smoothing, the 4-week moving average, and their average (ensemble).
3. Split the product forecast to its variants by each variant's sales share, smoothed with a Bayesian
   prior (the shop-wide size curve x even colour split), so variants that never sold still get demand.
4. Compare with stock: weeks of cover, stock-out risk and a suggested reorder quantity
   (cover LEAD_TIME_WEEKS + SAFETY_WEEKS of demand).

backtest() replays the last weeks (forecast week t from weeks < t), reports each method's MAE against the
naive "same as last week" baseline and picks the best one, so the method is chosen by data, not by hand.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

HISTORY_WEEKS = 16
LEAD_TIME_WEEKS = 2  # supplier delivery time
SAFETY_WEEKS = 1
ALPHA, BETA, PHI = 0.5, 0.2, 0.85  # Holt level / trend smoothing, trend damping
PRIOR_STRENGTH = 3.0  # pseudo-sales given to the size-curve prior when splitting to variants


METHODS = ("holt", "mean4", "ensemble")


def clip_outliers(series: list[float]) -> list[float]:
    positives = sorted(x for x in series if x > 0)
    if not positives:
        return list(series)
    median = positives[len(positives) // 2]
    cap = max(3.0, 3.0 * median)
    return [min(x, cap) for x in series]


def forecast_weekly(series: list[float], method: str, horizon: int = 1) -> float:
    clean = clip_outliers(series)
    if not clean:
        return 0.0
    mean4 = sum(clean[-4:]) / len(clean[-4:])
    if method == "mean4":
        return mean4
    holt = holt_forecast(clean, horizon)
    return holt if method == "holt" else (holt + mean4) / 2


def _week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def holt_forecast(series: list[float], horizon: int = 1) -> float:
    """Damped Holt linear smoothing; returns the average forecast per week over `horizon` weeks (>= 0)."""
    if not series:
        return 0.0
    level, trend = series[0], 0.0
    for y in series[1:]:
        prev_level = level
        level = ALPHA * y + (1 - ALPHA) * (prev_level + PHI * trend)
        trend = BETA * (level - prev_level) + (1 - BETA) * PHI * trend
    total, damp = 0.0, 0.0
    for h in range(1, horizon + 1):
        damp += PHI ** h
        total += level + damp * trend
    return max(total / horizon, 0.0)


def _weekly_sales(db: Session, weeks: int) -> tuple[list[date], dict[int, list[float]], Counter, Counter]:
    """(week starts, product_id -> pairs per week, variant_id -> pairs, size -> pairs)."""
    from app.models import Order, OrderDetail, ProductVariant

    this_week = _week_start(datetime.now().date())
    week_starts = [this_week - timedelta(weeks=weeks - 1 - i) for i in range(weeks)]
    first = datetime.combine(week_starts[0], datetime.min.time())
    rows = db.execute(
        select(Order.created_at, ProductVariant.product_id, OrderDetail.variant_id, ProductVariant.shoe_size,
               OrderDetail.quantity)
        .join(OrderDetail, OrderDetail.order_id == Order.order_id)
        .join(ProductVariant, ProductVariant.variant_id == OrderDetail.variant_id)
        .where(Order.status != "Cancelled", Order.created_at >= first)
    ).all()
    index = {w: i for i, w in enumerate(week_starts)}
    per_product: dict[int, list[float]] = defaultdict(lambda: [0.0] * weeks)
    per_variant: Counter = Counter()
    per_size: Counter = Counter()
    for created, product_id, variant_id, size, qty in rows:
        i = index.get(_week_start(created.date()))
        if i is None:
            continue
        per_product[product_id][i] += qty
        per_variant[variant_id] += qty
        per_size[size] += qty
    return week_starts, dict(per_product), per_variant, per_size


def build_forecast(db: Session, horizon_weeks: int = 4) -> dict[str, Any]:
    from app.models import Product

    evaluation = backtest(db)
    method = evaluation.get("best_method", "ensemble")
    week_starts, per_product, per_variant, per_size = _weekly_sales(db, HISTORY_WEEKS + 1)
    week_starts = week_starts[:-1]
    per_product = {pid: s[:-1] for pid, s in per_product.items()}  # the current week is incomplete
    products = db.scalars(
        select(Product).options(selectinload(Product.variants)).where(Product.is_active == True)  # noqa: E712
    ).unique().all()
    total_size = sum(per_size.values()) or 1
    size_share = {s: (per_size[s] + 1) / (total_size + len(per_size) + 1) for s in per_size}

    product_rows, variant_rows = [], []
    for p in products:
        series = per_product.get(p.product_id, [0.0] * HISTORY_WEEKS)
        weekly = forecast_weekly(series, method, horizon=horizon_weeks)
        variants = [v for v in p.variants if v.is_active]
        colors = {v.color for v in variants} or {""}
        prior = {v.variant_id: size_share.get(v.shoe_size, 1 / 7) / len(colors) for v in variants}
        prior_total = sum(prior.values()) or 1
        sold = {v.variant_id: per_variant.get(v.variant_id, 0) for v in variants}
        sold_total = sum(sold.values())
        stock_total = sum(v.stock for v in variants)
        product_rows.append({
            "product": p, "history": series, "weekly_forecast": round(weekly, 2),
            "sold_16w": int(sum(series)), "stock": stock_total,
            "cover_weeks": round(stock_total / weekly, 1) if weekly > 0.01 else None,
            "spark_max": max(series) or 1,
        })
        for v in variants:
            share = (sold[v.variant_id] + PRIOR_STRENGTH * prior[v.variant_id] / prior_total) / (sold_total + PRIOR_STRENGTH)
            demand_week = weekly * share
            need = demand_week * (LEAD_TIME_WEEKS + SAFETY_WEEKS)
            cover = v.stock / demand_week if demand_week > 0.01 else None
            reorder = max(0, math.ceil(demand_week * (LEAD_TIME_WEEKS + SAFETY_WEEKS + horizon_weeks) - v.stock))
            if v.stock == 0 and sold[v.variant_id] > 0:
                reorder = max(reorder, 2)  # it sold before: bring back a minimum pair run
            if v.stock == 0 and (sold[v.variant_id] > 0 or demand_week >= 0.05):
                level, label = 3, "Hết hàng"
            elif v.stock < need:
                level, label = 2, "Sắp hết"
            elif cover is not None and cover > 52:
                level, label = 0, "Tồn nhiều"
            else:
                level, label = 1, "Ổn"
            variant_rows.append({
                "product": p, "variant": v, "demand_week": round(demand_week, 2), "sold_16w": sold[v.variant_id],
                "cover_weeks": round(cover, 1) if cover is not None else None, "reorder": reorder if level >= 2 else 0,
                "level": level, "label": label,
            })

    variant_rows.sort(key=lambda r: (-r["level"], -r["demand_week"]))
    product_rows.sort(key=lambda r: -r["weekly_forecast"])
    alerts = [r for r in variant_rows if r["level"] >= 2]
    return {
        "weeks": [w.strftime("%d/%m") for w in week_starts],
        "products": product_rows,
        "variants": variant_rows,
        "alerts": alerts,
        "summary": {
            "out_of_stock": sum(1 for r in variant_rows if r["level"] == 3),
            "low_stock": sum(1 for r in variant_rows if r["level"] == 2),
            "overstock": sum(1 for r in variant_rows if r["level"] == 0),
            "reorder_units": sum(r["reorder"] for r in alerts),
            "forecast_4w": round(sum(r["weekly_forecast"] for r in product_rows) * horizon_weeks, 1),
        },
        "params": {"history_weeks": HISTORY_WEEKS, "lead_time": LEAD_TIME_WEEKS, "safety": SAFETY_WEEKS,
                   "alpha": ALPHA, "beta": BETA, "phi": PHI, "horizon": horizon_weeks, "method": method},
        "backtest": evaluation,
    }


def backtest(db: Session, test_weeks: int = 6) -> dict[str, Any]:
    """Rolling one-week-ahead forecasts per product over the last `test_weeks` complete weeks."""
    _weeks, per_product, _v, _s = _weekly_sales(db, HISTORY_WEEKS + 1)
    errors = {m: 0.0 for m in METHODS}
    naive_err = 0.0
    n = 0
    for series in per_product.values():
        history = series[:-1]  # drop the current, incomplete week
        for t in range(len(history) - test_weeks, len(history)):
            if t < 2:
                continue
            past, actual = history[:t], history[t]
            for m in METHODS:
                errors[m] += abs(forecast_weekly(past, m) - actual)
            naive_err += abs(past[-1] - actual)
            n += 1
    if n == 0:
        return {"points": 0, "best_method": "ensemble"}
    mae = {m: round(e / n, 3) for m, e in errors.items()}
    best = min(mae, key=mae.get)
    naive = round(naive_err / n, 3)
    return {
        "points": n,
        "mae": mae,
        "mae_naive": naive,
        "best_method": best,
        "improvement_vs_naive": round((1 - mae[best] / naive) * 100, 1) if naive else None,
    }
