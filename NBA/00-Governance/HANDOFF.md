# Handoff

Rewritten at the end of every session. One page at most.

**Updated:** 2026-12-30

## State

- The data pipeline runs on `main` by itself, with 8 checks and a second calculation of every table. Every run so far succeeded, and on 2026-12-27 a run started by the schedule brought in new games for the first time.
- New update times, chosen by the owner on 2026-12-27: every day from October to June, Monday, Wednesday and Friday in July, Sunday in August and September. A start that finds nothing new at the source stops within seconds (`quick.py`). Since 2026-12-30 it starts every hour from 12:47 to 16:47 UTC and at 21:47 UTC, because GitHub ran only one or two of the three starts a day there were before.
- Workbook 1.001.00 passed the owner's Excel test on 2026-12-26: everything works, Refresh All takes under a minute. It is in `05-Archived` now.
- Workbook 1.002.00 added the Matchup Props sheet (Stage 8), but listed wrong players in the owner's Excel. Do not use it. 1.002.01 fixed that, 1.002.02 and 1.002.03 are easier to read. The owner keeps all three views.
- Workbook 1.003.00 adds the six ideas of Stage 9B: own fantasy points on every sheet, past meetings, a few-games warning, data status, Dictionary, and efficiency with season totals. Refresh All worked in the owner's Excel on 2026-12-29 and took 1 to 2 minutes. Two problems: names pasted from a web page were not found, and "My own points" was looked for on Fantasy but is on Start. Both are fixed in 1.004.00.
- The owner checked the Rank column on Props in Excel: a mix of numbers, so it does not have the mistake of 1.002.00.

## Done in this session

- Stage 8: `player_history.csv` and the Matchup Props sheet, with two independent reviews.
- Stage 9A: `team_games.csv`, and ten more columns in `defense_by_position.csv`.
- Stage 9B: the owner chose the six ideas from before and after pictures. Two teams built them, two others reviewed them. One review recalculated about 769,000 averages with own points and found none wrong; season totals could be off by 1, which is fixed. The other looked for trouble in real Excel and led to clearer texts.
- From the fix of 1.002.01: Excel gives a function like ROUND a whole column only directly in SUMPRODUCT or in an array formula; in SUMPRODUCT(SMALL(ROUND(column))) it takes the row of the cell. LibreOffice, which runs the tests, does not. `test_excel_columns.py` now refuses the pattern in every formula. Only the 120 sort keys of the new sheet had it.

## Next

1. Pipeline 1.5.0 brings the columns for 9C. Once it has published them, the tests of workbook 1.003.00 no longer fit the data: the next pull request must bring workbook 1.004.00.
2. Workbook 1.004.00: the five extras (9C) and the Tonight sheet (9D), being built. Independent review, then the owner's Excel test.
3. Stage 10, the Draft sheet, in September 2027.

## What only Excel can show

- Own points: on Fantasy, type another number, for example 5 at steals. On Start pick "My own points" and click Refresh All. The sheet Scoring must show the 5, and the red line on Fantasy must go away.
- How long Refresh All takes now. It calculates own points for about 95,000 games.
- The NBA average on Matchup Props equals the one on Props.

## Still unproven

- New games in the morning. With three starts a day they came at 20:03 UTC on 2026-12-28 and at 17:17 UTC on 2026-12-29; the source had them at about 12:30 UTC. Look at the first days with six starts.

## Good to know

- On Matchup Props the team average holds everyone at the position, the NBA average only players with 20+ minutes. So the NBA average is usually higher. The notes on the sheet say so.
- The source has listed only guard, forward and center since 2024-25. Point guard, shooting guard and so on would be guesses.
- GitHub started the scheduled runs of 2026-12-26 and 2026-12-27 about four and a half hours late. The source published at about 7:30 am US Eastern on each of the last four days.
- Player, Matchup Props, Props and Fantasy take a player's team from the roster file, not from the latest game.
- When the workbook refreshes, it leaves out upcoming games of earlier days.
- LibreOffice does not update chart titles that are linked to a cell, and draws a missing season as zero. Excel does neither.
- GitHub runs all test files of the workbook in one process. A file that changes the program for its own tests must undo it, or later files fail there although they pass alone.
- Expect about 40 to 80 MB of git growth per season from daily commits.

## Unfinished work

None. Offered to the owner, not decided: a copy of the workbook with the data inside for phones.
