# Handoff

Rewritten at the end of every session. One page at most.

**Updated:** 2026-12-25

## State

Stages 1 (foundation), 2 (data pipeline) and 3 (daily automation) are done and independently reviewed. Everything is in draft pull request 16, not merged. The data files are in `../20-Projects/nba-pipeline/data/`, through 2026-12-23. The daily update starts only when the owner merges (step 5B). There is no workbook yet.

## Done

- Stage 1: project folders, rules, README, plan, table definitions, fantasy scoring file, data credit.
- Stage 2: the pipeline, its tests and the published tables for 10 seasons. Every row is calculated twice by separately written code.
- Stage 3: `nba-daily.yml` (update, commit, alert issue) and `nba-ci.yml` (tests and a trial update on pull requests). How it works and what to do about an alert: `../20-Projects/nba-pipeline/README.md`.

## Facts for Stage 4

- The published files are read from `https://raw.githubusercontent.com/wes-blue/sports-analysis/main/NBA/20-Projects/nba-pipeline/data/<file>`. They exist there only after the merge; until then test against the branch name in place of `main`.
- `seasons.csv` lists the seasons, the `player_months` file of each and the address of its game-by-game file at the source.
- Set every column type by hand, with `year_month` as text and IDs as text. In October nearly every value looks like a whole number.
- Fantasy columns (`fp_<name>_pg`) depend on the scoring file, so a query must not fail when one is added or renamed.
- The build environment has no Excel.

## Next

Stage 4 in `PLAN.md`: 4A data connections, 4B analysis sheets.

## Waiting on the owner

- Approve the start of Stage 4.
- Nothing to merge yet: Stage 4 is added to the same pull request, and the owner merges it at step 5B.

## For step 5B

- The merge itself starts the first daily run. Check that it commits the data, then that the next scheduled run starts.
- Expect 25 to 40 MB of git growth per season from daily commits.

## Unfinished work

None. Branch `agents/great-gates-qp3936`.
