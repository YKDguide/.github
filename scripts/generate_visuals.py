#!/usr/bin/env python3
"""
Generate visual SVG assets for the YKDguide GitHub organization profile:
  1. profile/hero_banner.svg             -- Branded hero banner with live KPI ribbon
  2. profile/housing_resources_chart.svg -- Horizontal bar chart of top Housing Resource categories

Both charts are generated from live data at https://ykdguide.github.io/directory/
with zero external Python dependencies.
"""

import html
import os

from generate_map import fetch_directory_stats

HERO_OUT_PATH = os.path.join("profile", "hero_banner.svg")
HOUSING_OUT_PATH = os.path.join("profile", "housing_resources_chart.svg")

# Exclude narrative/meta sections so the Housing Resources chart highlights operational categories
META_SECTIONS = {
    "Introduction",
    "Rationale",
    "Methodology",
    "Organization",
    "Footnotes and References",
    "Related resources",
}


def generate_hero_banner_svg(stats: dict | None = None, out_path: str = HERO_OUT_PATH) -> str:
    """Render a full-width branded hero banner SVG with live YKDguide metrics."""
    if stats is None:
        stats = fetch_directory_stats()

    comm_count = len(stats.get("community_counts", {})) or 48
    dir_blocks = stats.get("dir_blocks", 0) or 316
    guide_cats = stats.get("guide_categories", 0) or 27
    guide_blocks = stats.get("guide_blocks", 0) or 301

    width = 1060
    height = 224

    cards = [
        (str(comm_count), "YKD Communities"),
        (str(dir_blocks), "Directory Records"),
        (str(guide_cats), "Resource Categories"),
        (str(guide_blocks), "Housing Guide Entries"),
    ]

    svg = [
        f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">',
        "<defs>",
        '  <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">',
        '    <stop offset="0%" stop-color="#0b132b" />',
        '    <stop offset="55%" stop-color="#1e3a8a" />',
        '    <stop offset="100%" stop-color="#0369a1" />',
        "  </linearGradient>",
        '  <linearGradient id="riverWave" x1="0%" y1="0%" x2="100%" y2="0%">',
        '    <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.0" />',
        '    <stop offset="40%" stop-color="#38bdf8" stop-opacity="0.28" />',
        '    <stop offset="100%" stop-color="#93c5fd" stop-opacity="0.08" />',
        "  </linearGradient>",
        '  <clipPath id="heroClip"><rect x="0" y="0" width="1060" height="224" rx="14" /></clipPath>',
        "</defs>",
        "<style>",
        '  text { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }',
        "</style>",
        '<g clip-path="url(#heroClip)">',
        f'  <rect width="{width}" height="{height}" fill="url(#bgGrad)" />',
        # Decorative flowing Yukon & Kuskokwim river curves
        '  <path d="M-20,165 C180,95 340,210 580,130 C760,70 910,125 1080,68 L1080,224 L-20,224 Z" fill="url(#riverWave)" />',
        '  <path d="M-20,192 C220,138 410,220 670,152 C840,108 950,156 1080,118" fill="none" stroke="#38bdf8" stroke-width="1.6" stroke-opacity="0.35" />',
        '  <path d="M-20,152 C200,102 390,190 650,118 C820,72 950,112 1080,78" fill="none" stroke="#93c5fd" stroke-width="1.2" stroke-opacity="0.25" />',
        # Eyebrow pill
        '  <rect x="36" y="24" width="248" height="24" rx="12" fill="#ffffff" fill-opacity="0.12" stroke="#93c5fd" stroke-opacity="0.35" stroke-width="1" />',
        '  <text x="160" y="40" text-anchor="middle" style="font-size: 11px; font-weight: 600; letter-spacing: 0.06em; fill: #e0f2fe;">SOUTHWESTERN ALASKA  |  2026 EDITION</text>',
        # Title & Subtitle
        '  <text x="36" y="84" style="font-size: 32px; font-weight: 800; letter-spacing: -0.02em; fill: #ffffff;">YKDguide</text>',
        '  <text x="36" y="110" style="font-size: 15px; font-weight: 400; fill: #e2e8f0;">Yukon-Kuskokwim Delta Housing Resources &amp; Regional Community Directory</text>',
    ]

    # 4-card KPI strip along the bottom
    card_y = 136
    card_h = 64
    card_w = 232
    gap = 20
    start_x = 36

    for idx, (val, label) in enumerate(cards):
        cx = start_x + idx * (card_w + gap)
        svg.append(
            f'  <rect x="{cx}" y="{card_y}" width="{card_w}" height="{card_h}" rx="10" fill="#ffffff" fill-opacity="0.10" stroke="#ffffff" stroke-opacity="0.20" stroke-width="1" />'
        )
        svg.append(
            f'  <text x="{cx + 18}" y="{card_y + 31}" style="font-size: 23px; font-weight: 800; fill: #ffffff;">{html.escape(val)}</text>'
        )
        svg.append(
            f'  <text x="{cx + 18}" y="{card_y + 50}" style="font-size: 11.5px; font-weight: 500; fill: #cbd5e1;">{html.escape(label)}</text>'
        )

    svg.append("</g>")
    svg.append("</svg>")

    svg_content = "\n".join(svg)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg_content)

    return svg_content


def generate_housing_resources_chart_svg(
    stats: dict | None = None,
    out_path: str = HOUSING_OUT_PATH,
    top_n: int = 12,
) -> str:
    """Render a horizontal bar chart SVG of top Housing Resources Guide categories."""
    if stats is None:
        stats = fetch_directory_stats()

    raw_counts = stats.get("guide_section_counts", {})
    filtered = [
        (name, cnt)
        for name, cnt in raw_counts.items()
        if name not in META_SECTIONS
    ]
    ranked = sorted(filtered, key=lambda x: (-x[1], x[0]))[:top_n]

    if not ranked:
        ranked = [("No housing guide data available", 0)]

    width = 1060
    header_h = 68
    row_h = 29
    top_pad = 22
    bottom_pad = 38
    height = header_h + top_pad + len(ranked) * row_h + bottom_pad

    label_col_w = 390
    bar_start_x = label_col_w + 18
    right_margin = 70
    max_bar_w = width - bar_start_x - right_margin
    max_val = max((cnt for _, cnt in ranked), default=1) or 1

    palette = [
        "#1e3a8a",
        "#1d4ed8",
        "#0284c7",
        "#0369a1",
        "#0ea5e9",
    ]

    svg = [
        f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">',
        "<defs>",
        '  <linearGradient id="housingHeaderGrad" x1="0%" y1="0%" x2="100%" y2="0%">',
        '    <stop offset="0%" stop-color="#0f172a" />',
        '    <stop offset="100%" stop-color="#1e3a8a" />',
        "  </linearGradient>",
        "</defs>",
        "<style>",
        '  text { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }',
        "  .cat-label { font-size: 12px; font-weight: 500; fill: #1e293b; text-anchor: end; }",
        "  .val-label { font-size: 11.5px; font-weight: 700; fill: #0f172a; }",
        "  .foot-label { font-size: 10.5px; fill: #64748b; }",
        "</style>",
        f'<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="12" fill="#ffffff" stroke="#e2e8f0" stroke-width="1.5" />',
        f'<path d="M12,1 H{width - 12} A11,11 0 0 1 {width - 1},12 V{header_h} H1 V12 A11,11 0 0 1 12,1 Z" fill="url(#housingHeaderGrad)" />',
        '<text x="26" y="31" style="font-size: 17px; font-weight: 700; fill: #ffffff;">Housing Resources Guide Breakdown (Top Categories)</text>',
        f'<text x="26" y="52" style="font-size: 12px; fill: #cbd5e1;">Structured entries indexed by organization type and infrastructure program from ykdguide.github.io/directory</text>',
    ]

    # Subtle vertical grid lines
    chart_top = header_h + top_pad - 6
    chart_bottom = header_h + top_pad + len(ranked) * row_h - 4
    for frac in (0.25, 0.5, 0.75, 1.0):
        gx = round(bar_start_x + frac * max_bar_w, 1)
        svg.append(
            f'<line x1="{gx}" y1="{chart_top}" x2="{gx}" y2="{chart_bottom}" stroke="#f1f5f9" stroke-width="1" />'
        )
    svg.append(
        f'<line x1="{bar_start_x}" y1="{chart_top}" x2="{bar_start_x}" y2="{chart_bottom}" stroke="#cbd5e1" stroke-width="1" />'
    )

    for idx, (cat_name, cnt) in enumerate(ranked):
        y_center = header_h + top_pad + idx * row_h + 10
        bar_w = max(4.0, round((cnt / max_val) * max_bar_w, 1)) if cnt > 0 else 0
        color = palette[min(idx // 2, len(palette) - 1)]

        display_name = cat_name if len(cat_name) <= 52 else cat_name[:49] + "..."
        svg.append(f'<text x="{label_col_w}" y="{y_center + 4}" class="cat-label">{html.escape(display_name)}</text>')
        svg.append(
            f'<rect x="{bar_start_x}" y="{y_center - 8}" width="{bar_w}" height="17" rx="4" fill="{color}">'
            f"<title>{html.escape(cat_name)}: {cnt} entries</title></rect>"
        )
        svg.append(f'<text x="{round(bar_start_x + bar_w + 8, 1)}" y="{y_center + 4}" class="val-label">{cnt}</text>')

    svg.append(
        f'<text x="26" y="{height - 14}" class="foot-label">Source: Housing Resources Guide (guideData) at https://ykdguide.github.io/directory/  |  Excludes narrative intro and reference sections.</text>'
    )
    svg.append("</svg>")

    svg_content = "\n".join(svg)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg_content)

    return svg_content


if __name__ == "__main__":
    live_stats = fetch_directory_stats()
    generate_hero_banner_svg(live_stats)
    generate_housing_resources_chart_svg(live_stats)
    print(f"Generated {HERO_OUT_PATH} and {HOUSING_OUT_PATH} successfully.")
