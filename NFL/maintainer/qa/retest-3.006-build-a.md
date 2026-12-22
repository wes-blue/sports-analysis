# Independent re-test of roadmap 3.006, Build A (Q1 QA Reviewer): final state after three passes

Branch `agents/pensive-noether-dxfoz6`, compared with `origin/main`. All passes ran on 2026-12-22. The re-test is separate from the build, the review and the fixes, and passes 2 and 3 wrote their own fault sets. The work was done in private copies in `NFL/.work/review-a/` (git-ignored). No pass changed a tracked file, and every file in `NFL/04-data/` kept its bytes while a pass ran.

## Verdict

**Ready to merge.** This is the verdict of pass 3, the last one. It holds for commit `49ffeef` plus the uncommitted changes of that moment (SHA-256 of `git diff HEAD`: `f5486d75...`). The tree still had that value when this report was finished.

- No Critical and no Major finding is open. The two Major ones are fixed: **checks/C1** (points under the wrong team or position passed all checks) and **critic/G1** (the visitor page did not say whose scoring it uses).
- Of the 33 findings of the review, **31 are fixed and 2 are accepted by a ruling** (checks/C3, safety/S3).
- The passes and the completeness critic added 9 findings. 5 are fixed and 1 is logged as a risk. 3 are open, all Minor: N4, critic/G3 and critic/G4. None of the three is a fault in a published table.
- No fix changed a published table. All four reference hashes still match, on both inputs.

**Still to do, outside this re-test:**
1. Commit and push the tested state. Then read the `config-check` log of that commit (criterion 9): eight `PASS`, or a TG-ROWS warning that names a half-loaded game. The job is green even with `FAIL` rows.
2. Rewrite the description of pull request 12 (critic/G3).
3. Just before the merge, check that no weekly or monthly run is in progress or queued (critic/G4).
4. After the merge, do the check in specification 12 item 7.

### History of the verdicts

| Step | State tested | Verdict | Why |
|---|---|---|---|
| Review, eight lenses | `2ce96d4` and `aa9926d` | Not ready | checks/C1, Major |
| Pass 1 | `aa9926d` plus the fixes of round 1, later committed as `dd24f8b` | **Not ready** | checks/C1 still open: it waited for a ruling. 27 of 33 fixed, 2 partly, 3 accepted, 1 not fixed. New: N1 |
| Pass 2 | `dd24f8b` plus the rulings R7 to R14, uncommitted (`4b6ffa2a...`) | Ready | checks/C1 closed. New: N2 and N3, both Minor |
| Completeness critic, on the state of pass 2 | the same | Gives no verdict | 5 gaps. One is Major and had to be fixed before the merge: critic/G1 |
| Pass 3 | `49ffeef` plus the fixes of round 2, uncommitted (`f5486d75...`) | **Ready** | Everything above tested again. New: N4, Minor |

## The rulings after the review

Section 0 of the [specification](../research/3.006-build-a-spec.md) holds the full text (decision D-064).

| Ruling | Finding | What was changed | How it was confirmed |
|---|---|---|---|
| R7 | checks/C1 | TG-SUM compares each of the six bucket columns of every row of `team_games` with the player rows, exactly | See "The wider TG-SUM" |
| R8 | checks/C2 | TG-ROWS requires both teams of every published game to be loaded. The code did this since round 1; now both documents say so | Half-loaded games published by faulty builders are named, also when the season count agrees |
| R9 | checks/C3 | No order check at run time. "Limits" in 7.2 and `CONTRACTS.md` section 6 say that the unit tests cover it | Reversed row order still gives eight `PASS`, as the text now says |
| R10 | safety/S2 | `say()` in `run.py` writes `##[` as `## [` | Crafted schedules: no `##[` on either output of `run`, and the published text is unchanged. For `resolve` see N4 |
| R11 | safety/S3 | `CONTRACTS.md` 5.6 tells readers to treat text columns as text, not as formulas | Sentence compared word for word |
| R12 | safety/S1 | Specification 7.3 and `CONTRACTS.md` section 6 state the cut at 200 characters, which the code had since round 1 | An id of 300,000 characters gives a check text of 470 characters |
| R13 | none | A missing `gametime` column stops nothing: `game_time` in `upcoming` is then blank | Eight `PASS`, and only `upcoming` changes. `resolve` ends with exit 1, as specification 4.15 now says |
| R14 | N1 | Older than Build A and not fixed here. Logged as RAID-119 for version 3.007 | Reproduced again; RAID-119 describes it correctly |

Two smaller points were settled with them. The docstring of `matchup_gates.py` has the ruled wording (checks/C4), and the "Superseded in part" notes in the two v2 design files are accepted.

## The 33 findings of the review

The state is the final one. Where it changed after pass 1, the state of pass 1 is in brackets. "Mutant" means a fault put into a private copy; "killed" means that at least one test failed.

| ID | State | Evidence |
|---|---|---|
| builder/B1 | **Fixed** | Four double-rounding mutants, and a fifth for the top-player average, are killed by `test_values_are_rounded_once_from_their_unrounded_total`. |
| checks/C1 (Major) | **Fixed** (pass 1: not fixed) | In pass 1, faults b06, b07 and b10 to b15 each gave eight `PASS`. After R7, TG-SUM reports every one of them. |
| checks/C2 | **Fixed** (pass 1: partly) | The code warned since round 1: `2025_06_DAL_CAR (1 of 2 teams loaded)`. Specification 7.2 and `CONTRACTS.md` section 6 now state the rule. |
| checks/C3 | **Accepted**, R9 | Faults g10, g11, t12, t13 and t17 still pass all checks. The text now says that only the unit tests cover the row order. |
| checks/C4 | **Fixed** (pass 1: partly) | The specification and the contract said so since round 1; the docstring now does too. Its claim about the unit tests became fully true with the fix of N2. |
| run/R1 | **Fixed** | Undo replayed. Version 1.3.0: `SKIP`, `check` fails G-INDEX, 5 stale manifest rows. With `--force`: `PUBLISH`, `check` passes, 0 rows. With 1.2.1: `PUBLISH`, `check` passes. Specification 12 item 8 says exactly this. |
| run/R2 | **Fixed** | A forced error in `matchup_gates.write` still gives exit 1 with the published data untouched. Both docstrings now promise only that. |
| tests/C1 | **Fixed** | Both guard mutants killed (`Home`, `Neutral`). |
| tests/C2 | **Fixed** | Three mutants killed (builder, UP-KEY, week filter). |
| tests/C3 | **Fixed** | Mutant killed. |
| tests/C4 | **Fixed** | Four mutants killed. |
| tests/C5 | **Fixed** | Mutant killed by the "too low" case. |
| tests/C6 | **Fixed** | Two mutants killed. |
| tests/C7 | **Fixed** | Four mutants killed. |
| tests/C8 | **Fixed** | Seven mutants killed, the case without an anchor date included. |
| tests/C9 | **Fixed** | Five mutants killed. |
| tests/C10 | **Fixed** | Three mutants killed by `test_manifest_kind`. |
| tests/C11 | **Fixed** | Five mutants killed. |
| replay/P1 | **Fixed** | Schedule cut after each round of 2017-2025: 0 rows until the next round is listed, then 4 or 6, 4, 2 and 1. The contract and the visitor page say the list can be empty. |
| docs/C1 | **Fixed** | FR-61 has the fifth rule and a fitting acceptance text. `PLAN.md` equals a fresh rendering. |
| docs/C2 | **Fixed** | Run without the league: seven "not applicable", UP-KEY evaluated. The contract says "all checks except UP-KEY". |
| docs/C3 | **Fixed** | Contract text compared with `same_matchup_rules` and `keep_matchup`. The mutant that always keeps the tables is killed by 9 tests. |
| docs/C4 | **Fixed** | Undated anchor week: the dated earlier game is kept and the undated one dropped, as the contract says. The same-team-twice sentence matches the code (read). |
| docs/C5 | **Fixed** | `LEAGUE` rows: 512 (2017-2020), 544 (2021, 2023-2025), 542 (2022), as written. |
| safety/S1 | **Fixed**, documented by R12 | Case with three very long ids on Python 3.12: exit 0, `PUBLISH`, check file 1.6 KB. |
| safety/S2 | **Fixed** for the lines printed by `say()`, R10 (pass 1: accepted) | In pass 1 the log line still held `##[error]INJECTED`. It now shows `## [error]INJECTED`. |
| safety/S3 | **Accepted**, R11 | Formula text still reaches `upcoming.csv`, because the column is a copy. The contract now warns readers. |
| safety/S4 | **Fixed** | Non-ASCII id with cp1252 output on Python 3.12: exit 0, `PUBLISH`, the character is escaped in the log. |
| safety/S5 | **Fixed** | Set-up lines run from `NFL/maintainer`, then the folder change: Python 3.13.18, exit 0. |
| safety/S6 | **Fixed** | Both sentences read and correct. |
| consumer/C1 | **Fixed** | Specification section 13 lists the six data states; 1, 3 and 4 are named as test cases. Read only; LibreOffice was not run again. |
| consumer/C2 | **Fixed** | Both design notes start with a "Superseded in part" note that agrees with sections 0, 3 and 13. |
| consumer/C3 | **Fixed** | The visitor page names the delay of about five minutes. It was not measured again. |

## Findings added by the re-test and by the completeness critic

The re-test findings are numbered through here. In the notes of pass 2, N2 and N3 were called N1 and N2; in the notes of pass 3, N4 was called N2.

| ID | Grade | State |
|---|---|---|
| N1 (pass 1) | Minor, older than Build A | **Logged**, RAID-119 for 3.007 (R14) |
| N2 (pass 2) | Minor | **Fixed** |
| N3 (pass 2) | Minor | **Fixed** |
| N4 (pass 3) | Minor, older than Build A | **Open**, does not hold the merge |
| critic/G1 | **Major** | **Fixed** |
| critic/G2 | Minor | **Fixed** |
| critic/G3 | Minor | **Open**, to do before the merge |
| critic/G4 | Minor, mostly older than Build A | **Open**, one check before the merge |
| critic/G5 | Minor | **Fixed** |

**N1. Without the schedule's `game_type` column, a green run publishes every completed season as `in_progress` in `seasons.csv`.** File: `NFL/03-pipeline/nflpipe/run.py`.
- G-ROWS and G-LONGTD then pass with 0 seasons compared (normally 18 and 9). Rule 5 protects the matchup tables, not the main data. The code on `origin/main` does the same on the same input.
- State: not in Build A. For 3.007: hold the run when no schedule row has a known game type.

**N2. No test noticed when `DIV` or `CON` was missing from `GAME_TYPES`.** File: `NFL/03-pipeline/tests/test_matchup.py`.
- Three texts said that the unit tests catch a wrong shared constant. That was not true for this one. It would not have stayed hidden on real data: without `CON`, TG-JOIN reports 458 problems and TG-ROWS 9.
- The fixer found the same gap in `FRANCHISES`: 13 of the 32 team codes could be misspelled without a failing test.
- State: fixed. `test_tables_franchises_and_game_types` pins both lists in full.

**N3. Decision D-064 did not match the documents in two places.** File: `NFL/maintainer/governance/DECISIONS.md`.
- It said that the visitor page explains what `ESPN_League` is, which the page did not do yet. It also shortened R9 too far: PV-TOP and UP-KEY do check the row order of their tables.
- State: fixed. The page has the statement (critic/G1), and commit `49ffeef` corrected the R9 part.

**N4. Upstream text can still form a runner command in the log through `resolve`.** File: `NFL/03-pipeline/nflpipe/resolve.py`.
- With a schedule date of `##[group]##[warning]x`, `nflpipe resolve` exits 1 and prints the value unchanged. The scheduled weekly job runs this command. The error lines at the end of `run` do not use `say()` either, but no schedule value was found that reaches them.
- R10 is implemented as ruled. Its texts claim more than that: specification section 0 and 7.4 say that upstream text "cannot form" such a command in the log, and D-064 says that log lines "cannot carry" one. This is true only for lines printed by `say()`.
- State: open. Suggested: narrow the wording in the three places, and add `resolve` and the error lines of `run` to the hardening version 3.007, next to RAID-119. Specification section 1 forbids changing `resolve.py` in Build A.

**critic/G1 (Major). The visitor page did not say that `ESPN_League` is one league's own scoring.** File: `NFL/04-data/README.md`.
- The values are right, but a visitor would read them as normal ESPN points. In 2026 a team defense averages 196.8 points per game, of which 106.3 are kick-return yards and 68.8 are tackles. Running backs average 9.56 points per player row, against 7.36 under PPR.
- No review lens and no earlier report had raised this.
- State: fixed. The page says so in a paragraph before the numbered list, with examples, where the rules are, and which files hold other scoring. `CONTRACTS.md` 5.6 has the same fact. Pass 3 compared the text with `NFL/02-config/`: it agrees.

**critic/G2. The run summary could cut off the note about the matchup checks.** File: `NFL/03-pipeline/nflpipe/run.py`.
- The workflows cut each summary line at 400 characters, and the note came after the notes on re-uploaded seasons. With nine such seasons, eight `FAIL` results showed only as `matchup tables: TG-SUM F`. `run_log.csv` kept the full text.
- State: fixed. The matchup note now comes first. A new test with nine such notes fails if it moves back or if another note is lost. Tables and check texts do not change.

**critic/G3. The description of pull request 12 is out of date, and the merge is decided on it.**
- It still says that `matchup.py` holds the interface only and that nothing calls it, and it lists the builder, the checks, the tests and the documents as still to come. "What does not change" is true only for the same input data.
- State: open. Read again on GitHub for this report: unchanged. It should say what was built and the QA verdict; that the merge starts one weekly run and one CI run and replaces all four downloads with new data; that the new addresses answer only after that run is green, plus about five minutes; and that a green run alone does not prove that the tables were built.

**critic/G4. If the merge lands while a scheduled run is working, that run puts back the old visitor page.** File: `.github/workflows/nfl-pipeline-weekly.yml`.
- After a rejected push, the commit step replaces the whole `NFL/04-data` folder with its own copy, `README.md` included. The run started by the merge then restores the page but drops the other run's row in `run_log.csv`. The critic reproduced this with the real step and a throwaway remote; the fixer confirmed it by reading.
- State: open. Specification section 1 forbids workflow changes in Build A. Before the merge: check on the Actions tab that no weekly or monthly run is in progress or queued. For 3.007: log the retry logic as a risk; the plan has no entry for it yet.

**critic/G5. The rulings were not in the decision log, and the memory file described the state before the build.** Files: `DECISIONS.md` and `MEMORY.md` in `NFL/maintainer/governance/`.
- State: fixed in commits `c443488` and `49ffeef` (read for this report). The specification and the plan point to D-064.

## Final passes: results

### The wider TG-SUM (checks/C1)

Each set of faults keeps the season totals, the sums and the mirror right as far as possible, so that only a comparison with the player rows can notice.

| Who | Faults | Reported |
|---|---|---|
| Fixer, the eight faults of checks/C1 in 16 data states | 8 | 8, each in all 16 states, by TG-SUM |
| Pass 2, own set on the real baseline | 30 | 30: 25 by TG-SUM alone, 2 by TS-AVG (one of them also by TG-SUM), 3 by PV-TOP |
| Pass 3, own set on the real baseline | 26 | 26: 23 by TG-SUM, 3 by PV-TOP |

- **Control:** with the checks as committed in `dd24f8b`, only 6 of the 26 faults of pass 3 are reported.
- The sets include kickers, team defenses, Super Bowls, relocated teams, traded players, two games of one team exchanged, and one cent moved between two positions. An item reads, for example, `2024_01_BAL_KC BAL ff_k 9, expected 7.00`.
- **The first review's whole set of 118 builder faults:** 101 caught (93 before), 10 change no table in these states, 7 not caught. The 7 are the five row orders of R9 and two wrong shared constants. The unit tests catch those.
- **No false alarm:** the unmodified builder gives eight `PASS` on the baseline and on the published data, and with points rounded to 1 and to 0 decimals. Pass 2 and pass 3 each cut real data back to 13 past moments, such as a Thursday, an open Monday game, the playoffs and the off-season. All 26 behaved as expected: 23 gave eight `PASS`, and the 3 with half-loaded games gave a TG-ROWS warning only.
- **Cost:** about 0.1 s more for all eight checks in one measurement, and no difference beyond the noise in another.

### The other changes

| What | Pass 2 | Pass 3 |
|---|---|---|
| Mutants of the changed code | 16 of 16 killed | 17 of 17 killed, the run note included |
| Own damage for each clause of the eight checks, on real tables | 36 cases, as documented | 81 of 81, as documented |
| `CONTRACTS.md` 5.6 and 6 and specification 7.2 and 7.3 against the code | Agree, except N2 | Agree |
| R10, crafted schedule through a full run | No `##[` in the log; also with cp1252 output | The same; `resolve` is not covered (N4) |

### Tests

| State | Three matchup files | Quick regression | Whole suite with `test_workflows.py` |
|---|---|---|---|
| Pass 1 | 524 | 974 | 1,352 |
| Pass 2 | 534 | 984 | 1,362 |
| Pass 3 (final) | 535 | 985 | **1,363** |

All pass on Python 3.13 and on 3.11. No test file that exists on `origin/main` was changed.

## Acceptance criteria (specification 11)

| # | Pass 1 | Final | Evidence of the final state (pass 3, unless named) |
|---|---|---|---|
| 1 | Pass | Pass | No diff in the workflows, `02-config`, `06-qa`, `05-excel`, the files section 1 names in `nflpipe/`, the workbook versions or `data_contract_version`. In `04-data` only `README.md` differs. |
| 2 | Pass | Pass | 1,363 tests pass on 3.13 (274 s) and on 3.11 (283 s). actionlint exits 0; the plan check ends `PASS: 0 errors`. |
| 3 | Pass | Pass | Full run on the baseline: exit 0, 43 files identical, 0 non-volatile files differ, exactly five new files. |
| 4 | Pass | Pass | Same command again: `SKIP`, exit 3, folder unchanged. |
| 5 | Pass | Pass | `nflpipe check`: 10 checks pass, 51 manifest hashes verified. |
| 6 | Pass | Pass | Weekly-style run rebuilt 2026 only; all five files equal the full run byte for byte. The same on Python 3.12. |
| 7 | Pass | Pass | All four release assets equal the baseline export. |
| 8 | Pass | Pass | Forced `KeyError` in the builder: exit 0 and the main data published, on a first publish and after a good one. With a changed scoring weight as well, the points tables are emptied and the text says so. No path is published. |
| 9 | Not run | **Not run** | Needs the pushed commit. The dry run on `dd24f8b` (run 50982166689) shows eight `PASS`, but it predates the rulings and round 2. |
| 10 | Pass | Pass | See "Scan". |
| 11 | Pass | Pass | `location` gives rule 2, `gameday` rule 1, `game_type` rule 5, the last also without the league. Each: exit 0, four files unchanged, eight `FAIL`. |
| 12 | Not run | Not run | Release register: the orchestrator's step. |
| 13 | Pass | Pass | 1,376,140.04 three ways, and 0 of 32,604 bucket cells differ from a recomputation without `nflpipe` (repeated in pass 2). |
| 14 | Pass | Pass | 534, 534, 534, 538, 570, 568, 570, 570, 570, and 446 for 2026 (pass 1). |
| 15 | Pass | Pass | The mirror holds in 5,434 rows (pass 1); eight `PASS` in every pass. |
| 16 | Pass | Pass | 12 KC v BUF meetings, all values as listed; 5-7, home 3-4, away 2-3 (pass 1). |
| 17 | Pass | Pass | ARI Away 33-30, 157.18 + 224 = 381.18; DAL 369.6 (pass 1). |
| 18 | Pass | Pass | Mahomes 246.46 (11), Kelce 245.9 (12), Hill 114.7 (5), Edwards-Helaire 79.5 (8), Butker 87 (11) (pass 1). |
| 19 | Pass | Pass | 22 SEA v SF meetings (pass 1). |

For 14 to 19 the results of pass 1 still apply, because the tables have the same bytes. Pass 1 read an earlier QA script line by line and then ran it: it imports nothing from `nflpipe`, recomputes all cells of the four tables, and reported 0 failed checks. Pass 1 repeated 13, 14, 15 and 19 with a second, shorter script.

**Reference hashes (11.3).** All four files match on both inputs, in rows, bytes and SHA-256, in all three passes.

| File | Baseline | Published data |
|---|---|---|
| `team_games` | `d9177829...` | `f594d6e8...` |
| `team_season` | `11492c97...` | `b9bdbf5e...` |
| `top_players_vs_opp` | `02356a84...` | `d7124ea6...` |
| `upcoming` | `2c3cdeb0...` | `2c3cdeb0...` |

## Scan of `git diff origin/main`

All three passes scanned the diff; passes 2 and 3 scanned every added line, the QA reports of that moment included. No email address, token, personal name or private repository name. The only paths are `/usr/bin/python3.12` in the runbook and invented ones in tests that prove such text is not published. No decision number on the visitor pages.

## Not checked, and remarks without a needed action

- **Live GitHub run** of the final state (criterion 9), and anything that happens only after the merge.
- **Docstring of `matchup_gates.py`:** the ruled sentence says that a mistake in the builder's logic cannot hide itself. The five row orders of R9 are such mistakes and still give eight `PASS`. "Limits" is exact on this point.
- **Reason given in R13:** "the league itself lists games without a time" holds in the schedule snapshot only for 259 games of 1999. Games without a fixed time carry a placeholder. The time also sets the order of games within a day in `upcoming`. The ruling stands on its other reason: the column feeds no calculation.
- **Sentence of R11:** "copied from nflverse as they are" stands beside contract rules that strip spaces, map three old team codes and blank invalid dates.
- **Check texts:** a value quoted inside an item is cut at 40 characters. Neither document mentions it.

## Pass 1 as it was reported

The verdict of pass 1, kept for the record:

> **Not ready to merge.** One Major finding is still open: **checks/C1**. Eight builder faults that put points under the wrong team, position or game still give eight `PASS`.
>
> - It is a gap in the advisory checks, not a data defect. The published tables are correct: every cell equals an independent recomputation, and all reference hashes match.
> - The fixer left it for the orchestrator, because closing it extends the TG-SUM rule of specification 7.2 and `CONTRACTS.md` section 6. A patch exists. I tested it, and it catches all eight faults.
> - **To close it:** rule on the TG-SUM extension, apply the patch, update both TG-SUM rows, and re-test that part.
> - Of 33 findings: 27 fixed, 2 partly, 3 accepted, 1 not fixed. There is 1 new finding, Minor, and it is older than Build A.
> - Criterion 9 (the live dry run) has to be read again after the push. The existing result is for commit `2ce96d4`, before input-guard rule 5 and before these fixes.

Pass 1 ran 53 mutants, of which 51 were killed. The other two were its own additions and cannot change a result: a default that is never used, and a season filter that has no rows to filter.

## Commands

Run from the repository root with the runbook's set-up lines; `T` = the scratch folder.

| Command | Result |
|---|---|
| `$PY -m pytest -q -p no:cacheprovider`, then `$PY311` (in `NFL/03-pipeline`) | Pass 1: 1,352 passed each; pass 2: 1,362; pass 3: 1,363 |
| `tools/offline.py cache run --seasons all` on a copy of the baseline, twice | exit 0, then 3 |
| `tools/compare.py` baseline, result | 0 non-volatile files differ |
| `tools/offline.py cache run --seasons current` on `seed-no-drift` with version 1.3.0 | exit 0, five files equal |
| `nflpipe export`, `refresh-workbook`, then `cmp` | four files equal |
| `nflpipe check` | exit 0 |
| `qa.py T/full-out games.csv` (pass 1) | 0 failed checks |
| `actionlint` with shellcheck; `validate_plan.py` | exit 0 each |
| `git diff --stat origin/main`, with the section 1 list | only `04-data/README.md` |
