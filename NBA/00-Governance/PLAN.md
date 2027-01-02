# NBA plan

Approved by the owner: Stages 1 to 5 on 2026-12-25 and 26, Stages 6 to 8 on 2026-12-26. Stages 6 and 7 were built without a stop in between and tested by the owner once. The owner asked for Stage 8 on 2026-12-26 and for Stage 9 on 2026-12-28, after seeing pictures of each change; the draft sheet moved to Stage 10, and the owner brought it forward on 2026-12-31. Refer to any item by number and letter, for example 6B.

**Goal:** NBA statistics refreshed daily by GitHub Actions and loaded into Excel with Refresh All, for player, team, player props, fantasy league and 10-season trend analysis.

**Not included:** gambling content, predictions, injury reports, live scores, personal details, NBA.com data, anything that runs on the owner's computer.

| Stage | Result | Status |
|---|---|---|
| 1 to 4 | Data files, daily update, workbook 1.000.00 | Done |
| 5 | Review and launch | Done |
| 6 | Easier to read, better Matchup and Trends | Done |
| 7 | New Props and Fantasy sheets: workbook 1.001.00 holds 6 and 7 | Done, passed the owner's Excel test on 2026-12-26 |
| 8 | New Matchup Props sheet: workbook 1.002.03 | Done. 1.002.00 listed wrong players in Excel, 1.002.01 the right ones, 1.002.02 and 1.002.03 are easier to read |
| 9 | Six ideas from the NFL project and the owner: workbook 1.003.00. Then five extras and the Tonight sheet: workbook 1.004.00. Then the Milestones sheet: workbook 1.005.00. Then Tonight Milestones: workbook 1.006.00 | 9A to 9E done: 1.005.00 passed the owner's Excel test on 2026-12-30. 9F is built and reviewed, the owner has not reported on it |
| 10 | Five Draft sheets: workbook 1.007.00. Names on Fantasy can be moved: workbook 1.007.01. Then the new season in October 2027 | 10A done: Draft passed the owner's Excel test on 2026-12-31. 10B waits for the owner's Excel test |

## Stage 1. Foundation: done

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

## Stage 2. Data pipeline (Python): done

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
- Block publishing on duplicates, or on any missing game, blank game or points mismatch that is not in a list of known source errors (`TABLES.md` section 4). Show these gaps in the data notes.
- New errors in one or two games of a date are published, marked in the data notes and raised as an alert. Three or more on a date, or more than ten in total, stop the update. (Decided by the owner on 2026-12-25.)
- Recalculate the results by a second, independently written method and compare every row.

*Done when: all 10 seasons build and every check passes.*

## Stage 3. Daily automation (GitHub Actions): done

**3A. Daily run**
- October to June: every day. July: Monday, Wednesday and Friday. August and September: Sunday. (Decided by the owner on 2026-12-27.)
- Start every hour from 7:47 to 11:47 am and once at 4:47 pm US Eastern, an hour later in daylight saving time. (Decided by the owner on 2026-12-30: GitHub delayed or skipped the three starts there were before.) A start that finds nothing new at the source stops within seconds.
- On trial: a clock that looks for new games every half hour and starts the update (`nba-clock.yml`). (Chosen by the owner on 2027-01-01, because the hourly starts came in the afternoon too.) Keep it if new games are published by 8:30 am US Eastern on at least 12 of 14 mornings. Otherwise remove it and offer the owner a timer in their Google account.
- Publish only when there is new data and all checks pass; otherwise keep the last good files.

**3B. Alerts and upkeep**
- Open a GitHub issue when a run fails, a game stays without a result for two days, or no new game arrives for more than eight days in season. `TABLES.md` section 4 has the full list.
- Make an empty commit if the repository is quiet for three weeks, so GitHub does not switch the schedule off.

**3C. Tests on every change**
- Run the tests on each pull request, without permission to publish.
- Run five rule-based tools over the NBA code on each pull request, without AI. They report and block nothing (`nba-checks.yml`). (Decided by the owner on 2026-12-31.)

*Done when: the tests pass on the pull request. The first live run is checked in 5B.*

## Stage 4. Excel workbook: done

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

**5A. Independent review: done**
- One committee recalculated the numbers and compared them with Basketball-Reference. Another tried to break the pipeline and checked privacy and licence wording. No critical finding.
- The findings are fixed: 16 wrong game appearances, 4 wrong dates, a player with missing games now listed as a known gap, new alerts for games missing from the schedule and players with two IDs, and licence wording. The two that concern the workbook are in 6D and 7A.

**5B. Merge**
- The owner merges the pull request. That starts an update, which publishes the corrected files.

**5C. Owner's Excel test: passed on 2026-12-26**
- 1.000.00 opens, Refresh All takes about 15 seconds, and a missing season is a gap in the chart.

**5D. Watch the daily runs**
- *Done when: seven daily runs in a row succeed without help, at least one of them with new data.*
- Done: every run from 2026-12-25 to 2026-12-29 succeeded, several of them started by the schedule and with new games. On 2026-12-29 a start that found nothing new stopped after two seconds.

## Stage 6. Readable workbook: done

Uses the data that is already published. All sheets stay.

**6A. Colors**
- Red tabs for the sheets that are not meant to be edited; blue for Player, Matchup and Trends; navy for Start, which has two settings.
- Blue bands on every other row, thin lines between rows, and a darker line and tint where a new player or team starts. They adjust when a sheet is sorted or filtered.

**6B. Matchup: who has the edge**
- One line per statistic with both teams' figures and ranks, and a bar towards the better team that shows by how many places. A summary on top counts the edges and names the biggest.
- The full figures move below, so nothing is lost.

**6C. Trends, first half**
- A second statistic in the chart, a comparison line (NBA average or the average of the position), and a choice of seasons.

**6D. Corrections from the review**
- The game log follows the corrected rule for who played. The Start sheet names the source files and says that the data was modified.

**6E. Review**
- Independent review. The workbook is not delivered yet. *Done when: every number matches its separate calculation and the review has no open finding.*

## Stage 7. Props and Fantasy (workbook 1.001.00): done

**7A. New data files**
- `player_games`: every player's statistics per game, one file per season.
- `schedule`: every game of the season. `fantasy_players`: every player's current team, position, form, averages and games missed in a row.
- The same checks and second calculation as for the other tables. The workbook's game log then reads these files instead of the source's, so the rules and scoring live in one place.

**7B. Props sheet (new)**
- A sheet of its own: Matchup is about two teams, and the owner asked for it to be less crowded.
- Top: up to 12 players, each with a statistic and a number. It shows how often the player reached the number this season, in the last 10 games and against this opponent, and what the opponent allows.
- Below: one of them in detail. This season, home and away, against the opponent this season and in past seasons, at home and away, past seasons, and the NBA average of the position, plus the last 20 games as bars.
- Small samples are marked: "3 of 4" instead of 75%.

**7C. Fantasy sheet (new)**
- Built at the same time as 7B, by another team.
- The owner enters the roster once. Scoring values and lineup slots are cells to edit, set to ESPN's standard points league.
- This week by day: who plays, how many can be used, and games lost because the slots are full.
- Whom to drop: each player's score compared with their own season, last season, position and the league, games missed in a row, and the points the roster would lose.
- Best players to add: ranked by the points they add in lineup slots that would stay empty. This rewards players whose teams play on other days than the roster's.
- Rosters stay in the owner's file and are never committed.

**7D. Trends, second half**
- Game by game, with a rolling average, and filters: regular season or playoffs, home or away, opponent, started, won or lost.

**7E. Join, review and test: passed on 2026-12-26**
- One workbook, independent review, then the owner's Excel test of Stages 6 and 7 together. Refresh All takes under a minute.
- *Done when: the owner can read the sheets at a glance and Refresh All works.*

## Stage 8. Matchup Props (workbook 1.002.03)

All other sheets stay as they are. The owner chose by form: all three views, positions as the source lists them (guard, forward, center), team and league averages of the same position, and a cell for 3, 5 or 9 past seasons.

**8A. New data file**
- `player_history`: every current player's totals this season and over the past 3, 5 and 9 seasons, for all games, at home, away and against each opponent.
- The same checks and second calculation as for the other tables. The sheet looks up a row instead of counting 100,000 games.

**8B. Matchup Props sheet (new)**
- Pick a game; everyone on both teams is listed by position, the two teams next to each other.
- Eight averages: this season, the team's and the NBA's at the position, past seasons, past home, past away, and against this opponent this season and in the past.
- View 1: every prop in columns, one average at a time. View 2: one prop, all averages in columns. View 3: two players head to head. Each has a chart at its right.

**8C. Review and test**
- Independent review of numbers and of Excel safety, then the owner's Excel test. The owner decides which views stay: all three.
- *Done when: the owner can compare both teams' players at a glance and Refresh All works.*

## Stage 9. Six ideas, five extras, Tonight and Milestones (workbooks 1.003.00 to 1.006.00)

All sheets stay. The owner saw each of the six as a picture, before and after, and approved them on 2026-12-28.

**9A. New data**
- `team_games`: one row per team and game over 10 seasons, for the past meetings.
- `defense_by_position` gets shots, free throws, fouls, both kinds of rebounds, double-doubles and triple-doubles, to calculate fantasy points allowed with the owner's own points.
- The same checks and second calculation as for the other tables. Merged first, so that the data is there when the owner tests the workbook.

**9B. The six ideas**
1. League scoring everywhere: "Fantasy scoring" on Start (since 1.004.00 "Points that count" on Fantasy) offers ESPN's points (the default) and "My own points", the ones typed on Fantasy. The choice counts on every sheet at once. After typing other points, Refresh All brings them to the other sheets. The points stay in the owner's file.
2. Past meetings on Matchup: the record of the two teams since 2017-18 and their last 10 games.
3. Few-games warning on Player: under 5 games a row is grey, without arrows.
4. Data status on Start: up to date, or how many finished games are missing.
5. Dictionary: a red sheet that explains every column of the data sheets.
6. Efficiency (EFF: points + rebounds + assists + steals + blocks - missed shots - missed free throws - turnovers) on Player, Trends, Props and Fantasy, and season totals of fantasy points on Player.
- Independent review, then the owner's Excel test. *Done when: every number matches its separate calculation and Refresh All works in the owner's Excel.*

**9C. Five extras: workbook 1.004.00**
1. Matchup Props: fantasy points, true shooting % and EFF, for this season and the past ones. Needs shots, free throws and fouls in `player_history`.
2. Trends: teams game by game, as players have it. Uses `team_games`, with a few more columns.
3. Props: grey also for the home or away average when it rests on few games. Today only the season's games count.
4. "Games through" with the date on every analysis sheet, so nobody has to go back to Start.
5. Dictionary: also the short names on the sheets, such as P+R+A, TS%, EFF and net rating.
- The new columns come first, in pipeline 1.5.0. The owner merges them before the workbook, so that the data is there.
- From the owner's test of 1.003.00: names pasted from a web page are found even with invisible characters or accents, and the choice of "My own points" moves from Start to Fantasy, above the points.

**9D. Tonight sheet: workbook 1.004.00**
- Every player who plays on a day, with averages, form and what the opponent allows to the position. Yellow cells for day, game, position, statistic to sort by and smallest minutes.
- Two layouts with a switch: one list, or game by game. The owner chose both from pictures on 2026-12-30.
- Independent review of 9C and 9D, then the owner's Excel test. *Done when: every number matches its separate calculation, Refresh All works in the owner's Excel, and it does not take much longer than with 1.003.00 (1 to 2 minutes).*

**9E. Milestones sheet: workbook 1.005.00**
- The owner asked on 2026-12-30 for an NBA version of the tab "Player Milestones" of the NFL workbook, on a sheet of its own.
- The 8 main players of both teams of a game, and 13 statistics. For each, ten steps such as 20+ with how often the player reached them. Green: the step of the chosen average. Dashed: the next lower step that the player reached more often, and in at least 60% of the games.
- Yellow cells: game, which average counts (for all or for one row), how far back games against the opponent go, the size of the steps for points, and another player instead of a main one.
- Tonight, game by game: the heading of each team stands out from the rows, as the owner asked after the first test.
- Independent review, then the owner's Excel test. *Done when: every number matches its separate calculation and Refresh All works in the owner's Excel.*

**9F. Tonight Milestones sheet: workbook 1.006.00**
- The owner asked on 2026-12-30 for a sheet like Tonight with the steps of Milestones to the right of the table, one line per player, without the summary. They approved it from pictures drawn with real data.
- Two more yellow cells: "Steps for" (the same statistic as "Sort by" until another one is picked) and "Highlight by" (the average that counts).
- Tonight and this sheet use the same code, so a later change reaches both. Each has its own yellow cells.
- Independent review, then the owner's Excel test. *Done when: the left part equals Tonight, every step matches its separate calculation, and Refresh All works in the owner's Excel.*

## Stage 10. Draft and new season

**10A. Draft sheets: workbook 1.007.00**
- The owner asked on 2026-12-31 for a tab for the live draft that shows whom to draft from NBA teams they don't have yet. They saw pictures of five sheets and wanted all of them, each on its own tab, to delete what they don't use.
- Draft: yellow cells for my picks and for the players others took, a last name is enough. Two lists of the best players left: any team, and only teams I don't have. Also whose turn it is, who is not shown and why, and the positions still to fill.
- Draft Teams, Draft Positions, Draft History (four seasons) and Draft Nights read the names from Draft. Each of the four can be deleted without harm to the others.
- Ranked by fantasy points per game this season, last season or expected, or with missed games as 0. Before a season has enough games, last season counts.
- Calculated for the schedule of 2026-27, 10 places in the lineup and everybody healthy: one pair of teammates costs about 2 games a season, two groups of three about 13. So a teammate who is about 1 point per game better is worth it.
- Independent review, then the owner's Excel test. *Done when: every list and mark matches its separate calculation, a name shows its effect at once, and Refresh All works in the owner's Excel.*

**10B. Fantasy, moving names: workbook 1.007.01**
- Asked for by the owner on 2027-01-01. Names that were dragged, or cut and pasted, broke the formulas of the sheet, as Excel then changes them. Now they read every yellow cell in a way that avoids this, as Draft does. The sheet looks the same.
- *Done when: no formula changes when a yellow cell is moved, every number matches its separate calculation, and the owner has moved names in Excel.*

**10C. New season**
- Watch the change to 2027-28 in October, and the Draft sheets before the first game.

**Later, if the owner asks**
- Positions as ESPN's fantasy game has them, several per player. The source has one of guard, forward and center. This needs a new source. On 2026-12-31 the owner chose to keep one position.
- Category leagues.

## Who does the work

| Work | Model tier | Effort |
|---|---|---|
| Lead: planning, decisions, integration | Top tier | High |
| Data and pipeline (Stage 2) | Top tier | High |
| New data files (7A, 8A, 9A) | Top tier | High |
| Automation and Excel (Stages 3, 4, 6, 7B to 7D, 8B, 9B, 9C and 10) | Top tier | Medium |
| Documents | Mid tier | Low |
| Independent review (5A, 6E, 7E, 8C, 9B) | Top tier, not the builders | High |

## What to expect

- Updates are attempted daily. GitHub or the source can be late.
- Ten seasons means 2017-18 to 2026-27: nine finished seasons plus the current one so far.
- Positions are the source's labels, so defense by position is approximate.
- How a player did against an opponent says little about the next game: over nine seasons the link is close to zero. The sheets show it, with the number of games.
- The source has no injury reports. Games missed in a row stand in for them.
- The licence covers SportsDataverse's compilation, not ESPN's own terms. This plan lowers the legal risk; it cannot remove it.
