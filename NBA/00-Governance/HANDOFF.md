# Handoff

Rewritten at the end of every session. One page at most.

**Updated:** 2026-12-28

## State

- The data pipeline runs on `main` by itself, with 8 checks and a second calculation of every table. Every run so far succeeded, and on 2026-12-27 a run started by the schedule brought in new games for the first time.
- New update times, chosen by the owner on 2026-12-27: every day from October to June, Monday, Wednesday and Friday in July, Sunday in August and September. Three starts a day, but one that finds nothing new at the source stops within seconds (`quick.py`).
- Workbook 1.001.00 passed the owner's Excel test on 2026-12-26: everything works, Refresh All takes under a minute. It is in `05-Archived` now.
- Workbook 1.002.00 added the Matchup Props sheet (Stage 8). In the owner's Excel it opened and refreshed, but the new sheet listed wrong players. Do not use it.
- Workbook 1.002.01 fixed that. The owner's pictures show the right players in views 2 and 3, with the same numbers as our own calculation. The owner keeps all three views.
- Workbook 1.002.02 takes away the repeated headings under views 1 and 2, which looked like the headings of the next view, and leaves more space between the views.
- Workbook 1.002.03 adds a hint under the two yellow player cells of view 3, because Excel shows the arrow of a list only after a click. The other sheets are unchanged. It is merged.
- The owner checked the Rank column on Props in Excel: a mix of numbers, so it does not have the mistake of 1.002.00.

## Done in this session

- Stage 8A: `player_history.csv`, every current player's totals this season and over the past 3, 5 and 9, at home, away and against each team.
- Stage 8B: Matchup Props with three views. The owner chose from pictures: all three views, guards, forwards and centers as the source lists them, averages of the same position, and a cell for the past seasons.
- Two independent reviews of 8A and 8B. One recalculated the whole data file and about 72,000 cells of the sheet and found no wrong number in normal use. Both led to clearer headings, notes and messages.
- The fix of 1.002.01. Excel gives a function like ROUND a whole column only directly in SUMPRODUCT or in an array formula; in SUMPRODUCT(SMALL(ROUND(column))) it takes the row of the cell. LibreOffice, which runs the tests, does not. `test_excel_columns.py` now refuses the pattern in every formula. Only the 120 sort keys of the new sheet had it.

## Next

1. Look at the first runs with the new times. Then close 5D: seven runs in a row had succeeded on 2026-12-27, four of them started by the schedule.
2. Stage 9 of the plan. 9A, the new data, is in a pull request of its own, which the owner merges first. The update that the merge starts publishes `team_games.csv` and ten more columns in `defense_by_position.csv`. Then 9B, workbook 1.003.00 with the six ideas the owner approved from pictures on 2026-12-28. After it 9C, the five extras: planned, not started.
3. Stage 10, the Draft sheet, in September 2027.

## What only Excel can show

- The NBA average on Matchup Props equals the one on Props.

## Still unproven

- A scheduled start that stops early on GitHub, and how early in the morning the new games arrive with the new times.

## Good to know

- On Matchup Props the team average holds everyone at the position, the NBA average only players with 20+ minutes. So the NBA average is usually higher. The notes on the sheet say so.
- The source has listed only guard, forward and center since 2024-25. Point guard, shooting guard and so on would be guesses.
- GitHub started the scheduled runs of 2026-12-26 and 2026-12-27 about four and a half hours late. The source published at about 7:30 am US Eastern on each of the last four days.
- Player, Matchup Props, Props and Fantasy take a player's team from the roster file, not from the latest game.
- When the workbook refreshes, it leaves out upcoming games of earlier days.
- LibreOffice does not update chart titles that are linked to a cell, and draws a missing season as zero. Excel does neither.
- Expect about 40 to 80 MB of git growth per season from daily commits.

## Unfinished work

Stage 9: the pull request with the new data, and workbook 1.003.00. Until 1.003.00 is merged, the test that the committed workbook equals a fresh build fails, because `defense_by_position.csv` has more columns than when 1.002.03 was built. That is expected; 1.002.03 itself still works.
