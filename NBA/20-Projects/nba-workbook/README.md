# NBA workbook

Builds [`NBA-Analysis-1.007.01.xlsx`](../../30-Deliverables/NBA-Analysis-1.007.01.xlsx). The workbook ships without data. **Data > Refresh All** loads the published files.

To use the workbook, see its Start sheet or [the project page](../../README.md#the-workbook).

## How it works

| File | Holds |
|---|---|
| `src/nbaworkbook/queries.py` | One Power Query per published file (`TeamGames` adds who won, the order of the games, and what the pace and the ratings need from the opponent's row), and two that read the files of single games: `GameLog` for one season, `PlayerGames` for the players of today over several seasons. `Scoring` reads the scoring file. The queries also calculate the points for "My own points", and the efficiency. `PlayerHistory` keeps only what Matchup Props needs: it turns shots, free throws, fouls and double-doubles into the totals for `FPTS`, `EFF` and `TS%`, and leaves those columns out. Every column gets its type by name. |
| `src/nbaworkbook/sheets/` | The sheets: one module each for Start, Player, Matchup, Matchup Props, Milestones, Tonight, Tonight Milestones, Props, Trends, Fantasy (with its sheet of calculations) and Draft (the same), `draft_views.py` for the other four Draft sheets, `dictionary.py` for the Dictionary, `data.py` for the data sheets, `lists.py` for the hidden Lists sheet with helper cells, `stats.py` for the statistics each sheet shows, `names.py` to find the player a typed name means, and `style.py` for the colors and shared helpers |
| `src/nbaworkbook/package.py` | Adds the queries to the file, in the form Excel writes them |

**To add a sheet:**

1. Write a module in `sheets/` with a function `write(page)` and a `SHEET = Sheet(name, about, write, values, columns)`. `page` has the helpers: `title` (with `through=True` it says up to which day the data goes, as on every analysis sheet), `heading`, `write`, `pick` for a yellow cell, `mark` and `rule` for conditional formats.
2. Put its helper cells and lists in `values` and `columns`. The Lists sheet writes them, and each `Value` gets a name that formulas can use.
3. For yellow cells that take the name of a player, add `typed=(Typed(...),)` to the `Sheet`. See **Names of players** below.
4. Add it to `SHEETS` in `sheets/__init__.py`. The Start sheet then lists it with its `about` text.
5. Explain its short names and marks in `dictionary.py`.
6. Test it in a file of its own. The settings to test with are in `tests/cases.py`.

A name must not equal the name of a table, or Excel rejects the file. A test checks that.

**Names of players.** A pasted name may carry accents, characters nobody sees, or a team and a position behind it. `names.py` finds the player for all sheets in the same way.

- First a plain formula looks for the text itself, so a name picked from the list needs nothing else.
- For every other text it compares a key: small letters, no accents, dots or hidden characters. The Lists sheet makes the key of every name in the data and of every cell to type a name in.
- The longest name that stands in the text as whole words counts. A text with the names of two players gives nobody, and the sheet says so.
- When the cell holds more than the name, the sheet shows the name it understood.
- The formulas have names (`NameKey`, `NearestName`, `PlaceOfName`) and work only in array formulas. Written out in each cell, they would make the file much larger. An error in one of them counts as "no name".

**Moving names.** Excel turns a reference into `#REF!` when somebody drags a name onto that cell, or cuts and pastes it there. So on Fantasy and Draft no formula names a yellow cell for a name directly: it takes the cell out of a wider range. Excel changes such a range only when the moved cells cover one of its sides completely.

- Fantasy: the block "as typed" on the hidden sheet FantasyCalc reads all yellow cells. Every other formula, the queries and the list at "After dropping" use that block. An empty yellow cell is an empty text there, not a blank: `COUNTIF` finds that text in a list with unused cells.
- `broken_by` in `tests/links.py` applies Excel's rules to every reference in the file, and the tests of both sheets use it.

**Fantasy scoring.** The Fantasy sheet offers the published sets and **My own points** in the yellow cell above the points you type there. Start shows the choice, with a link to it.

- The queries read the typed points at every Refresh All and multiply them with the statistics. The result is the column `fp_My own points_pg` (`fp_My own points` for single games, `now_fp_My own points` and so on for the totals in `PlayerHistory`), which every sheet finds like a published one.
- The Fantasy sheet uses typed points at once, the other sheets after Refresh All. Until then, Start, Player and Fantasy say so: they compare the yellow cells with the table `Scoring`, which holds the points of the last refresh.
- `EFF` is the efficiency: PTS + REB + AST + STL + BLK, minus missed field goals, missed free throws and turnovers.

**Milestones.** `PlayerGames` holds the games of a player together, the newest first. So the sheet looks up each player once and counts in a few hundred rows instead of 100,000. When somebody sorts that table, the sheet shows no numbers and says how to undo it: Data > Clear on `PlayerGames`, then Refresh All, because Excel keeps a sort at a refresh.

**Tonight Milestones.** The list comes from `sheets/tonight.py` and the rules of the steps from `sheets/milestones.py`, so a change there reaches both sheets. Lists walks through `PlayerGames` once, from player to player, and only when the data changes: a click in a yellow cell counts in the games of the shown players alone.

**Draft.** A pick comes every few seconds, so a typed name must show its effect at once.

- The hidden sheet DraftCalc keeps apart what depends on the data, on the ranking and on the names. The ranked players stand there once, best first. A typed name only changes who is gone, and the lists count on from there.
- A short name ("Jokic", "J Brown", "Giannis") is looked up in a small list of name parts, only for these yellow cells. If it fits several players, it means the one of them who is among the 200 best by the expected points, otherwise the cell turns red.
- The four other Draft sheets read named ranges of DraftCalc, and nothing refers to them, so each can be deleted.
- A conditional format or a dropdown must not hold `):` or `:INDEX(`: Excel may repair the file and drop the rule. `test_package.py` refuses it.

**Shares and ratings.** A percentage, a rate, the pace or a rating of several games is never the average of their values: the parts are added up first, then divided. `TEAM_GAMES` in `sheets/trends.py` lists the parts for teams. A game without statistics counts as won or lost, but not in an average.

**Rules**

- Formulas find columns by their header, so a new or renamed scoring set needs no new workbook. A renamed column in a published file does, which is why [`TABLES.md`](../../00-Governance/TABLES.md) forbids it.
- The committed workbook must equal a fresh build, and a test checks that. After a change to the code, or to the names of the scoring sets, build it again as a new version.
- Formulas and queries use only what Excel 2019 knows. Dates such as "Fri, Dec 25" need an Excel with English date codes.
- Every column of the data sheets, and every short name and mark on the analysis sheets, needs an entry in `dictionary.py`. A test names the ones that lack it.
- Sorting or filtering the data sheets changes nothing on the other sheets.
- Tab colors: navy for Start, blue for analysis, red for sheets that only inform.
- No meaning depends on color alone: arrows, words or ranks say the same.
- A column that is added to a published file later does no harm: this workbook leaves it as text.

## Build and test

From this folder:

```bash
python -m pip install -r requirements-dev.txt
```

Use exactly these versions. Another version of XlsxWriter writes a slightly different file, and the test of the delivered workbook fails.

```bash
PYTHONPATH=src python -m nbaworkbook
```

```bash
(cd tests/m && npm ci --ignore-scripts) && python -m pytest
```

The tests need Node.js and LibreOffice. GitHub runs them on every pull request that changes this folder.

| Test | Shows that |
|---|---|
| `test_queries.py` | The queries return every row of the published files, and a game log that follows the rules. It uses a small stand-in for the Power Query engine, which knows only what Excel 2019 knows. With ESPN's points typed as your own, every row gives the published fantasy points. The totals in `PlayerHistory` equal the sums of the single games. |
| `test_player.py`, `test_matchup.py`, `test_trends.py` | Every number and every mark on these sheets equals a separate calculation, with six different settings, also after the data sheets were sorted in another way. Trends has 19 more, for its filters and the single games of players and teams. The single games of teams add up to every season in `team_seasons.csv`. LibreOffice stands in for Excel. |
| `test_meetings.py` | The past meetings on Matchup, for ten pairs of teams and tables, and the data status on Start, for 13 situations of the schedule |
| `test_dictionary.py` | The Dictionary explains every column of every data sheet and every short name and mark on the analysis sheets, and names the right sheets |
| `test_names.py` | Every name of the data is found with hidden characters and accents in it, and with a team, a position or a mark around it. Names that hold each other are told apart. Each sheet shows the same for a pasted name as for the plain one. |
| `test_props.py` | The same for Props, with lists of real players: a full one, one with opponents of your own, one without a coming game, one full of mistakes, and an empty one |
| `test_matchup_props.py` | The same for Matchup Props, with eleven games and settings: also teams with nobody at a position, more than 40 players, a player who changed teams, and yellow cells full of mistakes |
| `test_tonight.py` | The same for Tonight, in both layouts, with 33 days, filters and data sheets: also a day with 15 games, one game, teams without a player, neutral sites, your own points, a player who changed teams, days gone by, no games at all, and yellow cells that are empty or full of mistakes. The same numbers as on Props, Matchup Props and Matchup |
| `test_milestones.py`, `test_tonight_milestones.py` | The same for the steps of these two sheets, with every mark and message, also when somebody sorted `PlayerGames` or it is empty. The left part of Tonight Milestones equals Tonight |
| `test_excel_columns.py` | No function gets a whole column where Excel would calculate one row only. LibreOffice hides that mistake |
| `test_fantasy.py` | Every lineup, drop and suggestion equals the separate calculation in `league.py`, for 24 teams: no players, 16 players, only centers, own points, unknown names, days outside the season, and random teams. The yellow cells of older versions can be pasted in, and a moved cell breaks no formula. |
| `test_draft.py`, `test_draft_views.py` | The same for the five Draft sheets, with invented drafts: short, unclear, unknown and repeated names, every ranking, October before the first game, wrong yellow cells, and sheets deleted |
| `test_workbook.py` | The tab colors, the texts before the first refresh, room for every value on the data sheets, and marks there that follow filters and sorting |
| `test_package.py` | The file is complete, and holds no data and no personal details |

**No test uses Excel itself.** A new version counts as released only after Refresh All has worked in desktop Excel.

## New version

1. Change `VERSION` in `src/nbaworkbook/__init__.py`. The rules are in [`AGENTS.md`](../../AGENTS.md#versions).
2. Move the old workbook from `30-Deliverables` to `05-Archived`, then build and test.
3. Change the file name in the links in this file and in the [project page](../../README.md).
4. Test it in Excel.
