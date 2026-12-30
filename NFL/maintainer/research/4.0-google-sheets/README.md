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
