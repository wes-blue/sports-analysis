# Handoff

Rewritten at the end of every session. One page at most.

**Updated:** 2026-12-25

## State

Stage 1 (foundation) is done and independently reviewed. It is in draft pull request 16. Stage 2 (data pipeline) is not started. There is no deliverable yet: no pipeline, published data, workflow or workbook.

## Done

- Stage 1: project folders, rules, README, plan, table definitions, fantasy scoring file, data credit.

## Facts for Stage 2

- Files answer without a login at `https://github.com/sportsdataverse/sportsdataverse-data/releases/download/<release>/<file>`; releases and file names are in `TABLES.md` section 5. The ten seasons together are about 210 MB. On 2026-12-24 the current files were updated at 12:26 UTC.
- A trial calculation on 2026-12-25 confirmed that the season types, possessions, fantasy scoring and check rules in `TABLES.md` can be computed for all 10 seasons, and an independent reviewer recalculated the player, team and defense tables from the definitions and matched well-known official figures. The corrections from that review are in `TABLES.md`.
- In the schedule, `season_type` 2 is regular season, 3 playoffs, 5 play-in; `type_abbreviation` `CC` is the NBA Cup final. Use only `STATUS_FINAL` games.
- `sc_` columns are not full-game figures. `total_turnovers` and points in the paint are blank for 2017-18. `total_rebounds` includes team rebounds until early 2021.

## Next

Stage 2 in `PLAN.md`:

1. 2A, download.
2. 2B, clean.
3. 2C, calculate the published tables.
4. 2D, check.

## Waiting on the owner

- Confirm the table list (`TABLES.md`) and the fantasy scoring (`../20-Projects/nba-pipeline/config/fantasy_scoring.csv`).
- Nothing to merge yet: Stages 2 to 4 are added to the same pull request, and the owner merges it at step 5B.

## Unfinished work

Branch `agents/great-gates-qp3936`.
