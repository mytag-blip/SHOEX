"""
Hybrid product recommender for SHOEX ("Có thể bạn thích" / "Gợi ý cho bạn").

score(a, b) = W_CONTENT * content_similarity(a, b) + W_COPURCHASE * copurchase(a, b) + W_POPULARITY * popularity(b)

- Content-based: 0.5 * TF-IDF cosine (name, description, colourways) + 0.3 * same category
  + 0.1 * same brand + 0.1 * price closeness — explainable features a shopper also uses.
- Collaborative (item-item): how often two products are bought by the same customer / in the same order,
  normalised to 0..1 (from order_details, cancelled orders ignored).
- Popularity: log-scaled sold_count, a small tie-breaker so new visitors still see best sellers.

The model is rebuilt from the database at most every CACHE_SECONDS (26 products / a few hundred order
lines take a few milliseconds). evaluate() measures HitRate@K with leave-one-out on customers that
bought at least 2 different products.
"""
from __future__ import annotations

import math
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.preprocessor import clean_order_text
from app.core.logging_config import logger

# Personalised "Gợi ý cho bạn" (needs purchase history) and "Có thể bạn thích" on a product page
W_CONTENT = 0.55
W_COPURCHASE = 0.35
W_POPULARITY = 0.10
SIMILAR_WEIGHTS = (0.80, 0.12, 0.08)  # product page: mostly "shoes like this one"
CONTENT_FEATURE_WEIGHTS = {"text": 0.5, "category": 0.3, "brand": 0.1, "price": 0.1}
CACHE_SECONDS = 600


@dataclass
class RecommenderModel:
    product_ids: list[int]
    content_sim: np.ndarray
    copurchase: np.ndarray
    popularity: np.ndarray
    baskets: dict[int, set[int]] = field(default_factory=dict)  # user_id -> product ids bought
    co_raw: np.ndarray | None = None  # un-normalised co-purchase counts (for leave-one-out evaluation)
    built_at: float = field(default_factory=time.time)

    def index(self, product_id: int) -> int | None:
        try:
            return self.product_ids.index(product_id)
        except ValueError:
            return None

    def scores_for(
        self,
        seed_ids: list[int],
        copurchase: np.ndarray | None = None,
        weights: tuple[float, float, float] = (W_CONTENT, W_COPURCHASE, W_POPULARITY),
    ) -> np.ndarray:
        rows = [i for i in (self.index(pid) for pid in seed_ids) if i is not None]
        if not rows:
            return self.popularity.copy()
        co_matrix = self.copurchase if copurchase is None else copurchase
        content = self.content_sim[rows].mean(axis=0)
        co = co_matrix[rows].mean(axis=0)
        w_content, w_co, w_pop = weights
        return w_content * content + w_co * co + w_pop * self.popularity

    def recommend(
        self,
        seed_ids: list[int],
        k: int = 4,
        exclude: set[int] | None = None,
        copurchase: np.ndarray | None = None,
        weights: tuple[float, float, float] = (W_CONTENT, W_COPURCHASE, W_POPULARITY),
    ) -> list[tuple[int, float]]:
        scores = self.scores_for(seed_ids, copurchase, weights)
        skip = set(seed_ids) | (exclude or set())
        ranked = sorted(
            ((pid, float(scores[i])) for i, pid in enumerate(self.product_ids) if pid not in skip),
            key=lambda x: x[1],
            reverse=True,
        )
        return ranked[:k]


_lock = threading.Lock()
_cache: dict[int, RecommenderModel] = {}  # one model per database engine


def _product_text(p: Any) -> str:
    colors = " ".join(sorted({v.color for v in p.variants if v.is_active}))
    return clean_order_text(f"{p.name} {colors} {p.description}")


def _content_similarity(products: list[Any]) -> np.ndarray:
    n = len(products)
    texts = [_product_text(p) for p in products]
    text_sim = cosine_similarity(TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1).fit_transform(texts))
    category = np.array([[1.0 if a.category_id == b.category_id else 0.0 for b in products] for a in products])
    brand = np.array([[1.0 if a.brand.lower() == b.brand.lower() else 0.0 for b in products] for a in products])
    prices = np.array([float(p.base_price) for p in products])
    # 1 when prices are equal, 0 when one is >= 2x the other
    ratio = np.minimum.outer(prices, prices) / np.maximum(np.maximum.outer(prices, prices), 1.0)
    price = np.clip((ratio - 0.5) / 0.5, 0.0, 1.0)
    w = CONTENT_FEATURE_WEIGHTS
    sim = w["text"] * text_sim + w["category"] * category + w["brand"] * brand + w["price"] * price
    np.fill_diagonal(sim, 0.0)
    return sim if n else np.zeros((0, 0))


def build_model(db: Session) -> RecommenderModel:
    from app.models import Order, OrderDetail, Product, ProductVariant

    products = db.scalars(
        select(Product)
        .options(selectinload(Product.variants), selectinload(Product.category))
        .where(Product.is_active == True)  # noqa: E712
        .order_by(Product.product_id)
    ).unique().all()
    ids = [p.product_id for p in products]
    n = len(ids)
    if n == 0:
        return RecommenderModel([], np.zeros((0, 0)), np.zeros((0, 0)), np.zeros(0))
    pos = {pid: i for i, pid in enumerate(ids)}

    content = _content_similarity(products)

    rows = db.execute(
        select(Order.order_id, Order.user_id, ProductVariant.product_id)
        .join(OrderDetail, OrderDetail.order_id == Order.order_id)
        .join(ProductVariant, ProductVariant.variant_id == OrderDetail.variant_id)
        .where(Order.status != "Cancelled")
    ).all()
    baskets: dict[Any, set[int]] = defaultdict(set)
    user_baskets: dict[int, set[int]] = defaultdict(set)
    for order_id, user_id, product_id in rows:
        if product_id in pos:
            baskets[("u", user_id) if user_id else ("o", order_id)].add(product_id)
            if user_id:
                user_baskets[user_id].add(product_id)
    co_raw = np.zeros((n, n))
    for basket in baskets.values():
        co_raw += _pair_counts(basket, pos, n)
    co = co_raw / co_raw.max() if co_raw.max() > 0 else co_raw.copy()

    sold = np.array([math.log1p(max(p.sold_count or 0, 0)) for p in products], dtype=float)
    popularity = sold / sold.max() if sold.max() > 0 else sold

    return RecommenderModel(ids, content, co, popularity, dict(user_baskets), co_raw=co_raw)


def _pair_counts(basket: set[int], pos: dict[int, int], n: int) -> np.ndarray:
    counts = np.zeros((n, n))
    items = [pos[pid] for pid in basket if pid in pos]
    for a in items:
        for b in items:
            if a != b:
                counts[a, b] += 1.0
    return counts


def get_model(db: Session, force: bool = False) -> RecommenderModel:
    key = id(db.get_bind())
    with _lock:
        cached = _cache.get(key)
        if force or cached is None or time.time() - cached.built_at > CACHE_SECONDS:
            started = time.perf_counter()
            cached = build_model(db)
            _cache[key] = cached
            logger.info(
                "Recommender rebuilt: %s products in %.1f ms", len(cached.product_ids), (time.perf_counter() - started) * 1000
            )
        return cached


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def similar_products(db: Session, product_id: int, k: int = 4) -> list[Any]:
    """'Có thể bạn thích' on the product page."""
    from app.models import Product

    model = get_model(db)
    ranked = model.recommend([product_id], k=k, weights=SIMILAR_WEIGHTS)
    return _load(db, Product, [pid for pid, _ in ranked])


def recommend_for_user(db: Session, user_id: int, k: int = 4) -> list[Any]:
    """'Gợi ý cho bạn' on the home page, from everything the customer bought before."""
    from app.models import Product

    model = get_model(db)
    bought = sorted(model.baskets.get(user_id, set()))
    if not bought:
        return []
    ranked = model.recommend(bought, k=k)
    return _load(db, Product, [pid for pid, _ in ranked])


def _load(db: Session, product_cls: Any, ids: list[int]) -> list[Any]:
    if not ids:
        return []
    found = {
        p.product_id: p
        for p in db.scalars(
            select(product_cls).options(selectinload(product_cls.variants), selectinload(product_cls.category))
            .where(product_cls.product_id.in_(ids))
        ).unique().all()
    }
    return [found[i] for i in ids if i in found]


def evaluate(db: Session, k: int = 5) -> dict[str, Any]:
    """
    Leave-one-out HitRate@k on customers with >= 2 purchased products, vs a popularity baseline.
    For each test the customer's own basket is removed from the co-purchase counts first, so the
    held-out product can only be found through other customers' behaviour and product content.
    """
    from app.models import Product

    model = get_model(db)
    pos = {pid: i for i, pid in enumerate(model.product_ids)}
    n = len(model.product_ids)
    categories = dict(db.execute(select(Product.product_id, Product.category_id)).all())
    co_raw = model.co_raw if model.co_raw is not None else np.zeros((n, n))
    popular = [pid for pid, _ in sorted(zip(model.product_ids, model.popularity), key=lambda x: x[1], reverse=True)]
    hits = baseline_hits = trials = 0
    for basket in model.baskets.values():
        if len(basket) < 2:
            continue
        without_user = co_raw - _pair_counts(basket, pos, n)
        co_norm = without_user / without_user.max() if without_user.max() > 0 else without_user
        for held_out in basket:
            seeds = sorted(basket - {held_out})
            top = [pid for pid, _ in model.recommend(seeds, k=k, copurchase=co_norm)]
            top_pop = [pid for pid in popular if pid not in seeds][:k]
            hits += held_out in top
            baseline_hits += held_out in top_pop
            trials += 1
    recommended: set[int] = set()
    for pid in model.product_ids:
        recommended.update(r[0] for r in model.recommend([pid], k=k, weights=SIMILAR_WEIGHTS))
    same_category = []
    for pid in model.product_ids:
        cat = categories.get(pid)
        top = [r[0] for r in model.recommend([pid], k=4, weights=SIMILAR_WEIGHTS)]
        same_category.append(sum(categories.get(t) == cat for t in top) / max(len(top), 1))
    return {
        "k": k,
        "trials": trials,
        "hit_rate": round(hits / trials, 3) if trials else None,
        "baseline_hit_rate": round(baseline_hits / trials, 3) if trials else None,
        "customers": sum(1 for b in model.baskets.values() if len(b) >= 2),
        "products": n,
        "coverage": round(len(recommended) / n, 3) if n else 0,
        "same_category_rate": round(float(np.mean(same_category)), 3) if same_category else 0,
        "weights": {"content": W_CONTENT, "copurchase": W_COPURCHASE, "popularity": W_POPULARITY},
    }
