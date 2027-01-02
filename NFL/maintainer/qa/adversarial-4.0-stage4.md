# Adversarial review: roadmap 4.0, stage 4 (`NFL-Workbook-TEST1.xlsx`)

2026-12-25, Q1 QA reviewer. The reviewer built none of it. Nothing was fixed.

**Verdict: ready for the owner's Excel test: yes.** The numbers are right, and nothing was found that would cause a repair message. Findings 1 to 3 let the workbook say "fine" when it is not, so they must be fixed before the release. Real Excel was not available; what only the owner's test can show is listed at the end.

## Findings

| # | Grade | Finding and evidence | Smallest fix |
|---|---|---|---|
| 1 | Major | **Two different rule sets can give the same `rules_id`; the bar then says "up to date" when the change is not applied.** Example from the league rules: passing touchdown 4 → 5, interception thrown -2 → -3, receiving touchdown 6 → 5.5, receiving first down 1 → 1.5. Recalculated in LibreOffice: four rules "changed", `rules_id` still 3089291480000, state 4, bar "Your own rules are in use, and all tabs are up to date". Among 23 common rules, 72 such changes of four rules exist with steps of 0.5, 1 or 2, and one of three rules (+3, -2, +1). | A second check number per rule from an unrelated, irregular list; the tables carry both sums and `Rules_Applied` compares both |
| 2 | Major | **`Checks` does not notice a table left over from an earlier refresh.** All 32 `TeamGames` rows of 2026 week 15 were removed, as if only that query had failed: every check on `TeamGames` still said OK, including "Teams with a game this season" (32). By reading, the same holds for `PlayerSeasons`, `DefenseRanks` and `Upcoming`: only `PlayerGames` is compared with `About` | One row: `ROWS(TeamGames[season])/2+COUNT(Upcoming[season])` = `About[schedule_rows]` (today 2719 + 47 = 2766). For the other two tables, load `built_utc` or the latest week and compare it with `About` |
| 3 | Major | **A game can vanish without a word.** NE at KC, 2026-12-21, without a score and without one team's statistics: the M text puts it in neither `TeamGames` nor `Upcoming`, and no check counts it. D2 says that such a game is named | The same new row as in finding 2 finds it (2765 against 2766) |
| 4 | Medium, unproven | **The shared address `.../04-data/workbook/` itself answers 404.** The speed test used the full address of a file, so this is new. If Excel tests the bare address when the owner clicks Connect, the first refresh stops there. | No change needed for the test: tell the owner that, if Connect is refused, they should choose `https://raw.githubusercontent.com/` in the list of that dialog. If it happens, use the host as `Base` and move the folder into `RelativePath` |
| 5 | Medium | **`My Scoring` is unprotected.** A paste that starts in "My rule" and is wider than one column overwrites the league numbers, the formulas and the hidden columns. A deleted row removes the rule from the formula and from the query alike, so the bar stays "up to date". "League rules always brings back the start" is then untrue. With the league rules, the check against the published points finds it after a refresh; with own rules, nothing does | Protect this sheet without a password; unlock `B4` and the yellow cells. See section 4 |
| 6 | Minor | `Games_Raw` promises that an empty cell stops the refresh, but an empty **text** cell is `""`, not null, and passes | Replace `""` by null in the text columns, as `Schedule_Raw` does |
| 7 | Minor | Excel compares the yellow box without regard to capitals, M does not: a pasted "my own rules" looks right in the bar and stops the refresh (with a clear message). | `EXACT` in the formula for the box |
| 8 | Minor | "Latest game" asks for less than 10 days, but two weeks lie between the conference finals and the Super Bowl | 15 days, or name January in the text |

## 1. Numbers

Own calculation with exact fractions from the three data files; no code shared with `one_tables.py`.

- **Stored values, league rules:** all rows and columns of all six tables, 0 differences: `PlayerGames` 70,558 rows, `PlayerSeasons` 6,805, `TeamGames` 5,438, `DefenseRanks` 2,560, `Upcoming` 47, `About` 1; 3,022,469 cells. Points against `published_points`: 0 of 70,558 differ. The 91 rules on the tab equal `02-config/` (67 per unit, 24 steps).
- **Eight changed cases:** half PPR with 6-point passing touchdowns; values that end on a half cent; every step changed; points and yards allowed per unit; all rules random; only -100, 100, 0 and 0.000001; all 0; league rules chosen while every own number is 7. The M text taken from the workbook was run with the **builder's** interpreter (`.work/pq1/mrun.js`) and compared with the reviewer's numbers: all six tables, all rows, 0 differences in each case.

## 2. The M code, by reading

- No blocking difference found: `List.Sum` skips nulls and gives null for an empty list, and both are handled; a null never meets a comparison without a guard; `Record.FieldValues` and `Table.ColumnNames` come from the same table; the local `Table.Group` runs on a buffered, sorted table; player, season and week are unique, so sort stability does not matter; conversions name `en-US`.
- Firewall: a query reads a source or uses other queries, never both.
- Open: half cents. `Number.Round` works on binary numbers, so an own rule such as 0.025 could differ from this review by 0.01. The league rules cannot show it.

## 3. The package

- All parts pass the schemas, apart from the known `xml:space` message. Column names agree in table, query table, metadata and stored header for all six tables. No merged cell lies in a table, and no text in a formula is longer than 83 characters.
- Against `NFL-SpeedTest.xlsx`: same permissions, versions, metadata of connection-only queries and query-table form. Intended differences: no background refresh, filled tables, defined names, a rules table without filter buttons, the shared address.
- "One after another, `About` first": the file asks for it (no `background` on the six loaded connections, `About` is connection 1 and also first in the alphabet). No Microsoft source for the order was found.
- The three files on the development branch answer 200 and are byte-identical to the local ones.

## 4. `My Scoring`

- Order of messages: as S4. By reading, empty, text, `TRUE`, error and out-of-range cells count as wrong in the sheet and in M. Changed and changed back gives the old `rules_id`, correctly without a refresh. With `League rules` chosen, a wrong own number is still reported, although the refresh works; this follows S4.
- **Would protection disturb a refresh?** Microsoft's statement concerns sheets into which a query **loads**; this one is only read. One user reports other protected sheets "with no issues". Not proven: whether Excel greys out Refresh All while a protected sheet is the active one, and step 3 sends the user to that button from this tab. Try it in the owner's test with a second copy.

## 5. `Checks` and 6. personal data

- Findings 2, 3 and 8. With own rules, the points check says OK without checking.
- Personal data: none in any part, including the embedded queries and the metadata. Only the public repository address with `wes-blue` occurs.

**Only the owner's Excel can show:** opening without repair; the Connect dialog; order and time of the refresh; the bar after a changed rule; Refresh All with a protected `My Scoring`.
