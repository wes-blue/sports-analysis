# QA Disposition: roadmap 3.006, Build A (matchup data)

| | |
|---|---|
| Change | The pipeline publishes four tables in `NFL/04-data/matchup/` (`team_games`, `team_season`, `top_players_vs_opp`, `upcoming`) and the results of eight advisory checks in `NFL/04-data/checks/matchup_gates.csv`. `pipeline_version` 1.3.0. No change to a workbook design, a release asset design, a workflow, a scoring rule or an existing published value |
| Specification | [`../research/3.006-build-a-spec.md`](../research/3.006-build-a-spec.md); rulings in its section 0 (decisions D-063 and D-064) |
| Review committee | [`review-3.006-build-a.md`](review-3.006-build-a.md) |
| Adversarial committee | [`adversarial-3.006-build-a.md`](adversarial-3.006-build-a.md): fault injection, mutation testing, replay of past weeks, and a challenge of every finding |
| Independent re-test | [`retest-3.006-build-a.md`](retest-3.006-build-a.md): **ready to merge** (pass 3) |
| Dispositions by | Orchestrator, 2026-12-22 |

## Verdict

**Approved for merge.** No Critical or Major finding is open. No error was found in a published table.

## What the approval rests on

- **Two implementations, one result.** The four tables equal an independent implementation of the specification byte for byte, on two data snapshots. A verifier recomputed every cell with separate code.
- **Existing files keep their bytes.** For the same input, 43 files are identical and the only new files are the five. The four release assets are byte-identical with and without them.
- **Weekly equals full.** A run that rebuilds 2026 only gives the same five files as a full run.
- **A failure stays contained.** With a forced error in the builder, the main data is still published and the last good tables are kept.
- **Tests.** 1,363 pass on Python 3.11 and 3.13 (828 before). No existing test was changed.
- **The orchestrator's own run** (offline, all seasons): PUBLISH, eight PASS, the four reference hashes, and KC v BUF with 12 meetings, KC 5-7, home 3-4, away 2-3.

## Findings and dispositions

The three reports list every finding with its evidence. In summary:

| Group | Count | Disposition |
|---|---|---|
| Review findings, Critical | 0 | |
| Review findings, Major after the challenge | 1 | **Fixed** (checks/C1): the check TG-SUM now compares every team, game and position with the player rows. Before, points under the wrong team or position passed all eight checks |
| Review findings, Minor | 32 | 30 **fixed**; 2 **accepted** by ruling (checks/C3 by R9, safety/S3 by R11) |
| Completeness critic, Major | 1 | **Fixed** (G1): the visitor page says that `ESPN_League` is one league's own scoring, not ESPN's standard scoring |
| Completeness critic, Minor | 4 | G2 (a note cut off in the run summary) and G5 (records) **fixed**. G3 (pull request text) **fixed** by the orchestrator. G4 (a merge during a scheduled run) **logged** as RAID-121, with a step before the merge |
| Re-test, new, Minor | 4 | N2 and N3 **fixed**. N1 and N4 are older than this build and **logged** as RAID-119 and RAID-120 for the hardening version |

## Before the merge

- Read the `config-check` log of the final commit: eight PASS, or a TG-ROWS warning that names a half-loaded game (ruling R2).
- Check on the Actions tab that no weekly or monthly run is in progress or queued (RAID-121).

## What the merge starts

- `nfl-pipeline-weekly` and `nfl-pipeline-ci`. The weekly run rebuilds all ten seasons, because `pipeline_version` changed, and commits the five new files together with whatever nflverse corrected or added since the last publish.
- The four release assets are rebuilt with the same design and newer data. Each link is down for about a second.

## After the merge (mandatory, specification 12 item 7)

The five raw addresses answer, `checks/matchup_gates.csv` is as described above, and the next run without new data is SKIP. If files are missing or a row says FAIL, Build A is not released: it is fixed forward.
