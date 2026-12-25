# NBA plan

Approved by the owner on 2026-12-25. Refer to any item by number and letter, for example 2C.

**Goal:** NBA statistics refreshed daily by GitHub Actions and loaded into Excel with Refresh All, for player, team, fantasy and 10-season trend analysis.

**Not included:** betting odds or records, predictions, injuries, live scores, personal details, NBA.com data, anything that runs on the owner's computer.

## Stage 1. Foundation

**1A. Project folders**
- `00-Governance`: plan, handoff, table definitions
- `05-Archived`: replaced workbooks
- `10-Assets`: test samples and check evidence
- `20-Projects`: code, tests, fantasy scoring file, published CSV files
- `30-Deliverables`: the current workbook
- `AGENTS.md` and `README.md` sit at the top of `NBA/`. Record the owner's approval that this project is public.

**1B. Boundaries and credit**
- Outside `NBA/`, touch only: new `.github/workflows/nba-*.yml` files, one NBA row in the root README, an NBA section in `DATA-LICENSE.md`.
- Credit "Data: SportsDataverse (sportsdataverse.org), CC BY 4.0" with a link, name ESPN as the origin, say what was changed, and state non-commercial use with no NBA or ESPN affiliation.

**1C. Table definitions**
- Write down every table, column and check before any code.
- Put the fantasy scoring in one CSV file the owner can edit on GitHub.

*Done when: the table list and scoring match what the owner asked for.*

## Stage 2. Data pipeline (Python)

**2A. Download**
- Player games, team games and schedules from SportsDataverse: the current season and the nine before it, rolling forward each October.
- Never save raw downloads in the repository. Record each file's update time and fingerprint.

**2B. Clean**
- Keep only games between NBA teams (IDs 1-30), which removes All-Star games.
- Tag regular season, play-in, playoffs and the NBA Cup final. The Cup final stays out of regular-season averages.
- Drop the second copies of three players the source lists twice.
- Drop players who did not play. Keep players with under a minute played. `TABLES.md` has the exact rule.
- Use the US Eastern game date, never UTC. Exclude postponed games.

**2C. Calculate the published tables**
- Player seasons and player months, 10 seasons: points, rebounds, assists, threes, steals, blocks, turnovers, minutes, combinations such as points + rebounds + assists, shooting, fantasy points. For traded players, one row per team plus a total. Months are stored one file per season.
- Player form: last 5, 10 and 20 games, home and away, days of rest.
- Team seasons and team months, 10 seasons: scoring, offense, defense, and pace (estimated from box scores, adjusted for overtime).
- Defense by position: what each team allows to guards, forwards and centers, by the source's listed position.
- Team form: the same splits as player form.
- Upcoming games: the next 7 days, with both teams' form and rest.
- Exact columns: `TABLES.md`.

**2D. Check**
- Block publishing on duplicates, or on any missing game, blank game or points mismatch that is not in a list of known source errors (at the start: 2 missing games, 6 blank play-in games from 2021, 9 points mismatches, 1 wrong date, 1 wrong overtime, 1 impossible value, 1 game with incomplete team statistics). Show these gaps in the data notes.
- New errors in one or two games of a date are published, marked in the data notes and raised as an alert. Three or more on a date, or more than ten in total, stop the update. (Decided by the owner on 2026-12-25.)
- Recalculate the results by a second, independently written method and compare every row.

*Done when: all 10 seasons build and every check passes.*

## Stage 3. Daily automation (GitHub Actions)

**3A. Daily run**
- In season, run about 9:17 am US Eastern, with a second try about 1:17 pm. Both move an hour later in daylight saving time.
- Publish only when there is new data and all checks pass; otherwise keep the last good files.

**3B. Alerts and upkeep**
- Open a GitHub issue when a run fails, or when data is more than two days old while games are being played.
- Run twice a month in the off-season, with an empty commit if the repository is quiet, so GitHub does not switch the schedule off.

**3C. Tests on every change**
- Run the tests on each pull request, without permission to publish.

*Done when: the tests pass on the pull request. The first live run is checked in 5B.*

## Stage 4. Excel workbook

**4A. Data connections**
- Build `NBA-Analysis-1.000.00.xlsx`, with one Power Query per published table.
- Add a query that loads one chosen season of game-by-game logs straight from SportsDataverse.

**4B. Analysis sheets**
- Start: how to refresh, and the date of the data.
- Player: recent form against season average and past seasons.
- Matchup: two teams side by side, with defense by position.
- Trends: any player or team across 10 seasons.

*Done when: the workbook is built and its contents match the published tables.*

## Stage 5. Review and launch

**5A. Independent review**
- One committee checks the numbers. Another tries to break the pipeline and checks privacy and licence wording.
- Fix the findings and retest.

**5B. Merge and first run**
- The owner merges the pull request. Scheduled runs work only after that. (Stages 1 to 3 merged 2026-12-25, ahead of the workbook. The first run passed.)
- Check the first run and the published files.

**5C. Owner's Excel test**
- The owner opens the workbook, runs Refresh All and reports the time and any message. The build environment has no Excel.
- The workbook counts as released only after this passes. Target: under two minutes.

**5D. Handoff**
- Watch the daily runs and update `HANDOFF.md`.

*Done when: seven daily runs in a row succeed without help.*

## Who does the work

| Work | Model tier | Effort |
|---|---|---|
| Lead: planning, decisions, integration | Top tier | High |
| Data and pipeline (Stage 2) | Top tier | High |
| Automation and Excel (Stages 3 and 4) | Top tier | Medium |
| Documents (Stage 1) | Mid tier | Low |
| Independent review (5A) | Top tier, not the builders | High |

## What to expect

- Updates are attempted daily. GitHub or the source can be late.
- Ten seasons means 2017-18 to 2026-27: nine finished seasons plus the current one so far.
- Positions are the source's labels, so defense by position is approximate.
- The licence covers SportsDataverse's compilation, not ESPN's own terms. This plan lowers the legal risk; it cannot remove it.
