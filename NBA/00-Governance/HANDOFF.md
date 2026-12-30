# Handoff

Rewritten at the end of every session. One page at most.

**Updated:** 2026-12-30

## State

- The data pipeline (1.5.0) runs on `main` by itself, with 8 checks and a second calculation of every table. Every run so far succeeded.
- It runs every day from October to June, Monday, Wednesday and Friday in July, Sunday in August and September. Since 2026-12-30 it starts every hour from 12:47 to 16:47 UTC and at 21:47 UTC, because GitHub ran only one or two of the three starts a day there were before. A start that finds nothing new at the source stops within seconds (`quick.py`).
- Workbook 1.003.00: Refresh All worked in the owner's Excel on 2026-12-29 and took 1 to 2 minutes. Pasted names were not found, and the owner looked for "My own points" on Fantasy. Both led to changes in 1.004.00.
- Workbook 1.004.00 is delivered. It has the five extras (9C) and the Tonight sheet (9D). The owner has not tested it in Excel yet.

## Done in this session

- Pipeline 1.5.0: more statistics in `team_games.csv` and `player_history.csv`.
- Matchup Props with fantasy points, efficiency and true shooting %; teams game by game on Trends; grey for few games also in the home or away average on Props; "Games through" on every analysis sheet; the Dictionary explains the short names.
- Tonight: every player of a day, as one list or game by game. The owner chose both layouts from pictures.
- Names (`names.py`): pasted names are found with hidden characters, accents, or a team and position around them. A name spelled as in the data does not need the new array formulas.
- The choice of the fantasy scoring moved from Start to Fantasy, cell E35.
- Two independent reviews. One recalculated about 540,000 cells and found no wrong number. The other looked for trouble in real Excel: no formula may name a range that holds its own cell, which `test_excel_columns.py` now refuses.

## Next

1. The owner tests workbook 1.004.00 in Excel (see below). Then close Stage 9.
2. Stage 10, the Draft sheet, in September 2027.

## What only Excel can show

- Pasted names: copy "Cade Cunningham", "Egor Demin" and "Anthony Edwards" from a web page to Fantasy. All three must be found.
- Tonight: the lists in the yellow cells Day and Game, the headings in "Game by game", and the printed pages (only filled rows).
- Own points: on Fantasy, type 5 at steals, pick "My own points" in E35 and click Refresh All. The sheet Scoring must show the 5, and the red line must go away.
- How long Refresh All takes now, compared with 1 to 2 minutes.

## Still unproven

- New games in the morning. With three starts a day they came at 20:03 UTC on 2026-12-28 and at 17:17 UTC on 2026-12-29; the source had them at about 12:30 UTC. Look at the first days with six starts.

## Good to know

- Excel gives a function like ROUND a whole column only directly in SUMPRODUCT or in an array formula; in SUMPRODUCT(SMALL(ROUND(column))) it takes the row of the cell. LibreOffice, which runs the tests, does not. That made 1.002.00 list wrong players. `test_excel_columns.py` refuses the pattern.
- LibreOffice does not update chart titles that are linked to a cell, and draws a missing season as zero. It uses only the first conditional format that fits, Excel all that do not clash.
- Percentages against the NBA average and ranks rest on averages with two decimals, so a percentage can be off by one point. All sheets use the same numbers.
- On Matchup Props the team average holds everyone at the position, the NBA average only players with 20+ minutes. So the NBA average is usually higher. The notes on the sheet say so.
- The source has listed only guard, forward and center since 2024-25. Point guard, shooting guard and so on would be guesses.
- Player, Matchup Props, Tonight, Props and Fantasy take a player's team from the roster file, not from the latest game.
- GitHub runs the workbook tests in two jobs, each with several files in one process. A file that changes the program for its own tests must undo it, or later files fail there although they pass alone.
- A pull request that changes the columns of the data makes the tests of the workbook on `main` fail once the new files are published. The next pull request must bring the workbook that fits.
- Expect about 40 to 80 MB of git growth per season from daily commits.

## Unfinished work

None. Offered to the owner, not decided: a copy of the workbook with the data inside for phones.
