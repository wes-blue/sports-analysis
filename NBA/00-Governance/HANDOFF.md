# Handoff

Rewritten at the end of every session. One page at most.

**Updated:** 2027-01-02

## State

- The data pipeline (1.5.0) runs on `main` by itself, with 8 checks and a second calculation of every table. Every run so far succeeded.
- It runs every day from October to June, Monday, Wednesday and Friday in July, Sunday in August and September. Since 2026-12-30 it starts every hour from 12:47 to 16:47 UTC and at 21:47 UTC, because GitHub ran only one or two of the three starts a day there were before. A start that finds nothing new at the source stops within seconds (`quick.py`).
- The owner tested 1.003.00, 1.004.00 and 1.005.00 in Excel. What they found (pasted names, "My own points", team rows on Tonight) is fixed.
- The clock (`nba-clock.yml`, `scripts/clock.sh`) runs on `main` since 2027-01-01 01:25 UTC and is on trial. It waits 30 minutes, starts itself again and starts the update when the source has new files. The owner has set the wait: environment `nba-clock`, wait timer 30. It ran through its first night without a gap.
- Code checks (`nba-checks/`, `nba-checks.yml`): five rule-based tools, without AI, on every pull request, and a list of the comments that switch a rule off. The owner chose NBA only, report only. First result: nothing from four of them, 85 places from ruff, all read, no mistake among them.
- Workbook 1.007.01 is built and waits for the owner's merge and Excel test: on Fantasy, names can be dragged, or cut and pasted, without breaking the formulas (10B). It looks like 1.007.00.
- 1.007.00 has five sheets for a live fantasy draft (10A). The owner reported on 2026-12-31 that Draft works after Refresh All. They have not reported on the other four Draft sheets and on Tonight Milestones.
- The owner decided on 2026-12-31 to keep one position per player, not to add ESPN's.

## Done in this session

- Pipeline 1.5.0: more statistics in `team_games.csv` and `player_history.csv`.
- Tonight, both layouts, which the owner chose from pictures. Milestones, after the tab "Player Milestones" of the NFL workbook: for it, `PlayerGames` now keeps the games of a player together. Tonight Milestones joins the two, one line of steps per player.
- Matchup Props with fantasy points, efficiency and true shooting %; teams game by game on Trends; "Games through" on every analysis sheet; the Dictionary explains the short names.
- Names (`names.py`): pasted names are found with hidden characters, accents, or a team and position around them.
- The choice of the fantasy scoring moved from Start to Fantasy, cell E35.
- Draft, Draft Teams, Draft Positions, Draft History, Draft Nights, brought forward from September 2027 at the owner's request. They saw pictures first and wanted all five.
- Fantasy, moving names: two independent reviews, one of the numbers and one of what real Excel may do. They found that an empty E35 broke the points on other sheets, and three gaps in the tests. All are fixed.
- Independent reviews of the numbers and of what real Excel may do differently. For Draft they found what LibreOffice hides: names that are cut and pasted, the Enter key in dropdowns, and a color rule that Excel may refuse.

## Next

1. The clock: the trial, see "Still unproven".
2. Code checks: tidy the 23 leftovers that ruff lists, then offer mypy as the next tool. pytest 9.0.2 in the workbook's `requirements-dev.txt` has a known security fault, fixed in 9.0.3; only the tests use it.
3. The names typed on Props and in the single yellow cells of other sheets still break their formulas when another cell is dragged onto them. Offer the owner the same way as on Fantasy (`_as_typed` in `fantasy.py`).
4. 10C, the new season, in October 2027: look at the Draft sheets before the first game.

## What only Excel can show

- Fantasy: drag a name onto another one, or cut and paste it. No cell may show `#REF!`, and the sheet must follow. The old cell loses its color and its list; that is Excel's way.
- Pasted names: copy "Cade Cunningham", "Egor Demin" and "Anthony Edwards" from a web page to Fantasy. All three must be found.
- Tonight: the lists in the yellow cells Day and Game, the headings in "Game by game", and the printed pages (only filled rows).
- Tonight Milestones: both layouts, the yellow cells "Steps for" and "Highlight by", and how quickly the sheet answers a change.
- Own points: on Fantasy, type 5 at steals, pick "My own points" in E35 and click Refresh All. The sheet Scoring must show the 5, and the red line must go away.
- Draft: what Enter takes in the dropdown of My picks, and whether red marks stay after pasting. Opening, typing, dragging and pasting names work.
- How long Refresh All takes now, compared with 1 to 2 minutes.

## Still unproven

- New games in the morning. The source has them at about 12:30 UTC. With GitHub's timer alone they came between 17:17 and 21:47 UTC, whether it had three starts a day or six. GitHub's documents neither forbid nor promise a workflow that starts itself.
- The trial of the clock: 14 mornings with games. Compare the time of the commit "NBA data through" with 13:30 UTC. Keep the clock if at least 12 are earlier, two clocks never wait together for a whole round of 30 minutes, and a stopped clock comes back within a day. Do not count mornings with a GitHub outage. Otherwise remove it and offer the owner a timer in their Google account (Apps Script, needs a key).
- First morning of the trial, 2027-01-01: the source changed its files from 12:25 to 12:28 UTC, the clock started the update at 12:33 and the 9 games were on `main` at 12:34 (7:34 am Eastern). No alert.
- Short overlaps are fine, the owner decided on 2027-01-02. The hourly timer that brings back a stopped clock sometimes starts a second one, three times on the first day: for 4, 9 and just under 30 minutes. Each time the older one ended by itself.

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
