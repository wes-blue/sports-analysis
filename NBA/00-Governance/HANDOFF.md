# Handoff

Rewritten at the end of every session. One page at most.

**Updated:** 2026-12-25

## State

Stages 1 (foundation), 2 (data pipeline) and 3 (daily automation) are merged and running. The first run on `main` passed on 2026-12-25 and found nothing new. Stage 4 (the workbook) is built and in a draft pull request. **No one has opened the workbook in Excel yet.**

## Done in Stage 4

- `../30-Deliverables/NBA-Analysis-1.000.00.xlsx`: 15 queries, and the sheets Start, Player, Matchup and Trends. It ships without data.
- `../20-Projects/nba-workbook/`: the generator and its tests. Its README says how to build, test and make a new version.
- Checked without Excel: the queries return every published row; the game log's averages match all published season averages for 10 seasons; every number on the three sheets matches a separate calculation, also after the data sheets are sorted; the file follows the Excel file standard.
- Independently reviewed by someone who did not build it. No critical finding; the two major and six minor ones are fixed or documented.

## Next

Stage 5 in `PLAN.md`: 5A independent review (the workbook's is done; a last look at the whole remains), 5B merge, 5C the owner's Excel test, 5D watching the daily runs.

## Waiting on the owner

- Approve the start of Stage 5.
- Merge the Stage 4 pull request.
- Test the workbook in desktop Excel: open it, **Data > Refresh All**, and report the time and any message. It reads `main`, so this works before or after the merge.

## Still unproven

- The workbook in real Excel: opening without a repair message, the sign-in and privacy questions, and the time a refresh takes.
- A daily run that commits new data by itself. The first chance is 2026-12-26, about 9:17 am US Eastern.

## Good to know

- The source files of 2017-18 and 2018-19 write `--` for a missing plus-minus. The game log query treats it as blank.
- LibreOffice does not update chart titles that are linked to a cell, and draws a missing season as zero. Excel should do neither.
- If Excel refuses the anonymous sign-in to `raw.githubusercontent.com`, use full addresses in `Web.Contents` instead of `RelativePath`, as the NFL workbook does.
- Expect 25 to 40 MB of git growth per season from daily commits.

## Unfinished work

None. Branch `agents/great-gates-qp3936`.
