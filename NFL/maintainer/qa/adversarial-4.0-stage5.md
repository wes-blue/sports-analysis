# Adversarial review: roadmap 4.0, stage 5 (the finished screens)

2026-12-26, Q1 QA reviewer. The reviewer built none of it. Nothing was fixed. File: `NFL-Workbook-STAGE5.xlsx`. A rebuild from today's source differs from it only in the text part `sharedStrings.xml`.

**Verdict: ready for the owner's Excel test, yes, after the small fixes 1 and 2.** All numbers on the screens that were compared are right, apart from finding 1. Nothing was found that should cause a repair message. Real Excel was not available.

## Findings

| # | Grade | Finding and evidence | Smallest fix |
|---|---|---|---|
| 1 | Major | **`Player Props` names the wrong place when an opponent is chosen in box 5 that is not the next one.** `p_ven` asks only whether a coming game exists with his team at home, then says "at home". (a) Neutral sites are ignored. Before the season, DAL with BAL (week 3, neutral): "DAL v BAL at home, later this season". The same for WAS-IND, JAX-PHI and JAX-HOU. (b) If they meet twice and the first game is away, the second one is named. SEA with ARI (week 2 away, week 9 at home): "at home". Also KC-LV and BUF-NYJ. The row "This game", the question "like this game?" and the defense row "This game" then use the wrong group. With today's data (a) cannot happen: no neutral game is left in 2026 | Take the first coming game of the two teams from `Upcoming`, whichever way round, and read `neutral` and `home` from that row, as is done for the next opponent |
| 2 | Medium, from knowledge of Excel | **Whole numbers in "Game by game" will show a trailing point in Excel: "65.", "171."** The number format `#,##0.##` (46 cells, `Player Props` D44:D63 and D66:D91) always prints its decimal point in Excel. LibreOffice hides this: it shows "65" | Format `General` for `item_stat` |
| 3 | Medium, unproven | **All tabs for users are now protected, and their bars say "click Data > Refresh All".** The loaded tables stand on unprotected tabs, which is right. But no test has shown that Refresh All works while a protected tab is the active one. `My Scoring`, where the owner's refresh worked, is not protected, and no sheet of TEST5 is. Forum reports about protected sheets disagree; no Microsoft statement was found | None before the test. Make it a step: refresh once from `Home`. If it fails, the bars must say "go to My Scoring first" |
| 4 | Minor | **Before the first refresh, `Checks` H15 and H16 show `#REF!`** (LibreOffice). An empty table has one blank row, which counts as half a game without a score | `IFERROR(...,"")` around both |
| 5 | Minor | An empty or wrong `Show` box on `Matchup` (H29) gives "–" in the whole block, and the bar says nothing. The Delete key is enough to cause it | Say "Choose in the box Show" in the heading of the block |
| 6 | Minor | `*` or `?*` in a box counts as a choice: `*` as away team gives ARI, `*` as game gives the first game. The list refuses typing it; only a paste gets there. The bar names what was chosen | None needed |
| 7 | Minor | Three players with the same name, team and position: the second and the third are both "Name 2", and the third cannot be reached. No such case exists in the data; two such players work | Count the label without its number |

## 1. Numbers

Own calculation (`.work/review-s5/orc.py`) with exact fractions from the three data files, using `published_points`; no code shared with the oracle of the tests or with `one_tables.py`. The layout and the wording were taken from `one_screens.py`, so a wrong *definition* could only be found by reading. The yellow boxes were changed in the file and recalculated in LibreOffice.

- **Shipped file:** 26 pairings and coming games (`Matchup` and `Game Bets`), 30 players on `Player Props` and 35 on `Players`, and `Home`. **57,072 cells, 0 differences.**
- Chosen to hurt: SEA-SF (22 meetings), PHI-WAS (21), ties (NYG-WAS, BAL-PIT, GB-DAL, IND-HOU), neutral sites (KC-PHI, CIN-LA, JAX-PHI, CLE-MIN), traded players and kickers, four players with a single game, two people called Antonio Williams, Josh Johnson, Ryan Griffin or Chris Thompson, lines equal to results, 0 yards and -8 yards.
- "Never met" does not exist since 2017, so ATL-BUF was removed in a made-up file: correct.
- Compared: values and texts of the short versions, tables and lists. Not compared: charts, column headings, most notes and the look of `✓`, `(few)` and `EASY` (their rules were read and follow U2 to U4).

## 2. States, recalculated in LibreOffice

Files made from cut or changed data, compared in the same way (about 78,500 cells):

| State | Result |
|---|---|
| Week 2; before week 1; no coming games; playoffs after week 19; before the Super Bowl | 0 differences each |
| Games without spread, total, date, time, rest days or roof; spread 0; neutral; only one of the two scores | 0 differences |
| Two and three players with one name | Finding 7, otherwise right |
| Before the first refresh | The right message on every tab, no number and no error on a screen; finding 4 on `Checks` |
| One table empty, the others filled (six cases) | No error on a screen. The bars ask for a refresh, except when only `Upcoming` is empty: that looks like the off-season, and `Checks` says LOOK |
| `Upcoming` left over from an earlier refresh | The bar on `Home` says "Not all tables were refreshed", and `My Scoring` names `Upcoming` |

The random choices did not meet finding 1; it was found by reading and then shown in the "before week 1" file.

## 3. Wrong input

15 boxes with ten wrong values each, plus lines of 0, 5,000, 9,999 and 10⁹, `99.5` as text, a player left over after a new team, and the same team twice. **No error value on any screen, and no old number under a wrong choice.** The bar asks for the right box (exceptions: findings 5 and 6). A trailing space counts as wrong; capitals do not matter.

## 4. What Excel does differently

- **Package:** sheets, workbook, tables, charts and drawings pass the ISO 29500 schemas. The one message (`xml:space`) also occurs in TEST5, which opened well. (`PlayerGames` was too large for the time limit; stage 4 covered its form.) No overlapping merged cells, doubled priorities, broken links or names, or missing parts.
- **Limits:** longest formula 1,797 of 8,192 characters; nesting 12 of 64; no text piece over 255.
- **Functions:** all classic. The only newer one, `ISFORMULA`, has its `_xlfn.` prefix. No `AGGREGATE`, `INDIRECT` or `OFFSET`. No formula on the screens needs array entry, and none was found where Excel would add `@` and change a value. A lookup row of 0, which would return a whole column, is always caught first.
- **Charts** read fixed ranges on `Lists`, not names; two titles are linked to cells. All three pass the schema, and the setting that treats #N/A as empty stands in the right place.
- **Drop-downs** use names, two of them with `INDEX(...):INDEX(...)`; valid in Excel. All cells of the merged yellow boxes are unlocked.
- **To look at in Excel:** the conditional formats on `Matchup` use `INDEX(name,ROW())` within `AND`. This is expected to work, but TEST5 has nothing like it. If no `✓` appears on `Matchup`, this is the cause.

## 5. Recalculation while queries load

- `TODAY` is the only volatile function (20 cells). All 24,000 formulas take 0.4 s in LibreOffice, one choice 0.03 s, so six loads should cost seconds, not minutes. Excel was not measured.
- `PlayerGames` is read from top to bottom by a few single formulas only. The list of 2,700 players is a chain, each reading only his own block.
- Excel recalculates ranges of the form `INDEX(...):INDEX(...)` when it opens a file, so it will ask "Save changes?" on closing. The same already holds because of `fullCalcOnLoad`.

## For the owner's test

1. Does it open without a repair message? 2. Refresh All from `Home`, then once from `My Scoring`. 3. `Matchup`: are there green `✓` cells? 4. `Player Props`: is the statistic in "Game by game" shown without a trailing point? 5. Do all drop-down lists open, and do the three charts follow the choice?
