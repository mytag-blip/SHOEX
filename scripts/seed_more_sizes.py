"""
Add the full size run (38-44) to every colorway of every product.

- Only INSERTS sizes that are missing; existing variants (stock, price, SKU) are never changed.
- New sizes of a colorway copy that colorway's price_override (e.g. a limited colour costs more).
- Stock is deterministic per (SKU, colour, size) so re-running gives the same numbers, with a few
  low-stock and sold-out sizes so the storefront shows realistic availability.
- Idempotent: running it again adds nothing.

Usage:
    python scripts/seed_more_sizes.py            # uses the configured database (SHOEX_DB / DATABASE_URL)
    python scripts/seed_more_sizes.py --dry-run  # only print what would be added
"""
from __future__ import annotations

import hashlib
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session, selectinload  # noqa: E402

SIZE_RUN = ["38", "39", "40", "41", "42", "43", "44"]


def _color_code(color: str) -> str:
    """'Cam Neon' -> 'CN', 'Đỏ Trắng Đen Chicago' -> 'DTDC' (ASCII initials for the variant SKU)."""
    text = color.replace("Đ", "D").replace("đ", "d")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return "".join(word[0] for word in text.split() if word).upper() or "CLR"


def _stock_for(sku: str, color: str, size: str) -> int:
    """Deterministic stock: mostly 6-30 pairs, ~1 in 9 sizes low (1-3) and ~1 in 14 sold out."""
    n = int(hashlib.md5(f"{sku}|{color}|{size}".encode("utf-8")).hexdigest(), 16)
    bucket = n % 14
    if bucket == 0:
        return 0
    if bucket in (1, 2):
        return 1 + n % 3
    return 6 + n % 25


def add_missing_sizes(db: Session, dry_run: bool = False) -> list[tuple[str, str, str, int]]:
    from app.models.product import Product, ProductVariant

    products = db.scalars(select(Product).options(selectinload(Product.variants))).unique().all()
    taken_skus = {v for v in db.scalars(select(ProductVariant.variant_sku)).all() if v}
    added: list[tuple[str, str, str, int]] = []

    for product in products:
        by_color: dict[str, list[ProductVariant]] = {}
        for v in product.variants:
            by_color.setdefault(v.color, []).append(v)
        for color, variants in by_color.items():
            have = {v.shoe_size for v in variants}
            price_override = next((v.price_override for v in variants if v.price_override is not None), None)
            for size in SIZE_RUN:
                if size in have:
                    continue
                stock = _stock_for(product.sku, color, size)
                base_sku = f"{product.sku}-{size}-{_color_code(color)}"
                variant_sku, n = base_sku, 2
                while variant_sku in taken_skus:
                    variant_sku, n = f"{base_sku}{n}", n + 1
                taken_skus.add(variant_sku)
                added.append((product.sku, color, size, stock))
                if not dry_run:
                    db.add(
                        ProductVariant(
                            product_id=product.product_id,
                            variant_sku=variant_sku,
                            shoe_size=size,
                            color=color,
                            stock=stock,
                            price_override=price_override,
                            is_active=True,
                        )
                    )
    if not dry_run:
        db.commit()
    return added


def main() -> None:
    from app.core.database import SessionLocal

    dry_run = "--dry-run" in sys.argv[1:]
    with SessionLocal() as db:
        added = add_missing_sizes(db, dry_run=dry_run)
    for sku, color, size, stock in added:
        print(f"{'[dry-run] ' if dry_run else ''}+ {sku} | {color} | Size {size} | {stock} đôi")
    print(f"{'Sẽ thêm' if dry_run else 'Đã thêm'} {len(added)} biến thể size mới.")


if __name__ == "__main__":
    main()
