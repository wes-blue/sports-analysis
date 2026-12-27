# Adversarial review: the five tabs in NBA style (D-070)

2026-12-27, Q1 QA reviewer. The reviewer built none of it. Nothing was fixed. File: `NFL-Workbook-TEST5.xlsx`.

**Verdict: ready for the owner's Excel test. Make fixes 1 and 2 first: both are mostly notes.** Apart from three ranks (finding 4), every compared number is right. Nothing was found that should cause a repair message. Real Excel was not available.

## Findings

| # | Grade | Finding and evidence | Smallest fix |
|---|---|---|---|
| 1 | Medium, only from September to week 4 | **New and present tabs answer the same question with different seasons, and no new tab says so.** Until week 4 the present tabs use the season before, the new ones the running season. In week 2, NYG allows quarterbacks 21.9 (2nd most) on `Matchup` and 29.7 (rank 4) on `NBA Matchup`. "Is SF easy" is 5.8, 9th most, on `Player Props` and 3.5, rank 25, on `NBA Props`. Today they agree | One sentence in the notes of `NBA Matchup`, `NBA Props` and `NBA Player`: "This season only. Until week 4, Matchup and Player Props use the season before." |
| 2 | Medium | **`NBA Fantasy` recommends almost only defenses.** A D/ST scores about 200 points a game here. With no D/ST in the team, all 15 suggestions are D/STs ("NO D/ST adds 661.0 points"). With one, D/STs can still lead ("CAR D/ST adds 102.5"), although one D/ST game differs from its average by about 39 points. The sums are right, the advice is poor | At most 3 D/STs while `Position` is All; or a note beside the list: "Defenses score most here. Pick a position to see the others." |
| 3 | Medium | **"Cheapest to drop" can name a starter whose game is already played.** One week shown, today: "Ka'imi Fairbairn, costs nothing in 1 week", next to "Plays 1 of 1 game". The played game counts 0, and the row does not say why | Reason "Already played", and such players last in the list |
| 4 | Minor | Combined statistics add two averages that were rounded first, which splits equal values. 3 of 192 picks have a rank that is 1 off: Jordan Addison v PHI 2, right is 1; Gage Larvadain v BUF 10 (9); Julius Chestnut at LV 8 (7) | Round the sum to 3 digits before ranking |
| 5 | Minor | `NBA Props`: rows with a red message keep figures. "Not a statistic for a running back." shows Chances 22.8 and Games 7; "Type the number again." and "Same team as the player." show averages and ranks | Blank the figures when the row has an error message. Keep them for "Not played since ..." |
| 6 | Minor, unproven | `NBA Props` M6:M17: a D/ST with fantasy points at a neutral site shows `neutral 207.9`. That needs about 80 of the column's 82 pixels and may become `###` in Excel | Column M one character wider |
| 7 | Minor | `NBA Matchup` shows one number with opposite ranks and colors: GB passing yards allowed 208.1 is 5 (green) under Defense and 28 (red) under Quarterbacks | Say in the second heading "rank 1 = allows most" |
| 8 | Minor | `NBA Fantasy`: "8 below the average running back" means below the best 30, so it sounds worse than it is. Only the note below explains it | "below the usual starter" |
| 9 | Minor | `NBA Matchup`, HOU and PHI today: points cover 15 games, yards 14, because the statistics of the Thursday game are not out yet; not said. Before the first refresh its heading says "Regular season 0" | None needed |

## 1. Numbers

Own calculation in pandas from `NFL/04-data/workbook/`; no code shared with the builders. Boxes were changed in the file and recalculated in LibreOffice.

| Tab | Compared | Differences |
|---|---|---|
| `NBA Matchup` | 11,186 cells: 25 pairings today (ties, neutral sites), others in week 2 and in the playoffs | 0 |
| `NBA Props` | 192 picks, 1,850 cells: traded, retired, rookie, kicker, D/ST, same names, exact hits | 7, all finding 4 |
| `NBA Player` | 58 players, 5,404 cells: splits, short weeks, byes, last 20 games | 0 |
| `NBA Trends` | 890 cells: 25 random filter sets, 4 teams, both average lines, November | 0 |
| `NBA Fantasy` | 21 invented rosters, 938 cells: slots, points lost and added, top 15, net gain | 0 |

**Side by side with `Matchup`, `Player Props` and `Players`: 2,541 comparisons, 39 differences, all because of the season used.** 32 are in week 2 (finding 1). Seven are "Lately" on `Players` (this season only) against "Last 5" on `NBA Player`, which reaches into the season before and says so.

Odd entries on `NBA Fantasy` (typed twice, unknown, retired, no slots, week 19) are handled. A player who missed 3 or more games is flagged, but still counts as playing until marked `x`.

Not compared: "How often reached", most notes, and the plotted points of the charts.

## 2. States

Before the first refresh, before week 1, week 2, playoffs, and each of six tables empty: **no error on any screen**. The hidden chart data holds `#N/A` on purpose. If only `Upcoming` is empty, `NBA Fantasy` says that the season is over; the present tabs have the same weakness. A changed or wrong box on `My Scoring` gives the right message on all five tabs.

## 3. Excel

- **Compared with TEST4:** the 15 present sheets are identical, except the ten new link cells on `Home` (K8:M12).
- **Schema:** the checked new sheets, `Home`, the styles, workbook, charts and drawings are valid. Two large hidden sheets, `NBA Lists` and `NBA Fantasy calc`, and `NBA Trends calc` were only scanned.
- **Formulas:** longest 5,711 characters, deepest nesting 13. No array formula, no function that needs `_xlfn`, no name that looks like a cell address, no text over 255 characters. Lists, conditional formats, sheet order and local names are in order.
- **New compared with TEST3, so unproven in the owner's Excel:** scatter charts with a fixed layout, color scales, and protected tabs. Chart titles linked to cells were in TEST3 already. LibreOffice did not update the linked title; Excel should.
- **Pictures** of all five tabs: no cut-off text, no `###`, no basketball words.
- **Personal data:** none in the properties, texts or paths.

## 4. Recalculation (LibreOffice, same machine)

| | TEST3 | TEST5 |
|---|---|---|
| Full recalculation | 0.3 to 0.5 s | 2.7 to 3.6 s |
| One changed value in `PlayerGames` | 0.2 s | 1.0 s |
| A changed box on a new tab | | below 0.2 s; `NBA Matchup` 0.5 to 1.6 s |

A full recalculation takes **about 7 to 9 times as long**. The new sheets hold about 81,000 formulas; `NBA Lists` (35,103) and `NBA Fantasy calc` (27,338) hold most of them. `TODAY` is the only volatile function on the new sheets: three message cells. Excel was not timed.

## 5. For the owner's test

1. Open the file. Is there a repair message?
2. Click Data > Refresh All on `NBA Matchup`, which is protected, and note the time against TEST3.
3. On `NBA Trends` and `NBA Props`, change the player. Do the chart and its title follow?
4. On `NBA Fantasy`, type a real team. Are the drops and adds sensible?
