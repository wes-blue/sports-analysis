# Pros and cons: proposal A against proposal B

**Verdict: B's frame (paired columns, tab links, status bar), A's answers and A's order of sections.** Judged from the pictures and source files, not in Excel or on a phone.

## Per tab

| Tab | A: pros / cons | B: pros / cons | Pick |
|---|---|---|---|
| `Home` | + Records and points beside each game. − The help with Protected View is below the first screen | + Everything on one screen; explains the signs; Enable Editing first. − The game list is on the right, off a phone's screen | **B**, plus A's records in the game list |
| `Matchup` | + Bold answer first; this season and since 2017 visible together; list of meetings last. − About 114 rows; the two teams' numbers are 6 columns apart; ▲ also marks trivial leads (KC 120.9 v BUF 120.6) | + Teams side by side; ✓ needs a real gap; "This game" row on top. − The `Seasons` box hides this season v all time; the list of meetings is in the middle, so a list built for 22 meetings (SEA v SF) leaves up to 20 blank rows for HOU v PHI | **B's tables, A's short version and order** |
| `Player Props` | + Best answers ("Over in 10 of 14 games"); chart on the first screen; this season beside all seasons. − Three steps to a player; opponent's defense gets one line | + Two steps; defense also by this game's setting and last 5; lowest and highest; every game against the opponent. − Six boxes; chart far down and off to the right | **A's short version, chart and table; B's player box and defense block** |
| `Game Bets` | + "Do they win or lose by 8+?" tests this spread; last 10 games in one line each; own spread. − No game box: the user must go to `Matchup` | + Own game box; lines explained; average result v spread. − Two-line cells; two tables where A needs one | **B's box and paired columns; A's short version and last 10** |
| `Players` | + Full statistics, all-seasons row, short lists (37 names at most). − Playoffs in the season totals | + Two steps; rank by season; lighter. − Lists of up to 88 names; regular season only, while its other tabs include playoffs | **A**, plus B's rank column |
| `My Scoring` | + Every rule is drawn; overlapping rules left out; unused rules last. − Long; header repeated 11 times | + Jump links; examples; clear bar; warns on all tabs when a change is not applied. − Only 12 rules drawn | **B's layout, A's list of rules** |
| Messages | + Say which cell to fix, and mark it | + Always in one place; cover more cases | **B's place and list, A's red border** |

**What survives from 3.006.** A keeps everything, but does not say whether an own pairing can be at a neutral site. B drops that, and the view of latest and earlier seasons together. The combined design keeps both.

## Can it be built, and is it quick?

- **Sentences on `Matchup`:** easy with `TEXT()`. A's separate answer cell can be bold; part of B's sentence cannot.
- **Props with a typed line:** quick if a helper sheet first pulls the player's games (179 at most), then `COUNTIF`. The median needs an array formula or helper columns.
- **Records against the spread:** cheap. Power Query marks win, loss or push per team game (about 5,500 rows); only a typed spread or total is counted live.
- **Averages and ranks:** calculate in Power Query. B's `Seasons` box makes these tables four times as large.
- **▲, ✓ and `(few)` as conditional number formats:** test on a phone first. Fallback: a narrow column with the sign.
- **Screens:** both fit 1,300 pixels, B only just. B freezes about 140 of 600 pixels, too much on a phone.

One second is likely but untested.

## Recommended design

**Frame, all tabs.** Columns as in B: label in B, numbers in C to I, notes or a chart in K to N.
- Row 1: tab name and links. Row 2: dark bar with the pick, or what to do next. **Freeze only these two.**
- Rows 3 and 4: numbered yellow boxes. Row 5: jump links.
- Then `The short version` in A's form: question, **bold answer**, detail, games.
- Away team left, home team right. ✓ only from a gap of 1 real point or 5 fantasy points.
- One limit: **fewer than 5 games = `(few)`**, in words. `Last 3` rows need no mark; the name says it.
- `EASY` = rank 1 to 8, `HARD` = 25 to 32, always with the rank: `EASY (2nd most)`. B's bands call 20 of 32 teams easy or tough.

**`Home`.** B's page. Game list: when, game, records, favorite, total. For phones, put it under the links in B to I and move the signs to K to N.

**`Matchup`.** Boxes: game; away team; home team; `Where` (home team's stadium or neutral site).
1. Short version: A's seven lines. The "easiest spot" lines follow the `Show` box of section 2.
2. Real points, B's pairs (won-lost, scored, allowed). Rows: This game's setting, This season, Home, Away, Neutral, Last 5, Last 3, then Since 2017: All, Home, Away, Neutral, Before 2026.
3. Positions, B's table with `Show`.
4. Meetings: four average rows. 5. Best players.
6. Fantasy points: same rows as 2; offense scored, offense allowed, D/ST. 7. Season by season with chart and kickoff note.
8. Every meeting, last, space for 25.

**`Player Props`.** Boxes: team, `Player (POS)`, statistic, line, opponent. No seasons box.
1. A's five answers. 2. Chart of the last 10 games with the line, full width.
3. A's table, this season beside since 2017, with B's "This game" row on top.
4. B's defense block, in the chosen statistic only. The fantasy half can say the opposite: HOU is 10th for yards to WRs and 24th for fantasy points.
5. Last 20 games. 6. Every game against the opponent.

**`Game Bets`.** Boxes: game (starts at "Same game as on Matchup"), own spread, own total.
1. Lines in plain words. 2. A's five answers.
3. One table in pairs: covered, went over, average result v spread. Rows as in `Matchup`, plus favorite, underdog.
4. Last 10 games. 5. Meetings, last. No ✓ on this tab.

**`Players`.** A's boxes and tables, B's rank column. State "playoffs included" and rank by the same totals.

**`My Scoring`.** B's bar, steps, jump links and examples; A's full list; one frozen header instead of eleven.

## Risks, largest first

1. **Typed numbers outlive the pick.** A line of 99.5 stays when the player or statistic changes, and the tab then gives a confident wrong answer. A mentions this only for its spread, B not at all. Formulas cannot clear a cell. Repeat the number with the pick in the bar ("DeVonta Smith, receiving yards, **your line: 99.5**"), and warn when the line is above his highest or below his lowest game.
2. **The schedule file lacks a played game** (NE at KC, 2026 week 15), so records against the spread miss it. `Checks` must compare it with the team games.
3. **`Matchup` stays about 110 rows long.** The first screen must be enough by itself.

## Numbers checked

More than 60 values from both wireframes, recalculated with my own script: team averages, ranks, meetings, spread records, lines, props, player seasons. **No calculation is wrong**, but correct these:

- **B, rounding:** five cells round an exact half down, where Excel rounds up. PHI D/ST 2022: 126.2, should be 126.3. BUF D/ST 2024: 127.3 → 127.4. Jordan Akins: 3.6 → 3.7. `Game Bets`, PHI at home: result v spread −6.2 → −6.3, total points 40.2 → 40.3.
- **A, "Best player when they met: Dallas Goedert, 20.0"** contradicts its own section 4, which ranks by total points: Zach Ertz had 44.0 (one game), Goedert 40.0 (two). A hidden two-game minimum causes it. Say "of players with 2 or more meetings".
- **A, KC v BUF:** the short version says KC is 4th most to tight ends (season) and "see 2 below", where section 2 shows 5th (last 5 games). Both are right; together they look wrong.
- **A, proposal:** the most games for one player is 179, not 185.
