# Review of roadmap 3.006, Build B: the numbers and texts on `Compare`

Reviewer: Q1 QA Reviewer, independent of the builder. Date: 2026-12-22. The review looked at commit `34064a1`, the re-test at commit `d3a06ee`. The rulings between them are B22 to B34 in the [specification](../research/3.006-build-b-spec.md). This record covers one question: is every number and text on the sheet `Compare` right? The Excel package had its own review.

## Verdict

**Ready for the owner's test in desktop Excel.** Every number compared was right, in the review and in the re-test. No finding was Critical or Major. All ten Minor findings are fixed as ruled. The re-test found one new Minor point, which can be accepted.

## What was compared

The reviewer wrote a separate calculation from the specification and the labels on the sheet. It reads only the four published CSV files. The real sheet was filled with data, recalculated in LibreOffice 24.2 and compared cell by cell.

| Set | Workbooks | Cells | Wrong |
|---|---|---|---|
| Review: published data, 81 pairs | 136 | 85,640 | 0 |
| Review: 19 states of the data | 61 | 22,655 | 0 |
| Re-test: the same picks on published data | 136 | 85,912 | 0 |
| Re-test: 26 states of the data | 80 | 34,537 | 0 |
| Re-test: all 496 pairs of teams | 496 | 313,234 | 0 |
| Re-test: every season from 2017 to 2025 as the latest one, for each pair that met in its playoffs | 111 | 69,930 | 0 |

- 14 more workbooks with rare cases, and 5,200 changing texts, had no error either.
- No cell showed an error value, except the chart's helper cells, where `#N/A` is intended.
- For the last two sets, the tables of games and players were cut to the two teams, to save time.
- In the review, two expectations and the wording of the texts were settled only after seeing the sheet. For the re-test, the calculation was changed from the rulings alone, before the new code was read.
- The published tables agree with the scored player files: 65,232 values by position and 20,680 rows of top players, no difference.

Four rulings got a closer look in the re-test:

- **Block C with playoff games (B27).** In all 111 playoff workbooks, and in a made-up wild-card week, block C leaves the playoff games out and block A counts them. Without playoff games, both show the same average.
- **Round names (B30).** All 111 playoff games on file show the right round: 48 wild card, 36 divisional, 18 conference championship, 9 Super Bowl.
- **Tables not loaded (B23).** With one, two or all three points tables empty, the status line fits the case, no result shows, and the labels name no season.
- **A moved window (B28, B31).** With 2018 to 2027 the labels name 2027, and a pair without a meeting shows "No meetings on file (2018 to now)."

## Findings and their final state

All were graded Minor.

| # | Finding | Final state |
|---|---|---|
| 1 | The same average showed two values: 112.5 in block A, 112.6 in block C (KC v BUF) | Fixed (B27) |
| 2 | "This season" meant last season during the off-season | Fixed (B28) |
| 3 | Real points were not named as such on a sheet about fantasy points | Fixed (B29) |
| 4 | "Date and round" gave a week number instead of the playoff round | Fixed (B30) |
| 5 | "Have not met since 2017" could be read as "last met in 2017" | Fixed (B31) |
| 6 | Green D/ST cells can come from the 2025 kickoff rule, not from the better team | Fixed by a note (B32). The colours still compare the plain averages |
| 7 | No test checked the fixed texts | Fixed (B26) |
| 8 | No test had a shutout, exactly 3 meetings or exactly 24 meetings | Fixed (B26) |
| 9 | "Data through" describes only the table of games | Fixed by an instruction on `Start` (B24). The sheet does not detect tables of different age |
| 10 | The green rank was not explained | Fixed (B33) |
| 11 | New, caused by the fix of 1. If only `TeamGames` is refreshed, "Games played" and the position rows in block C stop a week earlier (13 games) than the Offense and D/ST rows (14 games) | Open. Acceptance suggested, because `Start` now says to refresh the four tables together |

## Faults put in on purpose

Faults were put into private copies to see whether the project's tests notice. The digest test reacts to any change of the file, so it does not count here.

- **Review:** 39 faults. 18 passed the tests of `Compare`: 16 in formulas and texts, and 2 in the values of the CSV files.
- **Re-test:** all 16 formula and text faults are now caught. So are nine new faults aimed at the fixes.
- **CSV values:** one of the two is now caught. The other, reversed ranks, is not, because the tests of `Compare` take the files as given. `nflpipe check` stops on both.

The project's own tests of the sheet, the tables and the workflows pass at `d3a06ee` on Python 3.13, with the LibreOffice test (470 passed). On Python 3.11 only the tests of the sheet and the tables were run, without LibreOffice (91 passed).

## Not verified

- **Desktop Excel.** Nothing was opened in it. Refreshing, recalculating, the drop-downs and the chart are part of the owner's test. The reviewer read the formulas against Excel's documented rules and found none that should give another value than in LibreOffice. That is a reading, not a test.
- **Colours.** The rules were read one by one and looked at on one pair, not calculated for every pair.
- **The sheet `Lists`.** It was checked for error values, and otherwise mainly through the results on `Compare`.
