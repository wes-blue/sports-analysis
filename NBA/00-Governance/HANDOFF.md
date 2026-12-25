# Handoff

Rewritten at the end of every session. One page at most.

**Updated:** 2026-12-25

## State

Stages 1 (foundation) and 2 (data pipeline) are done and independently reviewed. Everything is in draft pull request 16. The first data files are in `../20-Projects/nba-pipeline/data/`. There is no daily update and no workbook yet.

## Done

- Stage 1: project folders, rules, README, plan, table definitions, fantasy scoring file, data credit.
- Stage 2: the pipeline, its tests and the first published tables, through 2026-12-23. All 8 checks pass for all 10 seasons. Every row is calculated twice by separately written code.

## Facts for Stages 3 and 4

- One update downloads about 200 MB, takes well under a minute and always recalculates all 10 seasons.
- Exit codes: 0 published, 3 nothing new, 4 held, 1 program failure. The workflow must open an issue for 1 and 4, and for every output line that starts with `ALERT`. A game without a result after two days is such a line, so it also covers a source that stopped updating.
- The workflow needs a manual start with `--allow-fewer` as an option.
- Python 3.11 or later, no packages. `requirements-dev.txt` is for the tests only.
- The source files were updated at 12:26 UTC on 2026-12-24.
- Expect 25 to 40 MB of git growth per season from daily commits.
- Power Query: set every column type by hand, with `year_month` as text. In October nearly every value looks like a whole number.
- `known_gaps.csv` rows with the effect `New, not reviewed yet` can appear only if `MAX_NEW_ERRORS_PER_DATE` in `settings.py` is above 0.

## Next

Stage 3 in `PLAN.md`: 3A daily run, 3B alerts and upkeep, 3C tests on every change.

## Waiting on the owner

- Decide what a new source error does. As approved in 2D, any new error stops the update until someone lists it. In 2025-26 that would have happened 8 times, and the source has corrected none of them. Alternative: publish when at most 2 games of a date are affected, mark them in `known_gaps.csv`, and open an alert.
- Approve the start of Stage 3.
- Nothing to merge yet: Stages 3 and 4 are added to the same pull request, and the owner merges it at step 5B.

## Unfinished work

None. Branch `agents/great-gates-qp3936`.
