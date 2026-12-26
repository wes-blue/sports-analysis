# Handoff

Rewritten at the end of every session. One page at most.

**Updated:** 2026-12-26

## State

Stages 1 to 4 are done. The data pipeline runs daily on `main`. Workbook 1.000.00 passed the owner's test in desktop Excel on 2026-12-26: it opens, Refresh All takes about 15 seconds, and a missing season is a gap in the chart.

Stage 5 is running. The independent review is finished and its findings are fixed on branch `agents/great-gates-qp3936`, in the pull request that also holds the workbook.

The new data files (7A) are in the same pull request. The workbook 1.001.00 (6 and 7B to 7E) is built and reviewed, and waits for these files on `main`.

## Done in this session

- Compared 10 seasons with Basketball-Reference: every game's date, teams and score, and every player's games and averages. `TABLES.md` sections 1 and 4 say what still differs.
- Corrected 16 wrong game appearances and 4 wrong dates, with two new lists in `config/`: `player_line_fixes.csv` and `game_date_fixes.csv`.
- Lachlan Olbrich's 22 missing games of 2025-26 are now listed in the known gaps.
- New alerts: a game missing from the schedule, a player with two IDs, a schedule without games left, and a next-season schedule that cannot be read yet.
- The licence section says that the NBA files are CC BY 4.0.
- `PLAN.md` has the owner's new requests as Stages 6 to 8.
- New data files: every player's single games, the whole schedule, and one row per fantasy player. See `TABLES.md` 2.8 to 2.10.

## Next

1. The owner merges the pull request. The update then starts by itself and publishes the corrected files and the new ones.
2. Watch the daily runs (5D).
3. Open the pull request with workbook 1.001.00. After the merge, the owner tests it once in Excel.

## Waiting on the owner

- Merge the pull request.

## Still unproven

- A scheduled run that commits new data by itself. The first chance is 2026-12-26.

## Good to know

- Workbook 1.000.00 still uses the old rule for 0-minute rows in its game log, so a few players of older seasons show one game fewer there than in the tables. 6D corrects it.
- GitHub started the first scheduled run four and a half hours late.
- The source files of 2017-18 and 2018-19 write `--` for a missing plus-minus. The game log query treats it as blank.
- LibreOffice does not update chart titles that are linked to a cell, and draws a missing season as zero. Excel does neither.
- Expect 25 to 40 MB of git growth per season from daily commits.

## Unfinished work

None besides the pull request.
