# Handoff

Rewritten at the end of every session. One page at most.

**Updated:** 2026-12-31

## State

- The data pipeline (1.5.0) runs on `main` by itself, with 8 checks and a second calculation of every table. Every run so far succeeded.
- It runs every day from October to June, Monday, Wednesday and Friday in July, Sunday in August and September. Since 2026-12-30 it starts every hour from 12:47 to 16:47 UTC and at 21:47 UTC, because GitHub ran only one or two of the three starts a day there were before. A start that finds nothing new at the source stops within seconds (`quick.py`).
- Workbook 1.003.00: Refresh All worked in the owner's Excel on 2026-12-29 and took 1 to 2 minutes. Pasted names were not found, and the owner looked for "My own points" on Fantasy. Both led to changes in 1.004.00.
- Workbook 1.004.00 has the five extras (9C) and the Tonight sheet (9D). The owner opened it on 2026-12-30: Tonight worked, but its team rows were hard to tell from the players' rows.
- Workbook 1.005.00 has clearer team rows on Tonight and the Milestones sheet (9E). The owner reported on 2026-12-30 that it works after Refresh All.
- Workbook 1.006.00 added Tonight Milestones (9F). The owner had not reported an Excel test when 1.007.00 followed.
- Workbook 1.007.00 is delivered: five sheets for a live fantasy draft (10A). It holds everything of 1.006.00. Not tested in Excel yet.

## Done in this session

- Pipeline 1.5.0: more statistics in `team_games.csv` and `player_history.csv`.
- Tonight, both layouts, which the owner chose from pictures. Milestones, after the tab "Player Milestones" of the NFL workbook: for it, `PlayerGames` now keeps the games of a player together. Tonight Milestones joins the two, one line of steps per player.
- Matchup Props with fantasy points, efficiency and true shooting %; teams game by game on Trends; "Games through" on every analysis sheet; the Dictionary explains the short names.
- Names (`names.py`): pasted names are found with hidden characters, accents, or a team and position around them.
- The choice of the fantasy scoring moved from Start to Fantasy, cell E35.
- Draft, Draft Teams, Draft Positions, Draft History, Draft Nights, brought forward from September 2027 at the owner's request. They saw pictures first and wanted all five.
- Independent reviews of the numbers and of what real Excel may do differently. For Draft they found what LibreOffice hides: names that are cut and pasted, the Enter key in dropdowns, and a color rule that Excel may refuse.

## Next

1. The owner tests workbook 1.007.00 in Excel (see below) and may delete Draft sheets they don't need. Then close Stage 9 and 10A.
2. Ask the owner whether ESPN's own positions (several per player) are worth a new source. Until then Draft says that ESPN may list more.
3. Fantasy: make its yellow cells safe against cut and paste, as Draft's are (`draft.py`, reading out of a wider range).
4. 10B, the new season, in October 2027: look at the Draft sheets before the first game.

## What only Excel can show

- Pasted names: copy "Cade Cunningham", "Egor Demin" and "Anthony Edwards" from a web page to Fantasy. All three must be found.
- Tonight: the lists in the yellow cells Day and Game, the headings in "Game by game", and the printed pages (only filled rows).
- Tonight Milestones: both layouts, the yellow cells "Steps for" and "Highlight by", and how quickly the sheet answers a change.
- Own points: on Fantasy, type 5 at steals, pick "My own points" in E35 and click Refresh All. The sheet Scoring must show the 5, and the red line must go away.
- Draft: no repair message on opening; how fast the lists follow a typed name; a name dragged to another cell; what Enter takes in the dropdown of My picks; whether red marks stay after pasting.
- How long Refresh All takes now, compared with 1 to 2 minutes.

## Still unproven

- New games in the morning. The source has them at about 12:30 UTC. They came at 20:03 UTC on 2026-12-28 and at 17:17 UTC on 2026-12-29 with three starts a day. On 2026-12-30, the first day with six, GitHub ran only one of them: due at 19:55 UTC, it waited for a machine until 21:46. Look at the next days. If mornings stay rare, ask the owner whether another way to start is worth it.

## Good to know

- Excel keeps a sort that somebody put on a data sheet, also at a refresh. Milestones and Tonight Milestones then show no steps and say how to undo it.
- No formula may name a range that holds its own cell: Excel would call it a circle. `test_excel_columns.py` refuses it.
- Excel gives a function like ROUND a whole column only directly in SUMPRODUCT or in an array formula; in SUMPRODUCT(SMALL(ROUND(column))) it takes the row of the cell. LibreOffice, which runs the tests, does not. That made 1.002.00 list wrong players. `test_excel_columns.py` refuses the pattern.
- LibreOffice does not update chart titles that are linked to a cell, and draws a missing season as zero. It uses only the first conditional format that fits, Excel all that do not clash.
- Percentages against the NBA average and ranks rest on averages with two decimals, so a percentage can be off by one point. All sheets use the same numbers.
- On Matchup Props the team average holds everyone at the position, the NBA average only players with 20+ minutes. So the NBA average is usually higher. The notes on the sheet say so.
- The source has listed only guard, forward and center since 2024-25. Point guard, shooting guard and so on would be guesses.
- Player, Matchup Props, Milestones, Tonight, Props, Fantasy and Draft take a player's team from the roster file, not from the latest game.
- GitHub runs the workbook tests in five jobs, most with several files in one process. The two Draft files keep about 3 GB: with another file behind them the machine runs out of memory and stops without an error message. A file that changes the program for its own tests must undo it, or later files fail there although they pass alone.
- A pull request that changes the columns of the data makes the tests of the workbook on `main` fail once the new files are published. The next pull request must bring the workbook that fits.
- Expect about 40 to 80 MB of git growth per season from daily commits.

## Unfinished work

None. Offered to the owner, not decided: a copy of the workbook with the data inside for phones.
