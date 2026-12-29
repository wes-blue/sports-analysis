# Handoff

Rewritten at the end of every session. One page at most.

**Updated:** 2026-12-28

## State

- The data pipeline runs on `main` by itself, with 8 checks and a second calculation of every table. Every run so far succeeded, and on 2026-12-27 a run started by the schedule brought in new games for the first time.
- New update times, chosen by the owner on 2026-12-27: every day from October to June, Monday, Wednesday and Friday in July, Sunday in August and September. Three starts a day, but one that finds nothing new at the source stops within seconds (`quick.py`).
- Workbook 1.001.00 passed the owner's Excel test on 2026-12-26: everything works, Refresh All takes under a minute. It is in `05-Archived` now.
- Workbook 1.002.00 added the Matchup Props sheet (Stage 8), but listed wrong players in the owner's Excel. Do not use it. 1.002.01 fixed that, 1.002.02 and 1.002.03 are easier to read. The owner keeps all three views.
- Workbook 1.003.00 adds the six ideas of Stage 9B: own fantasy points on every sheet, past meetings, a few-games warning, data status, Dictionary, and efficiency with season totals. The owner has not tested it in Excel yet.
- The owner checked the Rank column on Props in Excel: a mix of numbers, so it does not have the mistake of 1.002.00.

## Done in this session

- Stage 8: `player_history.csv` and the Matchup Props sheet, with two independent reviews.
- Stage 9A: `team_games.csv`, and ten more columns in `defense_by_position.csv`.
- Stage 9B: the owner chose the six ideas from before and after pictures. Two teams built them, two others reviewed them. One review recalculated about 769,000 averages with own points and found none wrong; season totals could be off by 1, which is fixed. The other looked for trouble in real Excel and led to clearer texts.
- From the fix of 1.002.01: Excel gives a function like ROUND a whole column only directly in SUMPRODUCT or in an array formula; in SUMPRODUCT(SMALL(ROUND(column))) it takes the row of the cell. LibreOffice, which runs the tests, does not. `test_excel_columns.py` now refuses the pattern in every formula. Only the 120 sort keys of the new sheet had it.

## Next

1. Look at the first runs with the new times. Then close 5D: seven runs in a row had succeeded on 2026-12-27, four of them started by the schedule.
2. The owner tests workbook 1.003.00 in Excel (see below). Then ask when to build 9C, the five extras: planned, not started.
3. Stage 10, the Draft sheet, in September 2027.

## What only Excel can show

- Own points: on Fantasy, type another number, for example 5 at steals. On Start pick "My own points" and click Refresh All. The sheet Scoring must show the 5, and the red line on Fantasy must go away.
- How long Refresh All takes now. It calculates own points for about 95,000 games.
- The NBA average on Matchup Props equals the one on Props.

## Still unproven

- A scheduled start that stops early on GitHub, and new games in the morning. On 2026-12-28, the first full day with the new times, GitHub ran one of the three starts, at 20:03 UTC; the source had the games at 12:27 UTC. If the morning starts are skipped again, propose more start times to the owner.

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

None. Offered to the owner, not decided: a sheet with all players of all games of a day, and a copy of the workbook with the data inside for phones.
