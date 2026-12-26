# Handoff

Rewritten at the end of every session. One page at most.

**Updated:** 2026-12-26

## State

- The data pipeline runs daily on `main`. Since 2026-12-26 it also publishes single games, the whole schedule and one row per fantasy player (7A).
- Workbook 1.001.00 holds Stages 6 and 7. Two independent reviews are done and their findings are fixed. It has not been opened in Excel yet.
- Workbook 1.000.00, which passed the owner's Excel test, is in `05-Archived`. Its queries still work.

## Done in this session

- Stage 5: compared 10 seasons with Basketball-Reference and corrected 16 game appearances and 4 dates. `TABLES.md` sections 1 and 4 say what still differs.
- Stage 6: blue bands, tab colors, a Matchup that shows who has the edge, and more criteria on Trends.
- Stage 7: the new data files, the Props and Fantasy sheets, and single games with filters on Trends.

## Next

1. The owner merges the pull request with workbook 1.001.00 and tests it once in Excel.
2. After the test: change the status line in `NBA/README.md`, and fix what the test shows as 1.001.01.
3. Watch the daily runs until seven in a row have succeeded (5D).
4. Stage 8, the Draft sheet, in September 2027.

## What only Excel can show

- The file opens without a repair message, and Refresh All finishes. Target: under a minute. If it is too slow, load 3 seasons of single games instead of 5 on the Start sheet.
- Props: the rank of the opponent equals the one on the Player sheet.
- Fantasy: no `#VALUE!`, and no delay after changing a yellow cell. It calculates again on every edit because a blank first day means today.
- Trends: the seasons stand evenly spaced, and a missing season is a gap.

## Still unproven

- A run started by the schedule that commits new data. The run after the merge on 2026-12-26 did, but the merge started it.

## Good to know

- GitHub started the first scheduled run four and a half hours late.
- Player, Props and Fantasy take a player's team from the roster file, not from the latest game.
- When the workbook refreshes, it leaves out upcoming games of earlier days.
- LibreOffice does not update chart titles that are linked to a cell, and draws a missing season as zero. Excel does neither.
- Expect about 40 to 80 MB of git growth per season from daily commits.

## Unfinished work

None besides the pull request.
