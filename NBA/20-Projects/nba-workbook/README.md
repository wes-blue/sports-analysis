# NBA workbook

Builds [`NBA-Analysis-1.000.00.xlsx`](../../30-Deliverables/NBA-Analysis-1.000.00.xlsx). The workbook ships without data. **Data > Refresh All** loads the published files.

To use the workbook, see its Start sheet or [the project page](../../README.md#the-workbook).

## How it works

| File | Holds |
|---|---|
| `src/nbaworkbook/queries.py` | One Power Query per published file. Every column gets its type by name. |
| `src/nbaworkbook/GameLog.m` | The query for one season of game-by-game statistics, straight from SportsDataverse |
| `src/nbaworkbook/sheets.py` | The Start, Player, Matchup and Trends sheets, and a hidden Lists sheet with helper cells |
| `src/nbaworkbook/package.py` | Adds the queries to the file, in the form Excel writes them |

- Formulas find columns by their header, so a new or renamed scoring set needs no new workbook. A renamed column in a published file does, which is why [`TABLES.md`](../../00-Governance/TABLES.md) forbids it.
- The committed workbook must equal a fresh build, and a test checks that. After a change to the code, or to the names of the scoring sets, build it again as a new version.
- Formulas and queries use only what Excel 2019 knows. Dates such as "Fri, Dec 25" need an Excel with English date codes.
- Sorting or filtering the data sheets changes nothing on the other sheets.
- `GameLog` follows the pipeline's rules for who played. If those change, change both.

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
| `test_queries.py` | The queries return every row of the published files, and a game log that follows the rules. It uses a small stand-in for the Power Query engine, which knows only what Excel 2019 knows. |
| `test_sheets.py` | Every number on the three sheets equals a separate calculation, also after the data sheets were sorted in another way. LibreOffice stands in for Excel. |
| `test_package.py` | The file is complete, and holds no data and no personal details |

**No test uses Excel itself.** A new version counts as released only after Refresh All has worked in desktop Excel.

## New version

1. Change `VERSION` in `src/nbaworkbook/__init__.py`. The rules are in [`AGENTS.md`](../../AGENTS.md#versions).
2. Move the old workbook from `30-Deliverables` to `05-Archived`, then build and test.
3. Change the file name in the links in this file and in the [project page](../../README.md).
4. Test it in Excel.
