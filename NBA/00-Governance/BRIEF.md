# Brief

## Goal

Fetch detailed NBA data with Python on GitHub, look for trends and edge cases, and load the results into Excel with Power Query.

## Requirements

- Runs only on GitHub: nothing to install or run on a personal computer except Excel.
- Output is Excel-ready: flat tables, one header row, correct data types, CSV.
- Every endpoint and parameter is checked against the current `swar/nba_api` documentation, and each table says which source it came from.

## Findings, 2026-12-24

1. The `nba_api` README says `stats.nba.com` does not respond to many cloud-hosting addresses, Azure included. GitHub's hosted runners are on Azure. Not yet tested from a runner.
2. The [NBA.com terms](https://www.nba.com/termsofuse), section 9, do not allow NBA Statistics to be used "in connection with any gambling activity (including legal gambling activity)", or in a comprehensive, regularly updated database without consent.
3. [`sportsdataverse-data`](https://github.com/sportsdataverse/sportsdataverse-data) publishes NBA player box scores, team box scores and schedules as CSV release files on GitHub. The current-season files were updated on 2026-12-24. The repository is labelled CC BY 4.0; the data comes from ESPN, whose own terms are not yet checked.

## Open questions

1. Data source.
2. What the tables should cover, and how many seasons.
3. Whether betting lines are needed, and from where.
4. How often it updates.
5. Workflow files must sit in `.github/workflows/`, outside `NBA/`.
