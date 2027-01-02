# QA Disposition: roadmap 3.006, Build B (the Compare sheet)

| | |
|---|---|
| Change | `NFL-Analysis-Refresh.xlsx`, tables version 2: the sheets `Compare` and `Lists`, and four more queries that load `NFL/04-data/matchup/`. The two existing queries and their tables are unchanged. In the two workflows only comments and one line of release text changed |
| Specification | [`../research/3.006-build-b-spec.md`](../research/3.006-build-b-spec.md), rulings B1 to B34 (decision D-066) |
| Review of the numbers | [`review-3.006-build-b.md`](review-3.006-build-b.md): **ready for the owner's test** |
| Adversarial review of the file | [`adversarial-3.006-build-b.md`](adversarial-3.006-build-b.md): **ready for the owner's test** |
| Dispositions by | Orchestrator, 2026-12-22 |

## Verdict

**Approved for the owner's test in desktop Excel. Not approved for merge until that test has passed** (acceptance criteria B7 and B8). The merge publishes the file.

No Critical or Major finding was made in any round.

## Findings

| Findings | Disposition |
|---|---|
| Numbers 1 to 10 | **Fixed** (B24, B26 to B33) |
| Numbers 11: after a refresh of `TeamGames` alone, block C mixes two weeks | **Accepted.** `Start` says to refresh the four small tables together, and Refresh All does so |
| Package F1, F3, F5 | **Fixed** (B23, B24, B26) |
| Package F2: the owner's Excel may remember connection answers and show fewer prompts than a visitor sees | **Accepted.** The test keeps to what the owner needs. The guide tells visitors that Excel may ask once or more, and what to answer |
| Package F4: guard against a missing column | **Not taken** (B25) |
| Package F6: three more faults that only the digest test notices | **Accepted.** The file has none of them; they matter only for a later change, which needs a new digest and a review |

## Evidence

- 823 recalculated workbooks with 503,613 cells and all 496 pairs of teams in the re-test: no difference from an independent calculation.
- Open XML SDK validator: 0 errors. All six queries parse.
- 1,428 tests pass on Python 3.13; GitHub's checks are green on `d3a06ee`.
- The test copy is byte-identical to the file the merge will publish: 49,220 bytes, SHA-256 `de2c3184890ea4965e236e81f6bfc6e0cbb9bb5498a64c1d25f5af9ea73a0fbb`.

## What remains

1. The owner's test (question Q-028 in `../BLOCKERS.csv`).
2. If it passes: remove the test copy from the branch, mark the pull request ready, and the owner merges when no weekly or monthly run is in progress.
3. After the merge: the file at the public link has the SHA-256 above, the other three assets were replaced, and 3.006 gets its row in `RELEASES.md`.
