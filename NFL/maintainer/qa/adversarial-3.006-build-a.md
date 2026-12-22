# Adversarial review of roadmap 3.006, Build A: checks, tests and replay

Reviewer: Q1 QA Reviewer, adversarial committee. Branch `agents/pensive-noether-dxfoz6`, compared with `origin/main`. Three lenses:
- **checks:** put faults into the builder and the inputs, and see whether the eight advisory checks notice;
- **tests:** mutate the code, move the clock and shuffle the order, and see whether the tests notice;
- **replay:** run the pipeline on the data as it stood in past weeks.

This report also records the adversarial challenge of all 33 findings of the review, including those in the companion report, [`review-3.006-build-a.md`](review-3.006-build-a.md).

- **Code reviewed:** commit `aa9926d` (`2ce96d4` plus input-guard rule 5).
- **State after the fixes:** the final state, after round 1 (commit `dd24f8b`), the rulings R7 to R14 and round 2, as tested in [`retest-3.006-build-a.md`](retest-3.006-build-a.md), pass 3. The rulings are in section 0 of the [specification](../research/3.006-build-a-spec.md).
- Reviewers worked on private copies in git-ignored scratch folders. They changed no tracked file.

## Verdict

**No finding of these lenses stands against the merge any more.** The one Major finding, **checks/C1** (points under the wrong team, position or game gave eight `PASS`), is fixed by ruling R7 and was tested again in two passes. The verdict for Build A as a whole is in the re-test report: ready to merge.

- **Earlier verdict, after round 1: not ready to merge**, because checks/C1 waited for a ruling. It was a gap in the advisory checks, not a data defect: the published tables were correct, and the existing tests killed all eight faults that show the gap.
- No Critical finding. After the challenge: 1 Major and 15 Minor in these three lenses.
- Final state: **15 fixed, 1 accepted** (checks/C3, ruling R9). After round 1 it was 12 fixed, 2 partly fixed (checks/C2, checks/C4), 1 accepted and 1 not fixed (checks/C1).
- The replay of past weeks found no wrong table, no exception and no false alarm.
- The challenge refuted none of the 33 findings. It lowered one grade and narrowed nine.

## Findings

| ID | Finding | Reviewer | Challenge | Final grade | Final state |
|---|---|---|---|---|---|
| checks/C1 | No check compares team points per team and bucket with the player rows | Major | Confirmed | **Major** | **Fixed** (R7) |
| checks/C2 | TG-ROWS misses a published game that is half loaded | Minor | Confirmed | Minor | Fixed (R8) |
| checks/C3 | Row order of two tables is not checked | Minor | Partly | Minor | Accepted; "Limits" says so (R9) |
| checks/C4 | A wrong shared constant is invisible to the checks | Minor | Confirmed | Minor | Fixed |
| tests/C1 | No test builds more than 20 healthy games | Major | Confirmed | Minor | Fixed |
| tests/C2 | "Latest date of the anchor week" is untested | Minor | Confirmed | Minor | Fixed |
| tests/C3 | Season and week comparison is not tested against an earlier season | Minor | Confirmed | Minor | Fixed |
| tests/C4 | PV-TOP's own ranking and latest name are untested | Minor | Confirmed | Minor | Fixed |
| tests/C5 | TG-SUM is tested only with a total that is too high | Minor | Confirmed | Minor | Fixed |
| tests/C6 | TG-KEY's recount in date order is untested | Minor | Confirmed | Minor | Fixed |
| tests/C7 | Invalid-date cases accept the wrong message | Minor | Confirmed | Minor | Fixed |
| tests/C8 | The checks' reading of the schedule is untested | Minor | Confirmed | Minor | Fixed |
| tests/C9 | Three reader guards have no test | Minor | Confirmed | Minor | Fixed |
| tests/C10 | No test checks manifest kind and season for the existing files | Minor | Partly | Minor | Fixed |
| tests/C11 | Smaller untested rules | Minor | Confirmed | Minor | Fixed |
| replay/P1 | `upcoming.csv` can be header-only in the playoffs, and readers are not told | Minor | Confirmed | Minor | Fixed |

### Critical

None.

### Major

**checks/C1. Points under the wrong team, bucket or game pass all eight checks.** File: `NFL/03-pipeline/nflpipe/matchup_gates.py`.
- **Cause:** TG-SUM compared the player rows with `team_games` only as one total per season. TG-MIRROR and TS-AVG compare `team_games` with itself or with a table made from it. PV-TOP never reads a points column of `team_games`.
- **Evidence:** eight builder faults on the full real baseline, each with eight `PASS` at the time of the review:

| Fault | Rows of `team_games` that are wrong (of 5,434) |
|---|---|
| b10: every team gets its opponent's points | 5,434, and 320 of 330 rows of `team_season` |
| b11: only team defense goes to the opponent | 5,392 |
| b12: only kickers go to the opponent | 5,100 |
| b06: kicker and tight end totals exchanged | 5,434 |
| b07: wide receivers added to running backs | 5,434 |
| b15: weeks 1 and 2 of each team exchanged | 638 |
| b13, b14: 10 points moved between buckets, or between the two teams of one game | single games |

- **Challenge: confirmed, stays Major.** All eight were reproduced with a separate driver. In its favour: the published data is correct, the code follows the literal TG-SUM rule, the checks are advisory, and the tests kill all eight faults. That does not refute it. No ruling accepted the gap, the "Limits" paragraph did not declare it, and it contradicted the stated purpose of the checks. "Major" is about the value of the checks during their trial, not about a published number.
- **After round 1: not fixed.** The fixer accepted the gap but left it, because the fix extends a published rule. Pass 1 of the re-test repeated the eight faults: eight `PASS` each time.
- **Final: fixed by ruling R7.** In every row, each of the six bucket columns `ff_qb` to `ff_dst` must now equal the rounded sum of that team's counted player rows in that bucket, exactly. The rule is in specification 7.2 and `CONTRACTS.md` section 6.
  - TG-SUM reports each of the eight faults in all 16 data states of the fault test, for example `2017_01_ARI_DET ARI ff_k 7, expected 4.00`.
  - Two re-test passes wrote their own faults: 30 of 30 and 26 of 26 are reported. With the checks as they were before the ruling, only 6 of those 26 are.
  - The unmodified builder keeps eight `PASS` on real data, and no replayed past week gave a false alarm.
  - New tests exchange the points of the two teams in each bucket, put points into the wrong bucket, and change one value by 0.001.

### Minor: checks

**checks/C2. TG-ROWS does not notice a published game in which a team has a D/ST row but no player rows.** File: `NFL/03-pipeline/nflpipe/matchup_gates.py`.
- Evidence: the check looked only at games missing from `team_games`. With a builder fault that asks only for a D/ST row, `2025_06_DAL_CAR` was published with 0 for all of Carolina's offense, and all eight checks passed.
- Challenge: confirmed. It needs a builder regression and a half-loaded game at the same time, and an existing test kills the fault. The fix for C1 would not cover it, because 0 is the right sum for a team without player rows.
- After round 1: partly. The check warned `2025_06_DAL_CAR (1 of 2 teams loaded)`, and a test killed the old condition, but the documents did not state the rule.
- Final: **fixed by ruling R8**. Specification 7.2 (clause c) and `CONTRACTS.md` section 6 now say that both teams of every published game must be loaded. Pass 2 saw the warning for four faulty builders that publish a half-loaded game.

**checks/C3. Row order of `team_games` and `team_season`, and column order of all tables, are not checked.** File: `NFL/03-pipeline/nflpipe/matchup_gates.py`.
- Evidence: five wrong row orders and one exchange of two bucket columns pass all eight checks.
- Challenge: partly. The facts are right, but it is not a departure from the specification, which asks for an order check only for the other two tables. No value is lost, because every row carries its key. Unit tests kill all six faults. The column part belongs to C4.
- After: **accepted by ruling R9**, no code change. The five row orders still pass. "Limits" in specification 7.2 and `CONTRACTS.md` section 6 now say that only the unit tests cover the row order of these two tables and the column order of all four.

**checks/C4. A wrong value in a shared constant is invisible to the checks.** File: `NFL/maintainer/research/3.006-build-a-spec.md`.
- Evidence: with `TOP_N` set to 6 the table holds six ranks per group and all checks pass, because the checks import the same constant.
- Challenge: confirmed as a documentation gap. The import is deliberate and allowed. Every constant the challenger changed made at least one matchup test fail.
- After round 1: partly. The specification and the contract said so; the docstring of `matchup_gates.py` still said that a mistake in the builder "cannot hide itself".
- Final: **fixed**. The docstring now speaks of the builder's logic only, and says that a wrong shared constant is caught by the unit tests. Pass 2 found that this was not yet true for the game types `DIV` and `CON`, and the fixer found the same for 13 of the 32 team codes. A test now pins both lists (N2 in the re-test report).
- Remark: the five row orders of C3 are builder logic too and still pass. "Limits" is exact on this point, the docstring is not.

### Minor: tests

In all of these the delivered code is right and the test was missing. The challenger reproduced each one.

**tests/C1. No test builds more than 20 healthy final games, so a guard that blocks every real run passes the suite.** File: `NFL/03-pipeline/tests/test_matchup.py`.
- Evidence: a guard that accepts only `Home`, or only `Neutral`, passes all matchup tests. The real schedule has 2,656 and 61 such final games in 2017-2026, so either slip would freeze the four tables while the run still exits 0.
- Challenge: confirmed, **lowered from Major to Minor**. The code is correct, the test list of the specification is met, and such a slip in this build would have failed the acceptance runs on real data. It is still the most valuable of the test gaps.
- After: **fixed**. Both mutants are killed.

**tests/C2. "Latest date of the anchor week" is untested in the builder and in UP-KEY.**
- Evidence: using the earliest date survives in both files, and so does dropping the week filter in the check.
- Challenge: confirmed, with two corrections to the proposed test. It did not kill the week-filter mutant, and one suggested change would have broken an existing test.
- After: **fixed**. Three mutants killed.

**tests/C3. Comparison by season and week is not tested against an earlier season.**
- Evidence: comparing by week alone survives. The real schedule always holds earlier Super Bowls.
- Challenge: confirmed. UP-KEY makes its own comparison and would warn.
- After: **fixed**. Mutant killed.

**tests/C4. PV-TOP's own ranking by points and latest name are untested.**
- Evidence: five mutants survive, for example ranking by player id or taking the first name.
- Challenge: confirmed. The effect of a slip is a false warning, not a wrong table.
- After: **fixed**. The four mutants of the re-test are killed.

**tests/C5. TG-SUM is tested only with a season total that is too high.**
- Evidence: without `abs()` the check misses missing points, and no test fails.
- Challenge: confirmed.
- After: **fixed**. The "too low" case kills the mutant.

**tests/C6. TG-KEY's recount in date order is never exercised.**
- Evidence: in every test world the file order equals the date order. The reviewer judged this by reading only.
- Challenge: confirmed by running it. Both mutants survive, and would give a false warning for a moved game.
- After: **fixed**. Both are killed.

**tests/C7. Invalid-date cases accept the wrong message.**
- Evidence: the expected words also occur in the text of another clause, so weakened date validation passes.
- Challenge: confirmed. The visible harm is mostly a wrong message, because the weakened check still warns in these cases.
- After: **fixed**. The cases ask for the full text, and four mutants are killed.

**tests/C8. The checks' reading of the schedule is untested** (unknown game type, one score of two, undated stale game).
- Evidence: an unscored preseason game would give a false UP-KEY warning, and one score of two would make checks fail with `TypeError`.
- Challenge: confirmed, with one correction. The reviewer's proposed test does not catch the undated case, which differs only when there is no anchor date at all.
- After: **fixed**. Seven mutants killed, that case included.

**tests/C9. Reader guards for row length, a missing column and NaN points have no test.** File: `NFL/03-pipeline/tests/test_matchup_run.py`.
- Evidence: removing any of them survives. Without the length check a row with an extra cell is read silently.
- Challenge: confirmed. The probability is low, because the pipeline writes these files itself. Two of the guards go beyond the text of the specification.
- After: **fixed**. Five mutants killed.

**tests/C10. No quick test checks manifest kind and season for the existing files.** File: `NFL/03-pipeline/tests/test_matchup_run.py`.
- Evidence: three slips in `manifest_kind` survive the quick regression, and so do 11 other mutants of the function.
- Challenge: partly. The gap is older than this build, the output is right, and no pipeline code reads the column. The reviewer was wrong to say that the baseline comparison would show such a slip: that tool treats `manifest.csv` as volatile.
- After: **fixed**. `test_manifest_kind` kills three mutants.

**tests/C11. Smaller untested rules.**
- Evidence: removing any of these survives: stripping of schedule text, season in the playing order, the two tracebacks in the log, and the log line per check.
- Challenge: confirmed. Each rule is stated in the specification.
- After: **fixed**. Five mutants killed.

### Minor: replay

**replay/P1. `upcoming.csv` can be header-only during the playoffs until a later run, and the reader documents do not say so.** Files: `NFL/CONTRACTS.md`, `NFL/04-data/README.md`.
- Evidence: when every game of a round is scored and the next round is not in the schedule yet, the list has 0 rows and UP-KEY passes. This happened after week 18 and after each of the three rounds that follow, in both replayed seasons. New pairings alone do not start a weekly run.
- Challenge: confirmed with a separate script on nine seasons (2017-2025): 0 rows until the next round is listed, then 4 or 6, 4, 2 and 1. The behaviour is specified, so this is a documentation gap only. How often it happens is not known, because nobody has evidence of when nflverse adds the pairings.
- After: **fixed**. The contract and the visitor page say the list can be empty between rounds. An over-strong claim in the specification and the plan was corrected too.

## The challenge of every finding

A second reviewer tried to refute each of the 33 findings, from the code and with separate runs where that was possible.

| Lens | Findings | Confirmed | Partly | Refuted | Grade changed |
|---|---|---|---|---|---|
| builder | 1 | 1 | 0 | 0 | 0 |
| run | 2 | 1 | 1 | 0 | 0 |
| docs | 5 | 3 | 2 | 0 | 0 |
| safety | 6 | 4 | 2 | 0 | 0 |
| consumer | 3 | 1 | 2 | 0 | 0 |
| checks | 4 | 3 | 1 | 0 | 0 |
| tests | 11 | 10 | 1 | 0 | 1 (Major to Minor) |
| replay | 1 | 1 | 0 | 0 | 0 |
| **Total** | **33** | **24** | **9** | **0** | **1** |

**No finding was refuted**, because the central fact of each could be reproduced or read in the code or text. What the challenge changed was the weight and the reasoning.

Why nine were confirmed only in part:
- **The behaviour is what the specification asks for:** checks/C3, run/R2, docs/C3, safety/S3.
- **It is optional hardening, or a property of the host:** safety/S2, consumer/C3.
- **One part is hardly a defect, or is overstated:** docs/C4, consumer/C1.
- **It is older than this build:** tests/C10.

Reviewers' statements that the challenge corrected:
- builder/B1: the example numbers suggested for the test would have missed one of the mutants.
- tests/C2 and tests/C8: a proposed test did not catch every mutant it was meant for.
- tests/C10: the baseline comparison would not have shown the fault.
- docs/C5: the cancelled 2022 game is missing from the schedule; it is not a row without statistics.
- consumer/C2: the specification asks for at least 22 meeting rows; 24 was the reviewer's own margin.
- consumer/C3: the matchup files are not the first ones meant to be read together.

**Grades:** the reviewers gave 2 Major and 31 Minor. After the challenge there are 1 Major and 32 Minor.

**State of all 33:**

| When | Fixed | Partly | Accepted | Not fixed |
|---|---|---|---|---|
| After round 1 | 27 | 2 (checks/C2, checks/C4) | 3 (checks/C3, safety/S2, safety/S3) | 1 (checks/C1) |
| Final | **31** | 0 | **2** (checks/C3 by R9, safety/S3 by R11) | 0 |

"Accepted" means that a finding needs no code change under the specification. Ruling R10 turned safety/S2 into a fix.

**Found after this review:** four findings by the re-test (N1 to N4, all Minor) and five gaps by the completeness critic (critic/G1 to G5, one of them Major and fixed). They are described in the re-test report. N1 is older than Build A: without the schedule's `game_type` column, a green run publishes every completed season as `in_progress`. It is logged as RAID-119 for version 3.007 (ruling R14).

## What was run, and the results

### Fault injection against the eight checks (Python 3.13)

These are the numbers of the review. The numbers after the rulings are under "After the rulings and round 2".

- **Baseline:** eight `PASS` on real data for 2017-2026: 2,717 games, 70,532 in-scope rows, 20,677 top-scorer rows, 17 upcoming games.
- **118 single faults in the builder, on 16 states cut from real data:** 93 caught, 15 not caught, 10 changed no table there. Seven more states made nine of those ten matter: 8 were caught or raised an error, 1 was not. The tenth (the league name) cannot be reached in this harness; the test suite kills it.
- **The 16 faults not caught:** 8 of attribution (C1), 5 of row order (C3), 2 shared constants (C4; one of them is the column exchange in C3), 1 half-loaded game (C2). At least one existing test kills each of them.
- **False alarms:** none in 192 replayed states of the 2025 season (64 game dates, with statistics on time, one day late, or ahead of the scores).
- **Damaged inputs:** 98 damaged or altered inputs, such as missing, empty, truncated or non-UTF-8 files. None escaped. Each gave eight results, and no text held a path or a line break.

### Mutation and clock tests of the test suite

- **1,232 systematic single-point mutants** against the three matchup test files on Python 3.13:

| File | Killed | Of |
|---|---|---|
| `matchup.py` | 339 | 357 |
| `matchup_gates.py` | 662 | 751 |
| New parts of `run.py` | 99 | 124 |
| Total | 1,100 | 1,232 |

- **The 132 survivors:** 26 new assertions killed 28 of the first 118, which proves that those change behaviour. The rest were judged by reading. Most of the 18 in `matchup.py` cannot change a result.
- **Moved clock:** the quick regression (933 tests) passes at seven moments from 2026-12-31 to 2028-03-01, on Python 3.13 and 3.11. 2028-02-29 passes too, on 3.13 only.
- **Order:** 483 matchup tests pass in three random orders, 241 pass as a random half, and each file passes alone.
- **Honesty:** a sample of expected values agrees with a hand calculation. No matchup test skips or is marked as an expected failure. No existing test file was changed.

### Replay of past weeks

- **258 as-of states through the real run**, each run twice: 2024 weeks 17 to 22, all of 2025, 2026 weeks 1 to 15, both Super Bowls, the off-season, a new schedule, a season opener, and window moves.

| Result of the two runs | States |
|---|---|
| `PUBLISH`, then `SKIP` | 241 |
| `SKIP` both times | 3 |
| `HOLD` both times, by gates older than Build A | 14 |

- **The 14 holds:** 9 by G-GOLDEN, whose fixtures pin values later than the replayed date, and 5 by G-SHRINK, on games half loaded on purpose.
- **Checks:** eight `PASS` in every state except the 13 with a team removed on purpose. There only TG-ROWS warned, and it named the game.
- **Upcoming list:** equal to an independent expectation in every state. Never more than 32 rows, and no label twice.
- **Repeat runs:** no byte of the five files changed in any state.
- **823 more day states, 2018 to 2026**, through the real matchup step alone: no exception and no guard stop.
- **Special cases:** the cancelled 2022 game, the postponed games of 2020, and 3,488 calendar days: handled as specified.
- **Hash seeds and versions:** the same five files on three hash seeds and on Python 3.11 and 3.13.
- **Cost:** about 2 s for the tables and 2 s for the checks on ten seasons (3.13).

### After round 1

- The fixer reports 45 mutants for the test gaps and the code fixes, each killed by the new tests.
- The re-test ran 53 mutants. 51 were killed; the other two were its own additions and cannot change a result.
- The re-test ran the whole suite: 1,352 tests pass on Python 3.13 and on 3.11.
- The four tables still have the reference hashes, so the fixes changed no published table.

### After the rulings and round 2

- **The same 118 builder faults on the same 16 states:** 101 caught, 7 not caught, 10 changed no table there. The 7 are the five row orders (checks/C3) and two shared constants (checks/C4), and the unit tests kill each of them.
- **Mutants of the new code:** the fixers ran 14 and 18, pass 2 ran 16 and pass 3 ran 17. All were killed.
- **Replayed past weeks:** 13 states in pass 2 and 13 in pass 3 behaved as expected. Only half-loaded games gave a warning, and only from TG-ROWS.
- **Whole suite:** 1,363 tests pass on Python 3.13 and on 3.11.
- **Tables:** all four reference hashes still match, on both inputs.

## Not checked

- **Live GitHub run of the final state.** Dry runs with eight `PASS` exist for `2ce96d4` and for `dd24f8b`. Acceptance criterion 9 has to be read again after the push.
- **`tests/test_workflows.py`** was not part of these lenses. The re-test ran it.
- **Limits of the replay:**
  - The offline data starts in 2017, so 2024 and 2025 ran with shorter windows than the real ones.
  - Today's schedule was used. Past kickoff changes and the day nflverse added each playoff game are not known.
  - Later corrections by nflverse were not replayed.
  - G-GOLDEN and G-ESPN were not allowed to hold in four of the replay chains, because their fixtures did not fit the earlier dates.
  - The variant with scores one day late was stopped in 2023, so 2024 to 2026 are not covered there.
