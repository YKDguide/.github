#!/usr/bin/env python3
"""
Generate a dual-panel SVG map of Alaska and the Yukon-Kuskokwim Delta
representing live community and resource data from https://ykdguide.github.io/directory/.

Includes subtle lat/lon graticules, compass rose, accurate mile scale bar,
and soft depth styling.

Outputs: profile/ykd_alaska_map.svg
"""

from collections import Counter
import html
import json
import math
import os
import re
import urllib.request

DIRECTORY_URL = os.environ.get("YKD_DIRECTORY_URL", "https://ykdguide.github.io/directory/")
GEO_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "alaska_geo.json")
DEFAULT_OUT_PATH = os.path.join("profile", "ykd_alaska_map.svg")

# Anchor communities to label on the zoomed YKD panel (dx, dy, text-anchor)
LABELED_COMMUNITIES = {
    "Bethel": (9, -7, "start"),
    "Aniak": (7, -6, "start"),
    "St. Mary's": (7, -5, "start"),
    "Kotlik": (7, 4, "start"),
    "Emmonak": (-7, -6, "end"),
    "Hooper Bay": (-7, -5, "end"),
    "Chevak": (7, 3, "start"),
    "Scammon Bay": (7, -4, "start"),
    "Mekoryuk": (-7, -5, "end"),
    "Toksook Bay": (-7, 4, "end"),
    "Newtok\u2013Mertarvik": (7, -4, "start"),
    "Chefornak": (-7, 4, "end"),
    "Kipnuk": (-7, 11, "end"),
    "Quinhagak": (7, 4, "start"),
    "Goodnews Bay": (7, -3, "start"),
    "Platinum": (-7, 10, "end"),
    "Sleetmute": (7, 11, "start"),
    "Lime Village": (-7, 4, "end"),
    "Shageluk": (7, 4, "start"),
    "Marshall": (7, 10, "start"),
    "Eek": (7, 4, "start"),
}


def fetch_directory_stats(url: str = DIRECTORY_URL) -> dict:
    """Fetch live dirData and guideData from the YKDguide directory page."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "YKDguide-profile-updater"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        page_html = resp.read().decode("utf-8")

    dir_match = re.search(r"const\s+dirData\s*=\s*(\[.*?\]);", page_html, re.DOTALL)
    guide_match = re.search(r"const\s+guideData\s*=\s*(\[.*?\]);", page_html, re.DOTALL)

    community_counts: dict[str, int] = {}
    dir_blocks = 0
    if dir_match:
        dir_data = json.loads(dir_match.group(1))
        dir_blocks = len(dir_data)
        sec_counts = Counter(b.get("section", "") for b in dir_data if isinstance(b, dict))
        for sec, cnt in sec_counts.items():
            if sec and sec not in ("Table of Contents", "Introduction"):
                community_counts[sec] = cnt

    guide_blocks = 0
    guide_categories = 0
    guide_section_counts: dict[str, int] = {}
    if guide_match:
        guide_data = json.loads(guide_match.group(1))
        guide_blocks = len(guide_data)
        g_counts = Counter(
            b.get("section", "")
            for b in guide_data
            if isinstance(b, dict) and b.get("section")
        )
        guide_section_counts = dict(g_counts)
        guide_categories = len(guide_section_counts)

    return {
        "community_counts": community_counts,
        "dir_blocks": dir_blocks,
        "guide_blocks": guide_blocks,
        "guide_categories": guide_categories,
        "guide_section_counts": guide_section_counts,
    }


def _make_projector(
    lon_min: float,
    lon_max: float,
    lat_min: float,
    lat_max: float,
    box_x: float,
    box_y: float,
    box_w: float,
    box_h: float,
    padding: float = 12.0,
):
    """Create an aspect-preserving equirectangular projector centered at mid-latitude."""
    lat_mid = (lat_min + lat_max) / 2.0
    cos_lat = math.cos(math.radians(lat_mid))

    geo_w = (lon_max - lon_min) * cos_lat
    geo_h = lat_max - lat_min

    usable_w = box_w - 2 * padding
    usable_h = box_h - 2 * padding
    scale = min(usable_w / geo_w, usable_h / geo_h)

    draw_w = geo_w * scale
    draw_h = geo_h * scale
    offset_x = box_x + (box_w - draw_w) / 2.0
    offset_y = box_y + (box_h - draw_h) / 2.0

    def project(lon: float, lat: float) -> tuple[float, float]:
        x = offset_x + (lon - lon_min) * cos_lat * scale
        y = offset_y + (lat_max - lat) * scale
        return round(x, 1), round(y, 1)

    return project, scale


def _polygon_to_path(ring: list[list[float]], project) -> str:
    pts = [project(lon, lat) for lon, lat in ring]
    if not pts:
        return ""
    cmds = [f"M{pts[0][0]},{pts[0][1]}"] + [f"L{x},{y}" for x, y in pts[1:]] + ["Z"]
    return "".join(cmds)


def _polyline_to_path(coords: list[list[float]], project) -> str:
    pts = [project(lon, lat) for lon, lat in coords]
    if not pts:
        return ""
    cmds = [f"M{pts[0][0]},{pts[0][1]}"] + [f"L{x},{y}" for x, y in pts[1:]]
    return "".join(cmds)


def _marker_style(name: str, count: int) -> tuple[float, str, str]:
    """Return (radius, fill_color, stroke_color) for a YKD community."""
    if name == "Bethel":
        return 6.8, "#f59e0b", "#78350f"
    if count >= 7:
        return 5.4, "#1e3a8a", "#ffffff"
    if count >= 5:
        return 4.3, "#0284c7", "#ffffff"
    return 3.4, "#38bdf8", "#0f172a"


def generate_ykd_alaska_map_svg(stats: dict | None = None, out_path: str = DEFAULT_OUT_PATH) -> str:
    """Generate the dual-panel Alaska + YK Delta SVG and write it to out_path."""
    with open(GEO_PATH, "r", encoding="utf-8") as f:
        geo = json.load(f)

    if stats is None:
        stats = fetch_directory_stats()

    community_counts = stats.get("community_counts", {})
    dir_blocks = stats.get("dir_blocks", 0)
    guide_categories = stats.get("guide_categories", 0)
    guide_blocks = stats.get("guide_blocks", 0)

    communities_geo = geo["communities"]
    matched_count = sum(1 for c in communities_geo if c in community_counts) or len(communities_geo)

    width = 1060
    height = 568

    # Panel boxes
    left_box = (24, 84, 386, 400)
    right_box = (436, 84, 600, 400)

    # Projections
    ak_proj, _ = _make_projector(-173.5, -129.5, 51.5, 71.8, *left_box, padding=14)
    ykd_bounds = (-167.3, -154.6, 58.6, 63.55)
    ykd_proj, ykd_scale = _make_projector(*ykd_bounds, *right_box, padding=18)

    # Distance scale bar: 1 degree latitude ~= 69.17 statute miles
    px_per_mile = ykd_scale / 69.17
    scale_100_px = round(100.0 * px_per_mile, 1)
    scale_50_px = round(50.0 * px_per_mile, 1)

    # YKD highlight box on the Alaska overview map
    bx1, by1 = ak_proj(ykd_bounds[0], ykd_bounds[3])
    bx2, by2 = ak_proj(ykd_bounds[1], ykd_bounds[2])

    svg = [
        f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">',
        "<defs>",
        '  <linearGradient id="headerGrad" x1="0%" y1="0%" x2="100%" y2="0%">',
        '    <stop offset="0%" stop-color="#0f172a" />',
        '    <stop offset="100%" stop-color="#1e3a8a" />',
        "  </linearGradient>",
        '  <linearGradient id="oceanGrad" x1="0%" y1="0%" x2="0%" y2="100%">',
        '    <stop offset="0%" stop-color="#e0f2fe" />',
        '    <stop offset="100%" stop-color="#eff6ff" />',
        "  </linearGradient>",
        '  <filter id="panelShadow" x="-2%" y="-2%" width="104%" height="106%">',
        '    <feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="#0f172a" flood-opacity="0.08" />',
        "  </filter>",
        f'  <clipPath id="leftClip"><rect x="{left_box[0]}" y="{left_box[1]}" width="{left_box[2]}" height="{left_box[3]}" rx="8" /></clipPath>',
        f'  <clipPath id="rightClip"><rect x="{right_box[0]}" y="{right_box[1]}" width="{right_box[2]}" height="{right_box[3]}" rx="8" /></clipPath>',
        "</defs>",
        "<style>",
        '  text { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }',
        "  .panel-title { font-size: 11px; font-weight: 700; letter-spacing: 0.08em; fill: #1e293b; }",
        "  .grid-label { font-size: 8.5px; fill: #64748b; }",
        "  .city-label { font-size: 10px; font-weight: 600; fill: #475569; paint-order: stroke; stroke: #ffffff; stroke-width: 2.5px; }",
        "  .comm-label { font-size: 10.5px; font-weight: 600; fill: #0f172a; paint-order: stroke; stroke: #ffffff; stroke-width: 3px; stroke-linejoin: round; }",
        "  .hub-label { font-size: 11.5px; font-weight: 700; fill: #92400e; paint-order: stroke; stroke: #ffffff; stroke-width: 3.5px; stroke-linejoin: round; }",
        "  .river-label { font-size: 9.5px; font-style: italic; font-weight: 600; fill: #0369a1; paint-order: stroke; stroke: #f1f5f9; stroke-width: 2px; }",
        "  .legend-text { font-size: 11px; fill: #334155; }",
        "  .source-text { font-size: 10.5px; fill: #64748b; }",
        "</style>",
        # Card container
        f'<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="12" fill="#ffffff" stroke="#e2e8f0" stroke-width="1.5" />',
        # Header banner
        f'<path d="M12,1 H{width - 12} A11,11 0 0 1 {width - 1},12 V68 H1 V12 A11,11 0 0 1 12,1 Z" fill="url(#headerGrad)" />',
        '<text x="26" y="31" style="font-size: 18px; font-weight: 700; fill: #ffffff;">Yukon-Kuskokwim Delta Regional Directory Coverage</text>',
        f'<text x="26" y="53" style="font-size: 12px; fill: #cbd5e1;">{matched_count} Communities Mapped  |  {dir_blocks} Community Directory Records  |  {guide_categories} Housing Resource Categories ({guide_blocks} Entries)</text>',
    ]

    # --- LEFT PANEL: State of Alaska ---
    svg.append(
        f'<rect x="{left_box[0]}" y="{left_box[1]}" width="{left_box[2]}" height="{left_box[3]}" rx="8" fill="url(#oceanGrad)" stroke="#cbd5e1" stroke-width="1.2" filter="url(#panelShadow)" />'
    )
    svg.append('<g clip-path="url(#leftClip)">')
    for ring in geo["polygons"]:
        d = _polygon_to_path(ring, ak_proj)
        if d:
            svg.append(f'  <path d="{d}" fill="#e2e8f0" stroke="#94a3b8" stroke-width="0.8" />')

    # Highlight YKD inset region on Alaska map
    svg.append(
        f'  <rect x="{bx1}" y="{by1}" width="{round(bx2 - bx1, 1)}" height="{round(by2 - by1, 1)}" '
        'fill="#0284c7" fill-opacity="0.18" stroke="#1e3a8a" stroke-width="1.6" stroke-dasharray="4,2" rx="3" />'
    )

    # Plot community dots on Alaska overview
    for name, (lat, lon) in communities_geo.items():
        cx, cy = ak_proj(lon, lat)
        fill = "#f59e0b" if name == "Bethel" else "#1e3a8a"
        r = 2.8 if name == "Bethel" else 1.5
        svg.append(f'  <circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}" fill-opacity="0.88" />')

    # Reference Alaska cities
    for city in geo["alaska_cities"]:
        cx, cy = ak_proj(city["lon"], city["lat"])
        svg.append(f'  <circle cx="{cx}" cy="{cy}" r="2.6" fill="#475569" stroke="#ffffff" stroke-width="0.9" />')
        dy = -6
        dx = 5 if city["name"] != "Juneau" else -5
        anchor = "start" if city["name"] != "Juneau" else "end"
        svg.append(f'  <text x="{cx + dx}" y="{cy + dy}" text-anchor="{anchor}" class="city-label">{html.escape(city["name"])}</text>')

    svg.append(f'  <text x="{left_box[0] + 12}" y="{left_box[1] + 22}" class="panel-title">ALASKA OVERVIEW</text>')
    svg.append(f'  <text x="{left_box[0] + 12}" y="{left_box[1] + left_box[3] - 12}" style="font-size: 10px; fill: #64748b;">Highlighted box: Yukon-Kuskokwim Delta</text>')
    svg.append("</g>")

    # Connector lines from Alaska YKD box to Right Panel
    svg.append(
        f'<line x1="{bx2}" y1="{by1}" x2="{right_box[0]}" y2="{right_box[1] + 14}" stroke="#1e3a8a" stroke-width="1" stroke-dasharray="3,3" opacity="0.55" />'
    )
    svg.append(
        f'<line x1="{bx2}" y1="{by2}" x2="{right_box[0]}" y2="{right_box[1] + right_box[3] - 14}" stroke="#1e3a8a" stroke-width="1" stroke-dasharray="3,3" opacity="0.55" />'
    )

    # --- RIGHT PANEL: Zoomed Yukon-Kuskokwim Delta ---
    svg.append(
        f'<rect x="{right_box[0]}" y="{right_box[1]}" width="{right_box[2]}" height="{right_box[3]}" rx="8" fill="url(#oceanGrad)" stroke="#1e3a8a" stroke-width="1.4" filter="url(#panelShadow)" />'
    )
    svg.append('<g clip-path="url(#rightClip)">')

    # Subtle lat/lon graticule lines
    for lat_line in (59, 60, 61, 62, 63):
        _, gy = ykd_proj(ykd_bounds[0], lat_line)
        svg.append(
            f'  <line x1="{right_box[0]}" y1="{gy}" x2="{right_box[0] + right_box[2]}" y2="{gy}" stroke="#94a3b8" stroke-width="0.6" stroke-dasharray="2,4" opacity="0.45" />'
        )
        svg.append(f'  <text x="{right_box[0] + 6}" y="{gy - 3}" class="grid-label">{lat_line}°N</text>')

    for lon_line in (-166, -164, -162, -160, -158, -156):
        gx, _ = ykd_proj(lon_line, ykd_bounds[2])
        svg.append(
            f'  <line x1="{gx}" y1="{right_box[1]}" x2="{gx}" y2="{right_box[1] + right_box[3]}" stroke="#94a3b8" stroke-width="0.6" stroke-dasharray="2,4" opacity="0.45" />'
        )
        svg.append(f'  <text x="{gx + 3}" y="{right_box[1] + right_box[3] - 6}" class="grid-label">{abs(lon_line)}°W</text>')

    # Land polygons
    for ring in geo["polygons"]:
        d = _polygon_to_path(ring, ykd_proj)
        if d:
            svg.append(f'  <path d="{d}" fill="#f1f5f9" stroke="#94a3b8" stroke-width="1.1" />')

    # Rivers
    for _, coords in geo["rivers"].items():
        d = _polyline_to_path(coords, ykd_proj)
        if d:
            svg.append(
                f'  <path d="{d}" fill="none" stroke="#38bdf8" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" opacity="0.9" />'
            )

    # River labels
    yx, yy = ykd_proj(-162.35, 62.18)
    kx, ky = ykd_proj(-158.65, 61.96)
    svg.append(f'  <text x="{yx}" y="{yy}" class="river-label">Yukon River</text>')
    svg.append(f'  <text x="{kx}" y="{ky}" class="river-label">Kuskokwim River</text>')

    # Bering Sea water label
    bx_sea, by_sea = ykd_proj(-166.9, 59.35)
    svg.append(f'  <text x="{bx_sea}" y="{by_sea}" style="font-size: 11px; font-style: italic; font-weight: 600; fill: #0369a1; opacity: 0.72;">Bering Sea</text>')

    # Community markers (draw smaller first, Bethel last with hub halo ring)
    ordered = sorted(
        communities_geo.items(),
        key=lambda item: (item[0] == "Bethel", community_counts.get(item[0], 0)),
    )
    for name, (lat, lon) in ordered:
        count = community_counts.get(name, 0)
        cx, cy = ykd_proj(lon, lat)
        r, fill, stroke = _marker_style(name, count)
        sw = 1.6 if name == "Bethel" else 1.1
        label_tip = f"{name}: {count} directory entries" if count else name
        if name == "Bethel":
            svg.append(
                f'  <circle cx="{cx}" cy="{cy}" r="11.5" fill="#f59e0b" fill-opacity="0.22" stroke="#f59e0b" stroke-width="1" stroke-opacity="0.6" />'
            )
        svg.append(
            f'  <circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}">'
            f"<title>{html.escape(label_tip)}</title></circle>"
        )

    # Community labels for key anchor settlements
    for name, (dx, dy, anchor) in LABELED_COMMUNITIES.items():
        if name not in communities_geo:
            continue
        lat, lon = communities_geo[name]
        cx, cy = ykd_proj(lon, lat)
        cls = "hub-label" if name == "Bethel" else "comm-label"
        display_name = "Newtok-Mertarvik" if name == "Newtok\u2013Mertarvik" else name
        svg.append(
            f'  <text x="{round(cx + dx, 1)}" y="{round(cy + dy, 1)}" text-anchor="{anchor}" class="{cls}">{html.escape(display_name)}</text>'
        )

    # Panel title pill
    svg.append(
        f'  <rect x="{right_box[0] + 10}" y="{right_box[1] + 8}" width="318" height="22" rx="4" fill="#ffffff" fill-opacity="0.88" stroke="#cbd5e1" stroke-width="0.8" />'
    )
    svg.append(f'  <text x="{right_box[0] + 18}" y="{right_box[1] + 23}" class="panel-title">YUKON-KUSKOKWIM DELTA COMMUNITIES ({matched_count})</text>')

    # Compass rose (top-right corner of right panel)
    crx = right_box[0] + right_box[2] - 28
    cry = right_box[1] + 34
    svg.append(f'  <circle cx="{crx}" cy="{cry}" r="16" fill="#ffffff" fill-opacity="0.88" stroke="#cbd5e1" stroke-width="0.9" />')
    svg.append(f'  <polygon points="{crx},{cry - 11} {crx - 4},{cry + 2} {crx},{cry - 1}" fill="#1e3a8a" />')
    svg.append(f'  <polygon points="{crx},{cry - 11} {crx + 4},{cry + 2} {crx},{cry - 1}" fill="#64748b" />')
    svg.append(f'  <text x="{crx}" y="{cry + 12}" text-anchor="middle" style="font-size: 8.5px; font-weight: 700; fill: #1e3a8a;">N</text>')

    # Distance scale bar (bottom-right corner of right panel)
    sb_w = scale_100_px + 28
    sb_x = right_box[0] + right_box[2] - sb_w - 12
    sb_y = right_box[1] + right_box[3] - 34
    svg.append(f'  <rect x="{sb_x}" y="{sb_y}" width="{sb_w}" height="24" rx="4" fill="#ffffff" fill-opacity="0.88" stroke="#cbd5e1" stroke-width="0.8" />')
    bar_x = sb_x + 12
    bar_y = sb_y + 15
    svg.append(f'  <rect x="{bar_x}" y="{bar_y}" width="{scale_50_px}" height="4" fill="#1e3a8a" />')
    svg.append(f'  <rect x="{round(bar_x + scale_50_px, 1)}" y="{bar_y}" width="{round(scale_100_px - scale_50_px, 1)}" height="4" fill="#ffffff" stroke="#1e3a8a" stroke-width="0.9" />')
    svg.append(f'  <text x="{bar_x}" y="{bar_y - 3}" style="font-size: 8.5px; fill: #334155;">0</text>')
    svg.append(f'  <text x="{round(bar_x + scale_50_px, 1)}" y="{bar_y - 3}" text-anchor="middle" style="font-size: 8.5px; fill: #334155;">50</text>')
    svg.append(f'  <text x="{round(bar_x + scale_100_px, 1)}" y="{bar_y - 3}" text-anchor="middle" style="font-size: 8.5px; fill: #334155;">100 mi</text>')

    svg.append("</g>")

    # --- FOOTER LEGEND BAR ---
    ly = 514
    svg.append(f'<line x1="24" y1="496" x2="{width - 24}" y2="496" stroke="#e2e8f0" stroke-width="1" />')

    legend_items = [
        (36, 6.2, "#f59e0b", "#78350f", "Regional Hub (Bethel)"),
        (196, 5.2, "#1e3a8a", "#ffffff", "7+ directory records"),
        (348, 4.3, "#0284c7", "#ffffff", "5-6 directory records"),
        (500, 3.4, "#38bdf8", "#0f172a", "2-4 directory records"),
    ]
    for lx, r, fill, stroke, label in legend_items:
        svg.append(f'<circle cx="{lx}" cy="{ly}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="1.2" />')
        svg.append(f'<text x="{lx + 11}" y="{ly + 4}" class="legend-text">{label}</text>')

    svg.append(f'<line x1="654" y1="{ly}" x2="674" y2="{ly}" stroke="#38bdf8" stroke-width="2.4" stroke-linecap="round" />')
    svg.append(f'<text x="682" y="{ly + 4}" class="legend-text">Major Rivers</text>')

    svg.append(
        '<text x="24" y="546" class="source-text">Source: https://ykdguide.github.io/directory/ (2026 Edition)  |  Hover over any community marker to inspect its directory record count.</text>'
    )
    svg.append("</svg>")

    svg_content = "\n".join(svg)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg_content)

    return svg_content


if __name__ == "__main__":
    generate_ykd_alaska_map_svg()
    print(f"Generated {DEFAULT_OUT_PATH} successfully.")
