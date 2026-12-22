# Review of roadmap 3.006, Build A: the matchup tables

Reviewer: Q1 QA Reviewer (independent of the builders), five lenses: builder, run, docs, safety, consumer. Branch `agents/pensive-noether-dxfoz6`, compared with `origin/main`.

- **Code reviewed:** commit `2ce96d4` plus input-guard rule 5, which was still uncommitted when these lenses ran and was committed as `aa9926d`.
- **State after the fixes:** the final state, after round 1 (commit `dd24f8b`), the rulings R7 to R14 and round 2, as tested in [`retest-3.006-build-a.md`](retest-3.006-build-a.md), pass 3. The rulings are in section 0 of the [specification](../research/3.006-build-a-spec.md).
- **Companion report:** [`adversarial-3.006-build-a.md`](adversarial-3.006-build-a.md) covers the lenses checks, tests and replay, and the challenge of all 33 findings.
- Reviewers worked on private copies in git-ignored scratch folders. They changed no tracked file.

## Verdict

**Pass for these five lenses, and nothing here stands against the merge.** The verdict for Build A as a whole is in the re-test report: ready to merge. When this report was first written it was "not ready", because of one Major finding in the companion report (`checks/C1`, a blind spot in the advisory checks). That finding is now fixed.

- No Critical and no Major finding in these lenses. 17 Minor findings: builder 1, run 2, docs 5, safety 6, consumer 3.
- **No finding here is a wrong value in a published table.** The four tables equal two separate re-implementations byte for byte.
- The run behaves safely in every scenario tried, except for two abnormal inputs that could stop it through an advisory step (S1, S4). Both are fixed.
- The challenge refuted none of the 17. It confirmed 10 in full and 7 in part, and changed no grade.
- Final state: **16 fixed, 1 accepted** (S3, ruling R11). After round 1 it was 15 fixed and 2 accepted; S2 was then fixed by ruling R10.
- **These lenses missed one Major point.** The completeness critic found later that the visitor page did not say whose scoring `ESPN_League` is (critic/G1 in the re-test report). It is fixed.

## Findings

### Critical

None.

### Major

None.

### Minor

IDs are per lens, so `docs/C1` and `consumer/C1` are different findings. All 17 were graded Minor by the reviewer and are Minor after the challenge.

| ID | Finding | Challenge | Final state |
|---|---|---|---|
| builder/B1 | No test notices double rounding | Confirmed | Fixed |
| run/R1 | Undo procedure does not say that `pipeline_version` must change | Confirmed | Fixed |
| run/R2 | `stage_matchup` promises more containment than it has | Partly | Fixed (wording) |
| docs/C1 | FR-61 lists four input-guard rules; there are five | Confirmed | Fixed |
| docs/C2 | Contract says all checks are "not applicable" without the league; UP-KEY still runs | Confirmed | Fixed |
| docs/C3 | Contract is silent on kept tables after some setting changes | Partly | Fixed |
| docs/C4 | Two degenerate schedule cases are undefined in the contract | Partly | Fixed |
| docs/C5 | "512 or 544 in a full season" is wrong for 2022 | Confirmed | Fixed |
| safety/S1 | Very long ids in check texts can stop the run | Confirmed | Fixed, and documented (R12) |
| safety/S2 | Upstream text in the log can hold a `##[command]` | Partly | Fixed for the lines `run` prints with `say()` (R10); `resolve` is open as N4 |
| safety/S3 | `game_id` and `game_time` are published unvalidated | Partly | Accepted; the contract now warns readers (R11) |
| safety/S4 | A non-UTF-8 output can stop the run | Confirmed | Fixed |
| safety/S5 | Runbook commands fail as written | Confirmed | Fixed |
| safety/S6 | Two attribution sentences were not updated | Confirmed | Fixed |
| consumer/C1 | The note for Build B leaves out data states that break the preview sheet | Partly | Fixed |
| consumer/C2 | The Excel design still gives superseded names and limits | Confirmed | Fixed |
| consumer/C3 | Reader documents do not mention the address delay | Partly | Fixed |

#### Builder

**B1. No test fails when points are rounded before they are added or averaged.** File: `NFL/03-pipeline/tests/test_matchup.py`.
- Evidence: the rule is one rounding, from the unrounded total (specification 3.0, ruling R6(h)). The builder follows it. Three mutants of `matchup.py` that round twice left all 483 matchup tests green. The reviewer's fuzzer, which uses points with more decimals than the output, saw them in 118, 115 and 120 of 600 cases.
- Challenge: confirmed, with a smaller impact than stated. Published points are already rounded to `RoundDecimals`, so two of the three mutants cannot change output at any setting, and the third only at 3 or more decimals. A fourth mutant also survived. The example numbers first suggested would have missed one mutant. The fuzzer counts were not run again.
- After: **fixed**, test only. `test_values_are_rounded_once_from_their_unrounded_total` kills all four variants, and a fifth for the top-player average that the re-test added.

#### Run

**R1. The undo procedure does not say that `pipeline_version` must change.** File: `NFL/maintainer/research/3.006-build-a-spec.md`, section 12 item 8.
- Evidence: with the matchup files deleted, the old code in place and the version left at 1.3.0, the run ends `SKIP`, exit 3. The manifest keeps five deleted files, and `nflpipe check` fails G-INDEX. A deletion does not count as a change.
- Challenge: confirmed. A plain revert (1.2.1), a new number (1.3.1) and a run with `--force` all repair it. Only a hand-made undo that keeps the number is affected.
- After: **fixed**. The re-test replayed the undo three ways, and the text now says exactly what happens.

**R2. `stage_matchup` promises that no failure in it stops the main data.** File: `NFL/03-pipeline/nflpipe/run.py`.
- Evidence: `keep_matchup` runs inside the `except` handler, and the file writes run outside any `try`. When both `build_tables` and `keep_matchup` raise, the run ends with exit 1 and 0 files changed.
- Challenge: partly. The behaviour is what specification 5.3 asks for, and stopping there leaves the published data intact. Only the docstrings claimed too much. No realistic trigger was found except a file-system error.
- After: **fixed**. Both docstrings promise only what the code does; behaviour is unchanged.

#### Docs

**C1. FR-61 lists four input-guard rules; there are five.** File: `NFL/maintainer/plan/plan.json`.
- Evidence: rule 5 (no usable schedule row) is in the contract, the specification and the code, but not in the plan. The acceptance text asks for a limit test for each rule, and rule 5 has no limit.
- Challenge: confirmed. The tests for rule 5 exist and pass.
- After: **fixed**. `PLAN.md` equals a fresh rendering.

**C2. The contract says the checks report "not applicable" without `ESPN_League`, but UP-KEY still runs.** File: `NFL/CONTRACTS.md` 5.6.
- Evidence: `matchup_gates.py` exempts UP-KEY, and the specification says "all but UP-KEY". The reviewer read this and did not run it.
- Challenge: confirmed by running the existing tests for this case.
- After: **fixed**. The re-test ran it without the league: seven "not applicable", UP-KEY evaluated.

**C3. The contract does not say what happens to kept tables when `RoundDecimals` or the window changed, or when the league was switched off.** File: `NFL/CONTRACTS.md` 5.6.
- Evidence: with `RoundDecimals` 0 and a forced builder error after a good publish, `scored/` held whole numbers while `team_games.csv` kept its 2-decimal points.
- Challenge: partly. The behaviour is intended (specification 5.3). A reader could infer the first part; the omission of the league switch is real but small.
- After: **fixed**, both parts are now in the text.

**C4. Two degenerate schedule cases are not defined in the contract.** File: `NFL/CONTRACTS.md` 5.6.
- Evidence: (1) a game that lists the same team twice; (2) an anchor week without any valid date.
- Challenge: partly. Case 2 is confirmed. Case 1 behaves as reported but is hardly a defect: publishing such a game would break the table's key, and the full schedule has none.
- After: **fixed**, both cases are described. The re-test ran case 2 and read case 1.

**C5. "512 or 544 in a full season" is wrong for the completed 2022 season.** File: `NFL/CONTRACTS.md`, `team_season` column 3.
- Evidence: the `LEAGUE` rows give 512 for 2017-2020, 544 for 2021 and 2023-2025, and 542 for 2022.
- Challenge: confirmed, with the cause corrected: the cancelled game is missing from the schedule altogether; it is not a schedule row without statistics.
- After: **fixed** in the contract and the specification.

#### Safety

**S1. Check texts quote `game_id` at full length, so a damaged schedule can turn the run red from an advisory check.** File: `NFL/03-pipeline/nflpipe/matchup_gates.py`.
- Evidence: three open games with 400,000 extra characters in the id and an invalid date gave `field larger than field limit (1048576)`, exit 1, nothing published.
- Challenge: confirmed on Python 3.12. The `origin/main` code publishes the same input, so Build A added this failure. One oversized id is not enough, because the download step has the same limit.
- After: **fixed**. Each problem item is cut at 200 characters, and counts stay right. Re-test: exit 0, `PUBLISH`, a check file of 1.6 KB. Ruling R12 added the cut to specification 7.3 and `CONTRACTS.md` section 6. In pass 3 an id of 300,000 characters gave a check text of 470 characters.

**S2. Raw schedule text in the log line can trigger a GitHub runner command written as `##[command]`.** File: `NFL/03-pipeline/nflpipe/run.py`.
- Evidence: a crafted id puts `##[error]` into the UP-KEY log line. The runner matches that older form anywhere in a line. This was read in the runner's source and not tried on GitHub.
- Challenge: partly. The text reproduces and the source agrees. The consequence is small: the workflow writes the step's own outcome afterwards, so a false annotation or a failed step is possible, but a false `PUBLISH` is not expected. No rule of the specification is broken.
- After round 1: accepted, not changed.
- Final: **fixed by ruling R10** for every line that `run` prints with `say()`: `##[` is written as `## [`. The published texts keep their wording. In passes 2 and 3 a crafted schedule left no `##[` in the log of a full run, and mutants without the replacement are killed. The command `resolve` and the error lines of `run` do not use `say()`. That part is older than Build A and open as N4 in the re-test report, Minor.

**S3. `game_id` and `game_time` are published unvalidated, so formula text reaches `upcoming.csv`.** File: `NFL/03-pipeline/nflpipe/matchup.py`.
- Evidence: a crafted schedule published cells that start with `=`, and no check objected to them.
- Challenge: partly. This is the specified behaviour: the contract defines both columns as unchanged copies, and UP-KEY (f) requires that. Real data is clean: in 7,548 schedule rows every kickoff is `HH:MM` or blank, and every id holds only letters, digits and underscores. Player names had the same exposure before this build.
- After: **accepted**, no code change. By ruling R11, `CONTRACTS.md` 5.6 now says: "Text columns are copied from nflverse as they are. Treat them as text, not as formulas."

**S4. The print loop of the advisory step is outside its error guard, so a non-UTF-8 output stops the run.** File: `NFL/03-pipeline/nflpipe/run.py`.
- Evidence: with the output set to cp1252 and one id with a character outside it, the run ended in `UnicodeEncodeError` and published nothing. With UTF-8 it exits 0.
- Challenge: confirmed. The `origin/main` code publishes the same input. Scheduled runs are not expected to be affected; a local run with redirected output could be.
- After: **fixed**. `say()` escapes such characters. Re-test: exit 0, `PUBLISH`.

**S5. Runbook commands fail as written.** File: `NFL/maintainer/research/3.006-build-a-runbook.md`.
- Evidence: the set-up line `R=.` gives relative paths, and later steps change folder first: exit 127.
- Challenge: confirmed. It breaks (a), (d) and the snapshot refresh.
- After: **fixed**. The re-test ran the set-up lines from another folder of the repository, then the folder change: exit 0.

**S6. Two attribution sentences were not updated for the matchup tables.** Files: `NFL/04-data/README.md`, `DATA-LICENSE.md`.
- Evidence: the README did not name the matchup calculations as the repository's own. The licence file said only seasons in the window are kept, but `upcoming.csv` is built from the whole schedule.
- Challenge: confirmed. The first is an omission, the second had become inaccurate. The credit to nflverse and the statement of modification are present, so the licence terms are not at risk.
- After: **fixed**.

#### Consumer

**C1. The specification's note for Build B leaves out cases where the accepted preview formulas show an error or mislead.** File: `NFL/maintainer/research/3.006-build-a-spec.md`, section 13.
- Evidence, from the preview's own formulas in LibreOffice with altered data:
  - An unscored game that is the pair's only home meeting gives `#DIV/0!` in two cells.
  - An unscored meeting shows result 0 and margin 0, and the win-loss-tie line adds up to 6 of 7 meetings.
  - Points tables emptied at the source produce the advice to refresh, which cannot help.
  - After the first game of a new season, "This season" shows 0 games for most teams.
- Challenge: partly. All four reproduce. Overstated were two details: block C is not fully blank, because the league average still shows, and only two headings hold a fixed "2017". It is a gap in the handover note, not in Build A's code, tables or contract.
- After: **fixed**. Section 13 lists six data states, three of them as test cases. The re-test read this and did not run LibreOffice again.

**C2. The Excel design still gives Build B superseded names and limits.** File: `NFL/maintainer/research/3.006-matchup-excel-design-v2.md`.
- Evidence: the old table name `PlayerVsOpp`, a removed status column, old column counts, and 21 meeting rows where one pair has 22 meetings.
- Challenge: confirmed. The risk is small, because the specification and the plan's criteria already hold the new values.
- After: **fixed**. Both v2 design notes start with a "Superseded in part" note. The bodies are unchanged. The orchestrator accepted the notes, and specification 2.1 now lists the two files.

**C3. The documents readers use do not say that raw addresses can lag a publish by about 5 minutes.** File: `NFL/04-data/README.md`.
- Evidence: the raw host answers `cache-control: max-age=300`, and each file is cached on its own.
- Challenge: partly. The facts hold, but it belongs to the host, applied to every published file before this build, and is not a defect of Build A. The mix of old and new files was inferred from the header, not observed.
- After: **fixed**. The visitor page now names the delay.

## What was run, and the results

**Builder**
- An independent implementation of specification sections 3 and 4, compared with `build_tables` byte for byte or by exact error text, on 15,000 random worlds. 10,000 ran on Python 3.13 and 3.11, and 5,000 on 3.13 only. Every case also ran with shuffled inputs. Final result: 0 differences.
- **Caveat:** an early run did show differences. A player with a REG and a POST row in the same week and team, under two display names, is a tie the specification does not settle. The reviewer changed the reference to the builder's rule, so that one point is not independently confirmed. Such rows do not occur in reality.
- More than 30 hand-built corner cases; the baseline (185,379 player rows) and the published data (184,318 rows); 981 replayed schedule dates for `upcoming`: 0 differences.
- 25 scripted mutants: `tests/test_matchup.py` alone kills 22.

**Run** (offline, Python 3.12)

| Scenario | Exit and outcome |
|---|---|
| Merge run, 1.2.1 to 1.3.0 | 0 `PUBLISH`, 10 seasons rebuilt, 16 files changed and committed, all five new ones included |
| Nothing new; monthly run on the same data | 3 `SKIP`, 0 files |
| Tuesday with a new week | 0 `PUBLISH`, only 2026 rebuilt; tables identical to a full run |
| Only a kickoff time moved | 0 `PUBLISH`, 6 files, `upcoming.csv` the only matchup file |
| Builder raises (three kinds of error) | 0 `PUBLISH`, main data published, tables kept, eight `FAIL`; the same again is `SKIP`; the next good run recovers |
| `evaluate` raises; one check raises | 0 with eight `FAIL`; 0 with one `FAIL` and seven `PASS` |
| Scoring weight edited, then a builder failure | 0, points tables header-only; a second failure costs one extra publish (ruling R3); the third is `SKIP` |
| `ESPN_League` inactive | 0 `PUBLISH`, seven `WARN`; then `SKIP` |
| Hold by G-GOLDEN or G-CONFIG | 4 `HOLD`, no file changed |
| Column `location` or `game_type` missing | 0, tables kept, eight `FAIL` that name the right rule |
| Undo as specified; again | 0 `PUBLISH`, `check` passes; `SKIP` |

- The commit step of the weekly workflow was run word for word against a throwaway remote after every publishing scenario, and once with a rejected push. The second attempt succeeded.
- `tests/test_matchup_run.py` and `tests/test_run.py`: 83 passed.

**Docs**
- A builder written from `CONTRACTS.md` alone, before the specification or the code was read, matched all four files byte for byte on the baseline.
- 1,800 of 1,800 altered schedules agree for `upcoming`. For full builds the first pass differed in 5 of 14; the one examined was the case in C4 (1). After a one-line change to the reviewer's version, a replay of the same 14 gave 11 equal, 3 stopped by the input guard and none different, and 30 of 30 new builds agree.
- A full offline run, a fault run for C3, a check of the documents' figures against the data, and `validate_plan.py` (0 errors).

**Safety**
- A pattern scan of the diff and the commit messages for paths, addresses, tokens and private names.
- 11 weekly-style runs on crafted schedules, one also with cp1252 output.
- A mutant that lets exception text into published files: 58 tests fail, so the rule is guarded. Unchanged code: 314 pass on 3.11.
- Builder time with invented teams: 2,000 teams 3.3 s, 4,000 teams 30.6 s.

**Consumer**
- A full offline run: `PUBLISH`, 43 files identical, 0 non-volatile files differ.
- The four files placed in the preview workbook, with only the renamed table changed, recalculated in LibreOffice and compared with plain Python for five team pairs (234 cells each): 0 mismatches and 0 error cells.
- The same workbook with altered data (see C1), and a profile of every column.

## Confirmed good

- **Values.** All four tables equal two independent implementations, and their hashes equal the reference values in specification 11.3. This still holds after the rulings and round 2.
- **Determinism.** No dependence on input order, no clock, network or random value, and no state between calls.
- **Containment.** A failing builder or check leaves the main data published. Only the class name of an unexpected exception is published, never its text or a path.
- **No publish on every run.** A run with nothing new is `SKIP`.
- **Release assets.** All four are byte-identical with and without the new files.
- **Workflows.** No change is needed. Results other than `PASS` reach the run summary. The critic found one case where the summary cut this note off, when many old seasons were re-uploaded (critic/G2). It is fixed: the note now comes first.
- **Privacy.** No personal data, real machine path, token or private name was found in the diff or the commit messages. The two paths in the tests are invented.
- **Licence.** `DATA-LICENSE.md` credits nflverse (CC BY 4.0), says the data is modified, and names the matchup tables.
- **Visitor page.** The figures hold: team defense is 55.4% of the total points, its average rose 49% from 2025, and 62.6% of the top-scorer rows rest on one game. No decision numbers. What was missing was an explanation of `ESPN_League` (critic/G1, fixed).
- **Ready for Build B.** Every block of the Compare sheet can be computed from the published columns. No file or column name needs to change before the merge.

## Not checked

- Desktop Excel, Power Query itself and Excel's speed.
- A live GitHub run by these reviewers. Dry runs with eight `PASS` exist for `2ce96d4` and for `dd24f8b`. The log has to be read again after the final state is pushed (acceptance criterion 9).
- The whole test suite was not part of these lenses. The re-test ran it in every pass; in the last one 1,363 tests pass on Python 3.13 and on 3.11.
- The reviewer did not read every line of the specification for privacy; the pattern scan covered all of it.
