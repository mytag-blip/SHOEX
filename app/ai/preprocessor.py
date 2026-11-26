"""
Text preprocessing and product_description builder for SHOEX Order Priority AI.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any


def clean_order_text(text: str | None) -> str:
    """
    Normalize product_description text before passing to TfidfVectorizer / CountVectorizer.
    Preserves Vietnamese diacritics and key alphanumeric tokens (e.g. sizes, quantities, VIP).
    """
    if not text:
        return ""
    normalized = unicodedata.normalize("NFC", str(text)).lower()
    # Replace punctuation/symbols with spaces while keeping Vietnamese letters and digits
    normalized = re.sub(r"[^\w\sàáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def build_product_description_from_items(
    items: list[dict[str, Any]],
    total_amount: float | int,
    customer_note: str | None = None,
) -> str:
    """
    Synthesize a standardized ASM-compatible product_description string when a customer
    places an order from the SHOEX shopping cart.
    """
    item_parts: list[str] = []
    for item in items:
        name = item.get("product_name", "Giày SHOEX")
        size = item.get("shoe_size", "40")
        color = item.get("color", "Tiêu chuẩn")
        qty = item.get("quantity", 1)
        item_parts.append(f"{name} (Size {size}, {color}) x{qty} đôi")

    items_str = "; ".join(item_parts) if item_parts else "Đơn hàng giày SHOEX"
    total_fmt = f"{int(total_amount):,}đ".replace(",", ".")
    base_desc = f"{items_str} - Tổng {total_fmt}."
    if customer_note and customer_note.strip():
        return f"{base_desc} Ghi chú khách hàng: {customer_note.strip()}"
    return f"{base_desc} Giao hàng tiêu chuẩn."
