#!/usr/bin/env python3
"""
Update profile/README.md with a table of repositories, language distribution chart,
organization activity history SVG, and a highlight of top organization contributors.

Reads:  GH_TOKEN  -- Optional GitHub token (GITHUB_TOKEN from Actions or a personal
                     access token). If omitted, falls back to unauthenticated REST API.
        ORG       -- GitHub organization name (defaults to YKDguide).

Replaces the sections between:
    <!-- REPO-LIST:START -->      ... <!-- REPO-LIST:END -->
    <!-- LANG-CHART:START -->     ... <!-- LANG-CHART:END -->
    <!-- ACTIVITY-CHART:START --> ... <!-- ACTIVITY-CHART:END -->
    <!-- CONTRIBUTORS:START -->   ... <!-- CONTRIBUTORS:END -->
in profile/README.md with fresh generated content.
"""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from generate_map import fetch_directory_stats, generate_ykd_alaska_map_svg
from generate_visuals import generate_hero_banner_svg, generate_housing_resources_chart_svg

ORG = os.environ.get("ORG", "YKDguide")
TOKEN = os.environ.get("GH_TOKEN", "").strip()
README_PATH = "profile/README.md"

START_MARKER = "<!-- REPO-LIST:START -->"
END_MARKER = "<!-- REPO-LIST:END -->"

CHART_START_MARKER = "<!-- LANG-CHART:START -->"
CHART_END_MARKER = "<!-- LANG-CHART:END -->"

CONTRIBUTORS_START_MARKER = "<!-- CONTRIBUTORS:START -->"
CONTRIBUTORS_END_MARKER = "<!-- CONTRIBUTORS:END -->"

ACTIVITY_START_MARKER = "<!-- ACTIVITY-CHART:START -->"
ACTIVITY_END_MARKER = "<!-- ACTIVITY-CHART:END -->"

MAP_START_MARKER = "<!-- YKD-MAP:START -->"
MAP_END_MARKER = "<!-- YKD-MAP:END -->"

HERO_START_MARKER = "<!-- HERO-BANNER:START -->"
HERO_END_MARKER = "<!-- HERO-BANNER:END -->"

HOUSING_START_MARKER = "<!-- HOUSING-CHART:START -->"
HOUSING_END_MARKER = "<!-- HOUSING-CHART:END -->"

LANGUAGE_BADGE_COLORS = {
    "Python": "3572A5",
    "Mojo": "FF6700",
    "Go": "00ACD7",
    "JavaScript": "F1E05A",
    "TypeScript": "2B7489",
    "Java": "B07219",
    "Rust": "DEA584",
    "C": "555555",
    "C++": "F34B7D",
    "Elixir": "6E4A7E",
    "Shell": "89E051",
    "HTML": "E34C26",
    "CSS": "563D7C",
    "Jupyter Notebook": "DA5B0B",
}

DEFAULT_COLOR = "8A8A8A"


def _build_headers(extra: dict | None = None) -> dict:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": f"{ORG}-profile-updater",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    if extra:
        headers.update(extra)
    return headers


def gh_get(url: str, return_headers: bool = False, retry_on_202: bool = True):
    req = urllib.request.Request(url, headers=_build_headers())

    max_retries = 3
    for attempt in range(max_retries):
        try:
            with urllib.request.urlopen(req) as resp:
                if resp.status == 202 and retry_on_202:
                    print(f"    [info] Stats being computed for {url}, waiting {5 * (attempt + 1)}s...")
                    time.sleep(5 * (attempt + 1))
                    continue

                body = resp.read()
                if not body:
                    return ([], resp.headers) if return_headers else []

                data = json.loads(body)

                if isinstance(data, list) and not data and retry_on_202 and attempt < max_retries - 1:
                    print(f"    [info] Empty stats received for {url}, retrying...")
                    time.sleep(3)
                    continue

                if return_headers:
                    return data, resp.headers
                return data
        except urllib.error.HTTPError as e:
            if e.code == 202 and retry_on_202 and attempt < max_retries - 1:
                time.sleep(2)
                continue
            raise e

    return ([], {}) if return_headers else []


def gh_graphql(query: str, variables: dict) -> dict:
    """Make a GitHub GraphQL API request (requires GH_TOKEN)."""
    if not TOKEN:
        return {}
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode("utf-8"),
        headers=_build_headers({"Content-Type": "application/json"}),
    )
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"    [error] GraphQL query failed: {e}")
        return {}


def get_repo_commit_count(repo_name: str) -> int:
    """Get total commit count for a repository using the Link header."""
    url = f"https://api.github.com/repos/{ORG}/{repo_name}/commits?per_page=1"
    try:
        data, headers = gh_get(url, return_headers=True, retry_on_202=False)
        if not data and not headers:
            return 0
        links = headers.get("Link", "")
        if not links:
            return len(data) if isinstance(data, list) else 0

        match = re.search(r'page=(\d+)>; rel="last"', links)
        if match:
            return int(match.group(1))

        return len(data) if isinstance(data, list) else 0
    except Exception as exc:
        print(f"    [warn] Could not fetch commit count for {repo_name}: {exc}")
        return 0


def fetch_all_repos() -> list[dict]:
    repos = []
    page = 1
    while True:
        data = gh_get(
            f"https://api.github.com/orgs/{ORG}/repos"
            f"?per_page=100&page={page}&sort=name&type=public",
            retry_on_202=False,
        )
        if not data:
            break
        repos.extend(data)
        if len(data) < 100:
            break
        page += 1
    return repos


LANGUAGE_LOGO_SLUGS = {
    "HTML": "html5",
    "CSS": "css3",
    "C++": "cplusplus",
    "Jupyter Notebook": "jupyter",
}


def language_badge(lang: str) -> str:
    """Return a shields.io badge img tag for the given language."""
    if not lang or lang == "-":
        return "-"
    color = LANGUAGE_BADGE_COLORS.get(lang, DEFAULT_COLOR)
    label = lang.replace("-", "--").replace(" ", "_")
    logo = LANGUAGE_LOGO_SLUGS.get(lang, lang.lower().replace(" ", ""))
    return (
        f"![{lang}](https://img.shields.io/badge/{label}-{color}"
        f"?style=flat-square&logo={logo}&logoColor=white)"
    )


def build_table(repos: list[dict], project_commits: dict | None = None) -> str:
    rows = []
    for r in sorted(repos, key=lambda x: x["name"].lower()):
        if r.get("archived") or r.get("fork"):
            continue
        name = f"[**{r['name']}**]({r['html_url']})"
        lang = r.get("language") or "-"
        badge = language_badge(lang)
        desc = (r.get("description") or "").replace("|", "\\|")
        stars = r.get("stargazers_count", 0)
        forks = r.get("forks_count", 0)
        commits = project_commits.get(r["name"], 0) if project_commits else 0

        star_str = str(stars) if stars else ""
        fork_str = str(forks) if forks else ""
        commits_str = str(commits) if commits else ""

        rows.append(f"| {name} | {badge} | {desc} | {star_str} | {fork_str} | {commits_str} |")

    updated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    repo_word = "repository" if len(rows) == 1 else "repositories"
    header = [
        f"> Last updated: {updated} | {len(rows)} active public {repo_word}\n",
        "| Repository | Language | Description | Stars | Forks | Commits |",
        "| --- | :---: | --- | :---: | :---: | :---: |",
    ]
    return "\n".join(header + rows)


def fetch_language_bytes(repos: list[dict]) -> dict[str, int]:
    """Aggregate byte counts across all active public repositories."""
    total: dict[str, int] = defaultdict(int)
    active = [r for r in repos if not r.get("archived") and not r.get("fork")]
    print(f"  -> Fetching per-repo language breakdown for {len(active)} repos...")
    for r in active:
        try:
            lang_data = gh_get(
                f"https://api.github.com/repos/{ORG}/{r['name']}/languages",
                retry_on_202=False,
            )
            for lang, byte_count in lang_data.items():
                total[lang] += byte_count
        except Exception as exc:
            print(f"    [warn] Could not fetch languages for {r['name']}: {exc}")
    return dict(total)


def build_lang_chart(repos: list[dict]) -> str:
    """Return a Mermaid xychart-beta horizontal bar chart of language distribution."""
    lang_bytes = fetch_language_bytes(repos)

    if not lang_bytes:
        return "<!-- no language data available -->"

    total_bytes = sum(lang_bytes.values())
    ranked = sorted(lang_bytes.items(), key=lambda x: -x[1])

    labels = []
    values = []
    for lang, byte_count in ranked:
        kb = round(byte_count / 1024, 2)
        pct = byte_count / total_bytes * 100
        labels.append(f'"{lang} ({pct:.1f}%)"')
        values.append(str(kb))

    x_axis = "[" + ", ".join(labels) + "]"
    y_vals = "[" + ", ".join(values) + "]"

    return (
        "```mermaid\n"
        "xychart-beta horizontal\n"
        '    title "Language Distribution by Code Volume (KB)"\n'
        f"    x-axis {x_axis}\n"
        '    y-axis "KB"\n'
        f"    bar {y_vals}\n"
        "```"
    )


def fetch_contributors(repos: list[dict]) -> tuple[dict, dict]:
    """Fetch and aggregate contributors across all public repos (excluding bots)."""
    user_stats = defaultdict(lambda: {"count": 0, "avatar": "", "url": ""})
    project_commits = {}
    active = [r for r in repos if not r.get("archived") and not r.get("fork")]

    print(f"  -> Fetching contributors for {len(active)} repos...")
    for r in active:
        repo_name = r["name"]
        try:
            project_commits[repo_name] = get_repo_commit_count(repo_name)
            data = gh_get(
                f"https://api.github.com/repos/{ORG}/{repo_name}/contributors?per_page=100",
                retry_on_202=False,
            )

            for c in data:
                contributions = c["contributions"]
                login = c["login"]
                if "[bot]" in login.lower():
                    continue

                user_stats[login]["count"] += contributions
                user_stats[login]["avatar"] = c["avatar_url"]
                user_stats[login]["url"] = c["html_url"]
        except Exception as exc:
            print(f"    [warn] Could not fetch contributor data for {repo_name}: {exc}")

    return dict(user_stats), project_commits


def build_contributors_section(stats: dict, limit: int = 20) -> str:
    """Build an HTML avatar grid of top contributors."""
    top = sorted(stats.items(), key=lambda x: x[1]["count"], reverse=True)[:limit]

    if not top:
        return "<!-- No contributors found -->"

    html = ['<table style="border-collapse: collapse; border: none;">']
    row_count = 0
    items_per_row = min(5, len(top))

    for login, info in top:
        if row_count % items_per_row == 0:
            if row_count > 0:
                html.append("  </tr>")
            html.append("  <tr>")

        cell = (
            f'    <td align="center" style="border: none; padding: 10px;">'
            f'<a href="{info["url"]}">'
            f'<img src="{info["avatar"]}" width="100px;" alt="{login}" style="border-radius: 50%;"/><br />'
            f'<sub><b>{login}</b></sub>'
            f'</a><br />'
            f'<sub>{info["count"]} contributions</sub>'
            f'</td>'
        )
        html.append(cell)
        row_count += 1

    while row_count % items_per_row != 0:
        html.append('    <td style="border: none;"></td>')
        row_count += 1

    html.append("  </tr>")
    html.append("</table>")

    return "\n".join(html)


def _fetch_commit_dates_graphql(repo_name: str) -> list[datetime]:
    query = """
    query($owner: String!, $name: String!, $cursor: String) {
      repository(owner: $owner, name: $name) {
        defaultBranchRef {
          target {
            ... on Commit {
              history(first: 100, after: $cursor) {
                pageInfo { hasNextPage endCursor }
                nodes { committedDate }
              }
            }
          }
        }
      }
    }
    """
    dates: list[datetime] = []
    cursor = None
    has_next = True
    pages = 0
    while has_next and pages < 20:
        result = gh_graphql(query, {"owner": ORG, "name": repo_name, "cursor": cursor})
        pages += 1
        try:
            history = (
                result.get("data", {})
                .get("repository", {})
                .get("defaultBranchRef", {})
                .get("target", {})
                .get("history", {})
            )
            if not history:
                break
            for node in history.get("nodes", []):
                dates.append(datetime.fromisoformat(node["committedDate"].replace("Z", "+00:00")))
            page_info = history.get("pageInfo", {})
            has_next = page_info.get("hasNextPage", False)
            cursor = page_info.get("endCursor")
        except Exception as e:
            print(f"    [warn] Error parsing GraphQL history for {repo_name}: {e}")
            break
    return dates


def _fetch_commit_dates_rest(repo_name: str) -> list[datetime]:
    """Fallback commit date fetcher using REST API when GH_TOKEN is not set."""
    dates: list[datetime] = []
    page = 1
    while page <= 10:
        url = f"https://api.github.com/repos/{ORG}/{repo_name}/commits?per_page=100&page={page}"
        try:
            data = gh_get(url, retry_on_202=False)
            if not isinstance(data, list) or not data:
                break
            for item in data:
                commit_info = item.get("commit", {})
                raw_date = (
                    commit_info.get("committer", {}).get("date")
                    or commit_info.get("author", {}).get("date")
                )
                if raw_date:
                    dates.append(datetime.fromisoformat(raw_date.replace("Z", "+00:00")))
            if len(data) < 100:
                break
            page += 1
        except Exception as e:
            print(f"    [warn] Error fetching REST commits for {repo_name}: {e}")
            break
    return dates


def fetch_all_time_activity(repos: list[dict]) -> tuple[list[int], list[str]]:
    """Fetch all-time weekly commit history across all active public repos."""
    active = [r for r in repos if not r.get("archived") and not r.get("fork")]
    mode = "GraphQL" if TOKEN else "REST API"
    print(f"  -> Fetching all-time history for {len(active)} repos via {mode}...")

    all_dates: list[datetime] = []
    for r in active:
        repo_name = r["name"]
        dates = _fetch_commit_dates_graphql(repo_name) if TOKEN else _fetch_commit_dates_rest(repo_name)
        if dates:
            print(f"    [info] Found {len(dates)} commits for {repo_name}")
            all_dates.extend(dates)

    now = datetime.now(timezone.utc)
    if all_dates:
        earliest = min(all_dates)
        # Start at the first day of the earliest commit's month, with at least a 12-week window
        month_start = datetime(earliest.year, earliest.month, 1, tzinfo=timezone.utc)
        min_window_start = now - timedelta(weeks=12)
        start_date = min(month_start, min_window_start)
    else:
        start_date = now - timedelta(weeks=12)

    num_weeks = (now - start_date).days // 7 + 1
    weekly_counts = [0] * num_weeks
    week_labels = [(start_date + timedelta(weeks=i)).strftime("%Y-%m-%d") for i in range(num_weeks)]

    for dt in all_dates:
        if dt >= start_date:
            week_idx = (dt - start_date).days // 7
            if 0 <= week_idx < num_weeks:
                weekly_counts[week_idx] += 1

    print(f"    [info] Total all-time commits plotted: {sum(weekly_counts)} across {num_weeks} weeks")
    return weekly_counts, week_labels


def generate_scrollable_bar_chart_svg(counts: list[int], labels: list[str]) -> tuple[str, int]:
    """Render a weekly commits bar chart as an SVG with a labeled Y-axis."""
    num_weeks = len(counts)
    # Adapt bar width so younger orgs with fewer weeks still render a clean, legible chart
    if num_weeks <= 26:
        bar_width = 18
        gap = 4
    elif num_weeks <= 60:
        bar_width = 10
        gap = 2
    else:
        bar_width = 3
        gap = 1

    height = 250
    top_margin = 50
    bottom_margin = 55
    left_margin = 45

    chart_width = max(560, left_margin + num_weeks * (bar_width + gap) + 30)
    max_count = max(counts) if counts else 1
    if max_count == 0:
        max_count = 1

    draw_height = height - top_margin - bottom_margin

    svg_parts = [
        f'<svg width="{chart_width}" height="{height}" viewBox="0 0 {chart_width} {height}" xmlns="http://www.w3.org/2000/svg">',
        '<style>text { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; font-size: 10px; fill: #767676; } .year-label { font-size: 13px; font-weight: bold; fill: #24292e; } .month-label { font-size: 9px; } .bar:hover { fill: #216e39; } .y-label { text-anchor: end; }</style>',
        f'<rect width="{chart_width}" height="{height}" fill="#ffffff" />',
        f'<text x="10" y="25" style="font-size: 16px; font-weight: bold; fill: #24292e;">{ORG} Activity History (Weekly Commits)</text>',
    ]

    num_ticks = 5
    for i in range(num_ticks):
        val = int(max_count * i / (num_ticks - 1))
        y = top_margin + draw_height - int((val / max_count) * draw_height)
        svg_parts.append(f'<text x="{left_margin - 8}" y="{y + 4}" class="y-label">{val}</text>')
        svg_parts.append(f'<line x1="{left_margin}" y1="{y}" x2="{chart_width - 10}" y2="{y}" stroke="#f0f0f0" />')

    svg_parts.append(
        f'<line x1="{left_margin}" y1="{top_margin}" x2="{left_margin}" y2="{height - bottom_margin}" stroke="#e1e4e8" />'
    )

    last_year = None
    last_month = None
    for i, count in enumerate(counts):
        if count == 0:
            color = "#ebedf0"
            bar_h = 2
        else:
            color = "#40c463"
            bar_h = max(2, int((count / max_count) * draw_height))

        x = left_margin + i * (bar_width + gap)
        y = top_margin + (draw_height - bar_h)

        svg_parts.append(
            f'<rect class="bar" x="{x}" y="{y}" width="{bar_width}" height="{bar_h}" fill="{color}" rx="1" ry="1">'
            f'<title>Week of {labels[i]}: {count} commits</title></rect>'
        )

        label_dt = datetime.strptime(labels[i], "%Y-%m-%d")
        if label_dt.year != last_year:
            svg_parts.append(f'<text x="{x}" y="{height - 10}" class="year-label">{label_dt.year}</text>')
            if last_year is not None:
                svg_parts.append(
                    f'<line x1="{x}" y1="{top_margin}" x2="{x}" y2="{height - 30}" stroke="#e1e4e8" stroke-dasharray="2,2" />'
                )
            last_year = label_dt.year

        month_key = (label_dt.year, label_dt.month)
        if month_key != last_month:
            month_name = label_dt.strftime("%b")
            svg_parts.append(
                f'<text x="{x}" y="{height - 32}" class="month-label" transform="rotate(45, {x}, {height - 32})">{month_name}</text>'
            )
            last_month = month_key

    svg_parts.append("</svg>")
    return "\n".join(svg_parts), chart_width


def _replace_marker_section(content: str, start: str, end: str, body: str) -> str:
    """Replace content between start/end markers, or append a new section."""
    new_block = f"{start}\n{body}\n{end}"
    if start in content:
        pattern = re.escape(start) + ".*?" + re.escape(end)
        return re.sub(pattern, new_block, content, flags=re.DOTALL)
    return content + f"\n\n{new_block}\n"


def inject_into_readme(
    table: str,
    chart: str,
    contributors: str,
    activity_html: str = "",
    map_html: str = "",
    hero_html: str = "",
    housing_html: str = "",
) -> None:
    with open(README_PATH, "r", encoding="utf-8") as f:
        content = f.read()

    if hero_html:
        content = _replace_marker_section(content, HERO_START_MARKER, HERO_END_MARKER, hero_html)
    if map_html:
        content = _replace_marker_section(content, MAP_START_MARKER, MAP_END_MARKER, map_html)
    if housing_html:
        content = _replace_marker_section(content, HOUSING_START_MARKER, HOUSING_END_MARKER, housing_html)

    content = _replace_marker_section(content, START_MARKER, END_MARKER, table)
    content = _replace_marker_section(content, CHART_START_MARKER, CHART_END_MARKER, chart)
    content = _replace_marker_section(content, CONTRIBUTORS_START_MARKER, CONTRIBUTORS_END_MARKER, contributors)

    if activity_html:
        content = _replace_marker_section(content, ACTIVITY_START_MARKER, ACTIVITY_END_MARKER, activity_html)

    with open(README_PATH, "w", encoding="utf-8") as f:
        f.write(content)


def main() -> None:
    print(f"Fetching repositories for org: {ORG}")
    repos = fetch_all_repos()
    print(f"  -> Found {len(repos)} total repos")

    contrib_stats, project_commits = fetch_contributors(repos)
    table = build_table(repos, project_commits)
    chart = build_lang_chart(repos)
    contributors = build_contributors_section(contrib_stats, limit=20)

    counts, labels = fetch_all_time_activity(repos)
    svg_content, chart_width = generate_scrollable_bar_chart_svg(counts, labels)

    profile_dir = os.path.dirname(README_PATH)
    os.makedirs(profile_dir, exist_ok=True)
    svg_filename = "activity_graph.svg"
    svg_path = os.path.join(profile_dir, svg_filename)

    with open(svg_path, "w", encoding="utf-8") as f:
        f.write(svg_content)

    activity_html = (
        f'<div align="center">\n'
        f'  <img src="{svg_filename}" alt="Organization Activity History" width="{chart_width}" style="max-width: 100%;" />\n'
        f'</div>'
    )

    hero_html = ""
    map_html = ""
    housing_html = ""
    try:
        print("  -> Fetching live directory data from ykdguide.github.io/directory...")
        dir_stats = fetch_directory_stats()

        hero_filename = "hero_banner.svg"
        generate_hero_banner_svg(dir_stats, out_path=os.path.join(profile_dir, hero_filename))
        hero_html = (
            '<div align="center">\n'
            '  <a href="https://ykdguide.github.io/directory/">\n'
            f'    <img src="{hero_filename}" alt="YKDguide -- Yukon-Kuskokwim Delta Housing Resources and Regional Directory" width="1060" style="max-width: 100%;" />\n'
            '  </a>\n'
            '</div>'
        )

        map_filename = "ykd_alaska_map.svg"
        generate_ykd_alaska_map_svg(dir_stats, out_path=os.path.join(profile_dir, map_filename))
        map_html = (
            '<div align="center">\n'
            '  <a href="https://ykdguide.github.io/directory/">\n'
            f'    <img src="{map_filename}" alt="Yukon-Kuskokwim Delta Regional Directory Coverage Map of Alaska" width="1060" style="max-width: 100%;" />\n'
            '  </a>\n'
            '</div>'
        )

        housing_filename = "housing_resources_chart.svg"
        generate_housing_resources_chart_svg(dir_stats, out_path=os.path.join(profile_dir, housing_filename))
        housing_html = (
            '<div align="center">\n'
            '  <a href="https://ykdguide.github.io/directory/">\n'
            f'    <img src="{housing_filename}" alt="Housing Resources Guide Breakdown by Category" width="1060" style="max-width: 100%;" />\n'
            '  </a>\n'
            '</div>'
        )
    except Exception as exc:
        print(f"    [warn] Could not regenerate directory visuals: {exc}")

    inject_into_readme(table, chart, contributors, activity_html, map_html, hero_html, housing_html)
    print("README, hero banner, coverage map, housing chart, and activity graph updated successfully.")


if __name__ == "__main__":
    main()
