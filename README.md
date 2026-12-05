# .github

This repository contains the organization-wide configuration and profile metadata for **YKDguide** (Yukon-Kuskokwim Delta Housing Resources & Regional Directory).

## Repository Structure

- **`profile/`**: Contains the [Organization Profile README](profile/README.md) and related assets (such as the organization activity graph).
- **`scripts/`**: On-demand automation script (`update_readme.py`) for refreshing repository statistics, language distribution, activity history, and contributor highlights.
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
