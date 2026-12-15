"""
Generate eye-catching studio SVGs for every SHOEX colourway.

For every (product, colour) it writes 4 angles to app/static/images/shoes/:
    {SKU}--{color-slug}.svg     side profile (main image)
    {SKU}--{color-slug}_2.svg   angled 3/4 view
    {SKU}--{color-slug}_3.svg   opposite side (mirrored)
    {SKU}--{color-slug}_4.svg   close-up detail
Product.color_image_urls() picks them up automatically.

Style: colour-tinted backdrop with a glow, big centred shoe with a real drop shadow, a silhouette
per category (high-top collar for basketball, studs for football, stitching for casual/leather),
brand pill top-left and a colourway pill bottom-left.

Usage:
    python scripts/generate_color_shoe_images.py             # sample SQL file + demo catalogue
    python scripts/generate_color_shoe_images.py --from-db   # every product/colour in the live DB
Re-running overwrites the generated files. Hand-made photos uploaded by admins are never touched.
"""
from __future__ import annotations

import re
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.models.product import color_slug  # noqa: E402

SHOES_DIR = ROOT / "app" / "static" / "images" / "shoes"
SAMPLE_SQL = ROOT / "database" / "postgres" / "SHOEX_SAMPLE_DATA_POSTGRES.sql"

# color name -> (upper start, upper end, outsole, side panel, swoosh/stripe, heel, accent glow, background tint)
PALETTES: dict[str, tuple[str, str, str, str, str, str, str, str]] = {
    "Đen Trắng": ("#1A1A1A", "#2E2E2E", "#111111", "#FFFFFF", "#FFFFFF", "#FFFFFF", "#6B7280", "#F3F4F6"),
    "Xanh Navy": ("#1E3A8A", "#172554", "#0F172A", "#60A5FA", "#FFFFFF", "#FFFFFF", "#2563EB", "#EFF6FF"),
    "Trắng Tinh": ("#FAFAFA", "#E5E5E5", "#E5E5E5", "#D4D4D4", "#D4D4D4", "#E5E5E5", "#A3A3A3", "#F5F5F4"),
    "Đỏ Cam Solar": ("#FF5B1F", "#DC2626", "#7F1D1D", "#FDBA74", "#111111", "#FFFFFF", "#FF5B1F", "#FFF7ED"),
    "Trắng Toàn Bộ": ("#FFFFFF", "#EDEDED", "#F5F5F5", "#E5E5E5", "#E5E5E5", "#F0F0F0", "#94A3B8", "#F1F5F9"),
    "Đen Tuyền": ("#0A0A0A", "#1C1C1C", "#0A0A0A", "#404040", "#262626", "#262626", "#52525B", "#F4F4F5"),
    "Trắng Xanh Lá": ("#FAFAFA", "#E7E5E4", "#166534", "#BBF7D0", "#15803D", "#15803D", "#22C55E", "#F0FDF4"),
    "Trắng Xám": ("#FAFAFA", "#E7E5E4", "#6B7280", "#D1D5DB", "#6B7280", "#9CA3AF", "#6B7280", "#F4F4F5"),
    "Đỏ Trắng Đen Chicago": ("#B91C1C", "#222222", "#111111", "#FFFFFF", "#111111", "#111111", "#DC2626", "#FEF2F2"),
    "Kem Ánh Kim": ("#F5E6C4", "#C9A55A", "#7C5A1E", "#FFF7E0", "#8B6B2E", "#B8892F", "#C9A55A", "#FEFCE8"),
    "Tím Lakers": ("#6D28D9", "#4C1D95", "#FBBF24", "#C4B5FD", "#FBBF24", "#FBBF24", "#7C3AED", "#F5F3FF"),
    "Đen Hồng": ("#111111", "#2A2A2A", "#EC4899", "#F9A8D4", "#EC4899", "#EC4899", "#EC4899", "#FDF2F8"),
    "Trắng Xanh Neon": ("#FAFAFA", "#E5E7EB", "#06B6D4", "#A5F3FC", "#22D3EE", "#22D3EE", "#06B6D4", "#ECFEFF"),
    "Vàng Chanh": ("#E8FF5A", "#A3E635", "#111111", "#F7FEE7", "#111111", "#111111", "#84CC16", "#F7FEE7"),
    "Xanh Dương": ("#2563EB", "#1D4ED8", "#1E3A8A", "#93C5FD", "#FFFFFF", "#FFFFFF", "#2563EB", "#EFF6FF"),
    "Nâu Bò": ("#92400E", "#5B2A0A", "#3B1A06", "#D6A77A", "#3B1A06", "#3B1A06", "#B45309", "#FDF8F3"),
    "Đen Bóng": ("#000000", "#262626", "#000000", "#A3A3A3", "#3F3F46", "#3F3F46", "#3F3F46", "#F4F4F5"),
    "Kem Vintage": ("#F5EBD7", "#E2CFA8", "#8B5E34", "#FFFFFF", "#8B5E34", "#C9A77C", "#C9A77C", "#FDFAF3"),
    "Xanh Rêu": ("#4D7C0F", "#2F4F0A", "#1A2E05", "#D9F99D", "#ECFCCB", "#ECFCCB", "#65A30D", "#F7FEE7"),
    "Cam Neon": ("#FF7A1A", "#FF4D00", "#1A1A1A", "#FFD0A8", "#111111", "#111111", "#FF7A1A", "#FFF4EC"),
    "Hồng Volt": ("#FF3D8B", "#DB2777", "#D7FF3A", "#FBCFE8", "#D7FF3A", "#D7FF3A", "#FF3D8B", "#FDF2F8"),
    "Trắng Loang Màu": ("#FFFFFF", "#C7D2FE", "#A78BFA", "#FBCFE8", "#2FC6FF", "#FF5B1F", "#7B5CFF", "#F5F3FF"),
    "Trắng Đỏ Đô": ("#FAFAFA", "#E7E5E4", "#7F1D1D", "#FECACA", "#991B1B", "#991B1B", "#B91C1C", "#FEF2F2"),
    "Trắng Xanh Dương": ("#FAFAFA", "#E0E7FF", "#1D4ED8", "#BFDBFE", "#2563EB", "#2563EB", "#2563EB", "#EFF6FF"),
    "Đen Đỏ": ("#111111", "#262626", "#B91C1C", "#FCA5A5", "#DC2626", "#DC2626", "#DC2626", "#FEF2F2"),
    "Đen Cam": ("#111111", "#262626", "#F97316", "#FED7AA", "#F97316", "#F97316", "#F97316", "#FFF7ED"),
    "Trắng Hồng": ("#FAFAFA", "#FCE7F3", "#EC4899", "#FBCFE8", "#EC4899", "#EC4899", "#EC4899", "#FDF2F8"),
    "Trắng Bạc": ("#F8FAFC", "#CBD5E1", "#94A3B8", "#E2E8F0", "#64748B", "#94A3B8", "#64748B", "#F1F5F9"),
    "Xám Khói": ("#9CA3AF", "#4B5563", "#1F2937", "#E5E7EB", "#F9FAFB", "#F9FAFB", "#6B7280", "#F3F4F6"),
    "Xanh Mint": ("#A7F3D0", "#34D399", "#065F46", "#ECFDF5", "#047857", "#047857", "#10B981", "#ECFDF5"),
    "Be Cát": ("#E7D7B9", "#C8B08A", "#6B4F2A", "#F5EEDC", "#6B4F2A", "#8C6B3F", "#C8A96E", "#FBF7EE"),
    "Xanh Ngọc": ("#14B8A6", "#0F766E", "#134E4A", "#99F6E4", "#FFFFFF", "#FFFFFF", "#14B8A6", "#F0FDFA"),
    "Tím Lavender": ("#C4B5FD", "#8B5CF6", "#4C1D95", "#EDE9FE", "#5B21B6", "#5B21B6", "#8B5CF6", "#F5F3FF"),
    "Đỏ Rượu": ("#7F1D1D", "#450A0A", "#1C1917", "#FCA5A5", "#FDE68A", "#FDE68A", "#991B1B", "#FEF2F2"),
}

ANGLES = [
    # (file suffix, caption, svg transform of the shoe group around the canvas centre)
    ("", "SIDE PROFILE", "translate(318 246) rotate(-5) scale(1.16) translate(-230 -150)"),
    ("_2", "ANGLED 3/4", "translate(322 238) rotate(-15) scale(1.08 1.02) translate(-230 -150)"),
    ("_3", "OPPOSITE SIDE", "translate(322 246) rotate(5) scale(-1.16 1.16) translate(-230 -150)"),
    ("_4", "CLOSE-UP DETAIL", "translate(250 214) rotate(-4) scale(2.05) translate(-300 -165)"),
]

CATEGORY_BY_PREFIX = {"RUN": "RUNNING", "SNK": "LIFESTYLE", "BSK": "BASKETBALL", "FTB": "FOOTBALL", "CSL": "CASUAL"}


def _shoe_group(sku: str, pal: tuple[str, ...], uid: str) -> str:
    up1, up2, outsole, panel, swoosh, heel, accent, _bg = pal
    kind = sku.split("-")[1] if sku.count("-") >= 2 else "RUN"
    parts: list[str] = []
    if kind == "BSK":  # high-top ankle collar
        parts.append(
            f'<path d="M36,170 C30,118 40,62 70,36 C92,18 120,22 134,50 C142,66 146,82 150,96 '
            f'C126,96 100,84 82,70 C64,90 50,126 44,176 Z" fill="url(#upper_{uid})"/>'
        )
        parts.append(f'<path d="M70,36 C92,18 120,22 134,50 L126,56 C112,36 92,34 76,46 Z" fill="{heel}" opacity="0.9"/>')
    # midsole / outsole / upper
    parts.append(
        '<path d="M18,205 Q120,214 245,208 Q365,204 438,186 C452,182 458,195 452,212 C442,226 410,232 345,234 '
        'L32,234 C12,234 4,220 18,205 Z" fill="#FFFFFF" stroke="#E5E5E5" stroke-width="2"/>'
    )
    parts.append(
        f'<path d="M24,226 L442,222 C438,233 415,238 355,238 L35,238 C18,238 14,232 24,226 Z" fill="{outsole}"/>'
    )
    if kind == "FTB":  # studs
        for x in range(52, 430, 46):
            parts.append(f'<rect x="{x}" y="236" width="18" height="14" rx="4" fill="{outsole}"/>')
    parts.append(
        '<path d="M32,205 C28,162 42,108 74,78 C98,58 118,66 135,92 C158,118 192,115 232,102 C258,94 275,112 315,134 '
        f'C358,156 418,158 438,186 C365,204 245,208 18,205 Z" fill="url(#upper_{uid})"/>'
    )
    parts.append(
        f'<path d="M86,188 C118,142 168,128 248,136 C305,142 365,162 415,186 L185,198 Z" fill="{panel}" opacity="0.38"/>'
    )
    if kind == "CSL":  # leather shoe: stitching + toe cap instead of a swoosh
        parts.append(
            f'<path d="M60,196 C70,150 100,112 140,100 C200,120 260,110 320,140 C370,160 410,170 430,186" '
            f'fill="none" stroke="{swoosh}" stroke-width="3" stroke-dasharray="7 6" opacity="0.85"/>'
        )
        parts.append(f'<path d="M330,140 C370,152 420,160 438,186 C400,196 360,198 320,198 Z" fill="{heel}" opacity="0.55"/>')
    else:
        parts.append(f'<path d="M125,152 Q215,186 335,146 Q245,202 115,174 Z" fill="{swoosh}"/>')
    parts.append(f'<path d="M74,78 C92,65 120,76 138,102 C115,114 86,112 68,96 Z" fill="{heel}" opacity="0.92"/>')
    for x1, y1 in ((198, 108), (224, 118), (250, 128)):
        parts.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x1 + 24}" y2="{y1 - 12}" stroke="#FFFFFF" stroke-width="5" stroke-linecap="round"/>'
        )
    # glossy highlight
    parts.append(
        '<path d="M60,120 C80,90 110,82 132,96" fill="none" stroke="#FFFFFF" stroke-width="4" '
        'stroke-linecap="round" opacity="0.35"/>'
    )
    return "\n    ".join(parts)


def render_svg(sku: str, brand: str, color_name: str, angle_index: int) -> str:
    pal = PALETTES[color_name]
    up1, up2, _o, _p, _s, _h, accent, bg = pal
    suffix, caption, transform = ANGLES[angle_index]
    uid = f"{re.sub(r'[^A-Za-z0-9]', '', sku)}{color_slug(color_name).replace('-', '')}{angle_index}"
    kind = sku.split("-")[1] if sku.count("-") >= 2 else "RUN"
    category = CATEGORY_BY_PREFIX.get(kind, "SNEAKER")
    label = escape(color_name.upper())
    pill_w = 44 + int(len(color_name) * 11.2)
    brand_txt = escape((brand or "SHOEX").upper())
    # The main image is also the product-card thumbnail, whose own brand/discount tags sit in the top
    # corners, so only the extra angles carry a small caption there.
    caption_svg = (
        ""
        if angle_index == 0
        else f'  <text x="616" y="42" font-family="Arial, sans-serif" font-size="11" font-weight="800" fill="#0B0B10" '
        f'opacity="0.5" text-anchor="end" letter-spacing="2">{caption} · {category}</text>\n'
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 480" width="640" height="480">
  <defs>
    <radialGradient id="glow_{uid}" cx="0.6" cy="0.45" r="0.62">
      <stop offset="0%" stop-color="{accent}" stop-opacity="0.55"/>
      <stop offset="55%" stop-color="{accent}" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="{accent}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="bg_{uid}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#FFFFFF"/>
      <stop offset="100%" stop-color="{bg}"/>
    </linearGradient>
    <linearGradient id="upper_{uid}" x1="0" y1="0" x2="1" y2="0.45">
      <stop offset="0%" stop-color="{up1}"/>
      <stop offset="100%" stop-color="{up2}"/>
    </linearGradient>
    <filter id="shadow_{uid}" x="-15%" y="-15%" width="130%" height="140%">
      <feDropShadow dx="0" dy="20" stdDeviation="14" flood-color="#0B0B10" flood-opacity="0.30"/>
    </filter>
  </defs>
  <rect width="640" height="480" fill="url(#bg_{uid})"/>
  <rect width="640" height="480" fill="url(#glow_{uid})"/>
  <circle cx="390" cy="226" r="188" fill="none" stroke="{accent}" stroke-opacity="0.35" stroke-width="2" stroke-dasharray="4 10"/>
  <g opacity="0.22" fill="{accent}">
    <rect x="-40" y="300" width="260" height="10" rx="5" transform="rotate(-18 90 305)"/>
    <rect x="-20" y="330" width="200" height="6" rx="3" transform="rotate(-18 80 333)"/>
    <rect x="430" y="70" width="230" height="8" rx="4" transform="rotate(-18 545 74)"/>
  </g>
  <text x="22" y="150" font-family="Arial Black, Arial, sans-serif" font-size="108" font-weight="900" font-style="italic" fill="{accent}" opacity="0.10" letter-spacing="-2">{brand_txt}</text>

  <ellipse cx="322" cy="{372 if angle_index != 3 else 430}" rx="{205 if angle_index != 3 else 300}" ry="14" fill="#0B0B10" opacity="0.14"/>
  <g transform="{transform}" filter="url(#shadow_{uid})">
    {_shoe_group(sku, pal, uid)}
  </g>

{caption_svg}
  <rect x="24" y="420" width="{pill_w}" height="36" rx="18" fill="#0B0B10"/>
  <circle cx="44" cy="438" r="7" fill="{up1}" stroke="#FFFFFF" stroke-width="2"/>
  <text x="58" y="443" font-family="Arial, sans-serif" font-size="14" font-weight="900" fill="#D7FF3A" letter-spacing="0.5">{label}</text>
</svg>
"""


def sample_products() -> list[tuple[str, str, str]]:
    """(sku, brand, color) from the sample SQL file plus the demo catalogue."""
    sql = SAMPLE_SQL.read_text(encoding="utf-8")
    brands = dict(
        (sku, brand)
        for sku, brand in re.findall(r"\('[a-z-]+', '(SHX-[A-Z]+-\d+)', '[^']+', '([^']+)', [\d.]+", sql)
    )
    out: list[tuple[str, str, str]] = []
    for sku, color in re.findall(r"\('(SHX-[A-Z]+-\d+)', 'SHX-[^']+', '\d+', '([^']+)',", sql):
        if (sku, brands.get(sku, "SHOEX"), color) not in out:
            out.append((sku, brands.get(sku, "SHOEX"), color))
    try:
        from scripts.seed_demo_data import DEMO_PRODUCTS

        for p in DEMO_PRODUCTS:
            for color in p["colors"]:
                out.append((p["sku"], p["brand"], color))
    except ImportError:
        pass
    return out


def db_products() -> list[tuple[str, str, str]]:
    from sqlalchemy import text

    from app.core.database import engine

    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT DISTINCT p.sku, p.brand, v.color FROM product_variants v "
                "JOIN products p ON p.product_id = v.product_id ORDER BY p.sku, v.color"
            )
        )
        return [(sku, brand, color) for sku, brand, color in rows]


def main() -> None:
    source = db_products() if "--from-db" in sys.argv[1:] else sample_products()
    written, skipped = 0, set()
    for sku, brand, color in source:
        if color not in PALETTES:
            skipped.add(color)
            continue
        slug = color_slug(color)
        for i, (suffix, _caption, _t) in enumerate(ANGLES):
            (SHOES_DIR / f"{sku}--{slug}{suffix}.svg").write_text(render_svg(sku, brand, color, i), encoding="utf-8")
            written += 1
    for color in sorted(skipped):
        print(f"! Bỏ qua màu '{color}': chưa có bảng màu trong PALETTES")
    print(f"Đã tạo {written} ảnh SVG theo phối màu trong {SHOES_DIR}")


if __name__ == "__main__":
    main()
