# .github

This repository contains the organization-wide configuration and profile metadata for **YKDguide** (Yukon-Kuskokwim Delta Housing Resources & Regional Directory).

## Repository Structure

- **`profile/`**: Contains the [Organization Profile README](profile/README.md) and generated visual assets (`hero_banner.svg`, `ykd_alaska_map.svg`, `housing_resources_chart.svg`, and `activity_graph.svg`).
- **`scripts/`**: On-demand automation scripts (`update_readme.py`, `generate_map.py`, `generate_visuals.py`, and `alaska_geo.json`) for refreshing repository statistics, the branded hero banner, the Alaska/YKD regional directory coverage map, the housing resources breakdown chart, language distribution, activity history, and contributor highlights.
- **`.github/workflows/`**: Manual (`workflow_dispatch`) GitHub Actions workflow to update the organization profile on demand.

## Updating the Organization Profile On-Demand

Run the updater script locally from the repository root:

```bash
python scripts/update_readme.py
```

For higher GitHub API rate limits (and GraphQL commit history), set `GH_TOKEN` before running:

```bash
GH_TOKEN=<your-github-token> python scripts/update_readme.py
```

You can also trigger the update directly from GitHub under **Actions > Update README with Org Projects > Run workflow**.
