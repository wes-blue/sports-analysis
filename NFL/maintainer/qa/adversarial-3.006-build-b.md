# Adversarial review of roadmap 3.006, Build B: the workbook file

Reviewer: Q1 QA Reviewer, independent of the builder, 2026-12-22. Question: what could make desktop Excel repair `NFL-Analysis-Refresh.xlsx`, drop a part of it, fail to refresh it, or break the sheet `Compare`?

Round 1 reviewed commit `34064a1`. Round 2 reviewed commit `d3a06ee`, after rulings B22 to B34; the results below are from round 2. The file has 49,220 bytes and a SHA-256 starting `de2c3184`. Desktop Excel was not available, so nothing here proves that Excel opens or refreshes the file.

## Verdict

**Ready for the owner's test in desktop Excel. Do not merge before that test has passed: the merge publishes the new file.**

No Critical or Major finding in either round. Six Minor: 3 fixed, 1 not taken by ruling, 2 open. Neither open finding is a defect in the file.

## Checks

| Check | Result |
|---|---|
| Open XML SDK 3.1.0 validator; ISO 29500 schemas | 0 errors; valid, apart from one message that version 1 also gets |
| Content types, relationships, ids, names, size limits | No violation |
| 855 formulas, six queries | All names, columns and functions known; no circular reference; within Excel's limits; all queries parse |
| Parts that must equal version 1, the file the owner tested | Equal |
| Changed labels, widths, block C, meetings list | Read in the code and on a LibreOffice print of one matchup; nothing is cut off |
| 37 states with tables missing or out of step, in LibreOffice | No error value, except the intended `#N/A` in the chart's helper cells |
| Tests | Workbook and tables: 92 passed. Workflows: 378 passed, in two parts |

## Findings, all Minor

| ID | Finding | Final state |
|---|---|---|
| F1 | The status line could advise against a refresh when a refresh was the cure | **Fixed** (B23) |
| F2 | Excel remembers connection answers, so the owner's test may not show the prompts a visitor gets | **Open, for the test steps:** first clear both addresses under Data > Get Data > Data Source Settings > Global permissions |
| F3 | `Start` promised two connection prompts; there may be more | **Fixed** (B24) |
| F4 | A column missing from a download breaks the formulas that name it, for good | **Not taken** (B25): it should fail loudly |
| F5 | Only the digest test noticed 20 of 30 deliberate faults, and it says no more than "content changed" | **Fixed** (B26) |
| F6 | Only the digest test notices three further faults, new in round 2 | **Open, optional** |

## Deliberate faults

Each fault was put into a scratch copy of the generator; the LibreOffice comparison was left out.

- **All 20 survivors of round 1 now fail a specific test** as well as the digest test.
- **Of seven new faults, four fail a specific test.** The other three are F6: a color with six digits instead of eight, a drawing object without a name, and a chart line width that is not a number. The validator reports all three. The file has none of them, so F6 matters only for later changes.
- **Possible fix for F6:** treat warnings as errors where the test opens the file with `openpyxl` (tried: it catches the last two), and check that every color has eight digits.

## What the merge does

The workflows were read and simulated locally. Nothing was run on GitHub.

- **Only comments and one line of release-note text changed** in each workflow. No step, condition or limit did. `REFRESH_MIN_BYTES` is still 5,000, and the new file passes it.
- **The first run after the merge replaces the public refresh workbook, even without new data.** The merge starts the weekly workflow. Even if the pipeline finds nothing new (SKIP), the run compares the key in the release notes, which ends with the tables version. That changes from 1 to 2, so all four files are rebuilt and swapped.
- **Simulated** with the real steps and file and stand-ins for GitHub, for both workflows, after SKIP and PUBLISH: the new file was served each time.
- **If that run ends as HOLD or ERROR,** the old workbook stays public beside guides that describe the new one, until a later run succeeds or someone starts the workflow with `workbook_only`.

## What only desktop Excel can settle, most important first

| # | Risk | What the person would see |
|---|---|---|
| 1 | Excel objects to a new part | On opening: "We found a problem with some content". Choose No and report the text |
| 2 | Excel does not match the prepared columns on the first refresh | `#REF!` on `Compare`, or a column such as `season2` in a table |
| 3 | Prompts repeat, or a cancelled one leaves tables empty | Several "Access Web content" windows, or a line on `Compare` that tables are not loaded |
| 4 | The list of games does not follow the refreshed table | The first yellow box offers nothing, or one blank line |
| 5 | A download fails | An error window that names the query; the table keeps its old rows |
| 6 | The chart treats missing seasons differently | Lines that fall to zero, or an empty chart |

Harmless: Excel asks to save changes on closing, and the chart is empty before the first refresh.
