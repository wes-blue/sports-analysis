# NBA workbook

Builds [`NBA-Analysis-1.003.00.xlsx`](../../30-Deliverables/NBA-Analysis-1.003.00.xlsx). The workbook ships without data. **Data > Refresh All** loads the published files.

To use the workbook, see its Start sheet or [the project page](../../README.md#the-workbook).

## How it works

| File | Holds |
|---|---|
| `src/nbaworkbook/queries.py` | One Power Query per published file (`TeamGames` adds who won and the order of the games), and two that read the files of single games: `GameLog` for one season, `PlayerGames` for the players of today over several seasons. `Scoring` reads the scoring file. The queries also calculate the points for "My own points", and the efficiency. Every column gets its type by name. |
| `src/nbaworkbook/sheets/` | The sheets: one module each for Start, Player, Matchup, Matchup Props, Props, Trends and Fantasy (with its sheet of calculations), `dictionary.py` for the Dictionary, `data.py` for the data sheets, `lists.py` for the hidden Lists sheet with helper cells, `stats.py` for the statistics each sheet shows, and `style.py` for the colors and shared helpers |
| `src/nbaworkbook/package.py` | Adds the queries to the file, in the form Excel writes them |

**To add a sheet:**

1. Write a module in `sheets/` with a function `write(page)` and a `SHEET = Sheet(name, about, write, values, columns)`. `page` has the helpers: `title`, `heading`, `write`, `pick` for a yellow cell, `mark` and `rule` for conditional formats.
2. Put its helper cells and lists in `values` and `columns`. The Lists sheet writes them, and each `Value` gets a name that formulas can use.
3. Add it to `SHEETS` in `sheets/__init__.py`. The Start sheet then lists it with its `about` text.
4. Test it in a file of its own. The settings to test with are in `tests/cases.py`.

A name must not equal the name of a table, or Excel rejects the file. A test checks that.

**Fantasy scoring.** The Start sheet offers the published sets and **My own points**, typed on the Fantasy sheet.

- The queries read the typed points at every Refresh All and multiply them with the statistics. The result is the column `fp_My own points_pg` (`fp_My own points` for single games), which every sheet finds like a published one.
- The Fantasy sheet uses typed points at once, the other sheets after Refresh All. Until then, Start, Player and Fantasy say so: they compare the yellow cells with the table `Scoring`, which holds the points of the last refresh.
- `EFF` is the efficiency: PTS + REB + AST + STL + BLK, minus missed field goals, missed free throws and turnovers.

**Rules**

- Formulas find columns by their header, so a new or renamed scoring set needs no new workbook. A renamed column in a published file does, which is why [`TABLES.md`](../../00-Governance/TABLES.md) forbids it.
- The committed workbook must equal a fresh build, and a test checks that. After a change to the code, or to the names of the scoring sets, build it again as a new version.
- Formulas and queries use only what Excel 2019 knows. Dates such as "Fri, Dec 25" need an Excel with English date codes.
- Every column of the data sheets needs an entry in `dictionary.py`. A test names the ones that lack it.
- Sorting or filtering the data sheets changes nothing on the other sheets.
- Tab colors: navy for Start, blue for analysis, red for sheets that only inform.
- No meaning depends on color alone: arrows, words or ranks say the same.
- A column that is added to a published file later does no harm: this workbook leaves it as text.

## Build and test

From this folder:

```bash
python -m pip install -r requirements-dev.txt
```

```bash
PYTHONPATH=src python -m nbaworkbook
```

```bash
(cd tests/m && npm ci --ignore-scripts) && python -m pytest
```

The tests need Node.js and LibreOffice. GitHub runs them on every pull request that changes this folder.

| Test | Shows that |
|---|---|
| `test_queries.py` | The queries return every row of the published files, and a game log that follows the rules. It uses a small stand-in for the Power Query engine, which knows only what Excel 2019 knows. With ESPN's points typed as your own, every row gives the published fantasy points. |
| `test_player.py`, `test_matchup.py`, `test_trends.py` | Every number and every mark on these sheets equals a separate calculation, with six different settings, also after the data sheets were sorted in another way. Trends has ten more, for its filters. LibreOffice stands in for Excel. |
| `test_meetings.py` | The past meetings on Matchup, for ten pairs of teams and tables, and the data status on Start, for 13 situations of the schedule |
| `test_dictionary.py` | The Dictionary explains every column of every data sheet, and names the right sheets |
| `test_props.py` | The same for Props, with lists of real players: a full one, one with opponents of your own, one without a coming game, one full of mistakes, and an empty one |
| `test_matchup_props.py` | The same for Matchup Props, with nine games and settings: also teams with nobody at a position, more than 40 players, a player who changed teams, and yellow cells full of mistakes |
| `test_excel_columns.py` | No function gets a whole column where Excel would calculate one row only. LibreOffice hides that mistake |
| `test_fantasy.py` | Every lineup, drop and suggestion equals the separate calculation in `league.py`, for 24 teams: no players, 16 players, only centers, own points, unknown names, days outside the season, and random teams |
| `test_workbook.py` | The tab colors, the texts before the first refresh, room for every value on the data sheets, and marks there that follow filters and sorting |
| `test_package.py` | The file is complete, and holds no data and no personal details |

**No test uses Excel itself.** A new version counts as released only after Refresh All has worked in desktop Excel.

## New version

1. Change `VERSION` in `src/nbaworkbook/__init__.py`. The rules are in [`AGENTS.md`](../../AGENTS.md#versions).
2. Move the old workbook from `30-Deliverables` to `05-Archived`, then build and test.
3. Change the file name in the links in this file and in the [project page](../../README.md).
4. Test it in Excel.
