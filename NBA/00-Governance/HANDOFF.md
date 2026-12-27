# Handoff

Rewritten at the end of every session. One page at most.

**Updated:** 2026-12-27

## State

- The data pipeline runs daily on `main`, with 8 checks and a second calculation of every table.
- Workbook 1.001.00 passed the owner's Excel test on 2026-12-26: everything works, Refresh All takes under a minute. It is in `05-Archived` now.
- Workbook 1.002.00 adds the Matchup Props sheet (Stage 8). The other sheets are unchanged, as the owner asked. It has not been opened in Excel yet.

## Done in this session

- Stage 8A: `player_history.csv`, every current player's totals this season and over the past 3, 5 and 9, at home, away and against each team.
- Stage 8B: Matchup Props with three views. The owner chose from pictures: all three views, guards, forwards and centers as the source lists them, averages of the same position, and a cell for the past seasons.
- Two independent reviews of 8A and 8B. One recalculated the whole data file and about 72,000 cells of the sheet and found no wrong number in normal use. Both led to clearer headings, notes and messages.

## Next

1. The owner merges the pull request with workbook 1.002.00 and tests it once in Excel. The owner then says which views stay.
2. After the test: change the status line in `NBA/README.md`, and fix what the test shows as 1.002.01.
3. Watch the daily runs until seven in a row have succeeded (5D).
4. Stage 9, the Draft sheet, in September 2027.

## What only Excel can show

- The file opens without a repair message, and Refresh All still takes about a minute.
- Matchup Props: the bars of view 1 are level with the rows, and rows without a player have no bar. The links to the views in the title work.
- The NBA average on Matchup Props equals the one on Props.

## Still unproven

- A run started by the schedule that commits new data. The run after the merge on 2026-12-26 did, but the merge started it.

## Good to know

- On Matchup Props the team average holds everyone at the position, the NBA average only players with 20+ minutes. So the NBA average is usually higher. The notes on the sheet say so.
- The source has listed only guard, forward and center since 2024-25. Point guard, shooting guard and so on would be guesses.
- The pull request brings the first version of `player_history.csv` along, because the workbook's tests need it. The run after the merge replaces it.
- GitHub started the first scheduled run four and a half hours late.
- Player, Matchup Props, Props and Fantasy take a player's team from the roster file, not from the latest game.
- When the workbook refreshes, it leaves out upcoming games of earlier days.
- LibreOffice does not update chart titles that are linked to a cell, and draws a missing season as zero. Excel does neither.
- Expect about 40 to 80 MB of git growth per season from daily commits.

## Unfinished work

None besides the pull request.
