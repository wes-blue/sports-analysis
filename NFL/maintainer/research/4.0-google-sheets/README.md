# Experiment: the workbook in Google Sheets

Asked by the owner on 2026-12-29: "test with the most tabs you believe you can do". Excel stays the main workbook.

- `NFL-Analysis-Google-Sheets-4.002.00.20261229.xlsx`: all tabs of `NFL-Analysis-4.002.00.20261229.xlsx`, to be uploaded to Google Drive and opened with Google Sheets.
- `Refresh-script.txt`: goes into Extensions > Apps Script. It takes the place of Power Query.

Both are made by `python -m nflpipe.google_sheet <workbook.xlsx> --out <folder>`; what is changed, and why, stands at the top of `nflpipe/google_sheet.py`.

## Checked

- The script against `one_tables.py` in Node.js: the same six tables, with the league rules and with changed rules (`tests/test_google_sheet.py`).
- Every cell of the converted file against the original in LibreOffice, with two sets of choices and with 300 empty rows inside each table: only the texts about refreshing differ.

## Not checked: only Google Sheets can show it

The import itself, the time of a recalculation and of a refresh, links inside the workbook, charts, drop-down lists, highlights that use `INDIRECT`. Google Sheets does not draw borders in highlights, so the safer step also has a light violet fill.

## First try by the owner (2026-12-30)

The file opened and the script started. A second click on Refresh data replaced the progress message and nothing brought it back. The script now shows the running step again on a second click, has NFL > Show progress, and goes on with the tables that are left when Google stopped it. Only `Refresh-script.txt` changed; the workbook stays the one handed over. Tested with a stand-in for Google Sheets, not in Google Sheets.

Asked by the owner the same day: progress inside the longest step. Each table is now written in blocks of 5,000 rows; the message counts the rows written, and a stopped refresh goes on inside a table.

## Speed (2026-12-31)

In Google Sheets, 30,000 of 70,978 rows were written in one run of 6 minutes. The owner agreed to write only changed rows, but one new week changes 68,798 of the rows, because the table is sorted by player and new games shift the rest. Instead, rows now go to a hidden sheet that no formula reads (`Sheet loading`, removed at the end) and are copied to the table in one go. That the recalculation of the tabs was the slow part is a guess until the owner has tried it. A refresh that needs more than one run goes on by itself, and a daily refresh can be switched on in the menu.

## Following GitHub (2026-12-31)

The owner wants no old data between refreshes. The daily refresh is replaced by a look at `about.csv` every 15 minutes; the tables are loaded only when it changed. Limit: the test files are read from the work branch, which gets new data only when `main` is merged into it. It follows the pipeline without help only once `04-data/workbook/` is published on `main`.

Later the same day the owner rejected reading from the work branch: "that is not sustainable". The script now reads the season files that `main` publishes and the public nflverse schedule, and does the steps of `workbook_data.py` itself; it checks the newest files against `manifest.csv`, because GitHub can hand out an old copy for some minutes. Nothing changes on `main`, and `04-data/workbook/` is not needed. The tables are identical to those made from `04-data/workbook/` (test in `tests/test_google_sheet.py`). The Excel test workbook still reads from the work branch.
