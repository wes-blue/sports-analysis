# NFL/04-data: the published NFL data

Scored NFL fantasy-football data, written by the pipeline in [`../03-pipeline/`](../03-pipeline/README.md) and committed by its GitHub Actions workflows. Every column of every file is defined in [`../CONTRACTS.md`](../CONTRACTS.md) §5.

**Never edit these files by hand,** and do not open and save them in Excel, which changes the bytes when it saves. Each file's fingerprint (SHA-256) is recorded in `manifest.csv`, and the pipeline's checks fail when a published file no longer matches it. To change the scoring, edit [`../02-config/`](../02-config/README.md) instead.

## Read it from anywhere

Every file here is public. On the `main` branch it is served at

```
https://raw.githubusercontent.com/wes-blue/sports-analysis/main/NFL/04-data/<path>
```

where `<path>` is the file's path inside this folder, for example `scored/scored_2025.csv` or `checks/gates.csv`. Any tool that reads a CSV file from a web address can use it.

Want every season in one file, with the scores already joined to the statistics? The workbook's two main tables are published as release downloads, not in this folder: `NFL-PlayerGames.csv` and `NFL-SeasonTotals.csv`, at `https://github.com/wes-blue/sports-analysis/releases/download/nfl-workbook/<name>`. See [`../05-excel/README.md`](../05-excel/README.md).

## What each file is

| File | What it holds | Contract |
|---|---|---|
| `player_week/player_week_<season>.csv` | The scoring-ready table: one row per player-game plus one row per team defense and special teams (D/ST) game, with every statistic the scoring rules use | §5.1 |
| `scored/scored_<season>.csv` | The pipeline's fantasy points, one `FF_<League>` column per active league, same rows as `player_week` | §5.2 |
| `long_td/long_td_<season>.csv` | Touchdowns of 40+ and 50+ yards per player-game, from play-by-play | §5.3 |
| `matchup/team_games.csv` | Every team's games: where they were played, the final score, and the fantasy points the team scored and allowed by position | §5.6 |
| `matchup/team_season.csv` | Each team's regular-season averages per game, scored and allowed by position, with its rank among all teams, plus one league-average row per season | §5.6 |
| `matchup/top_players_vs_opp.csv` | Top 5 only: the five highest scorers of each team against each opponent at each position, with their games, total and average | §5.6 |
| `matchup/upcoming.csv` | The next games: those without a final score in the current week and the week after it, with date, US Eastern kickoff time and teams | §5.6 |
| `workbook/player_games.csv.gz` | Every player's and team defense's games in one compressed file, with the statistics the scoring rules use and the published points | §5.7 |
| `workbook/games.csv` | The schedule, upcoming games included: teams, scores, rest days, spread, total and roof | §5.7 |
| `workbook/about.csv` | One row: the newest week in those two files, when they last changed, and how many rows they have | §5.7 |
| `seasons.csv` | Rows per season and season type, and whether the season is complete or in progress | §5.4 |
| `status.csv` | The last publish: when (`generated_utc`), what it covers (`latest_season`, `latest_week`), versions and gate counts | §5.4 |
| `run_log.csv` | One row per publish, newest last | §5.4 |
| `sources.csv` | Every nflverse file used, with its address, last-modified time, size and SHA-256 | §5.4 |
| `manifest.csv` | Every published file with its rows, columns and SHA-256 | §5.4 |
| `dictionary.csv` | What each statistic column means and where it comes from | §5.4 |
| `config/*.csv` | Copies of the scoring configuration used for the run | §5.4 |
| `checks/*.csv` | The results of the pipeline's checks: gates, reconciliation with nflverse's own points, row counts, golden sample, ESPN comparison, back-corrections, and the checks of the matchup files (`matchup_gates.csv`) and of the workbook files (`workbook_gates.csv`) | §5.5 |

Blank means "not applicable or not yet known"; a real zero is written as `0`. Rows in the season files (`player_week`, `scored`, `long_td`) are sorted by season, week, season type and player; the matchup files have their own order, given in the contract.

### Before you use the matchup files

Prefer to look at two teams side by side instead of reading the files? The `Compare` sheet of the Excel refresh workbook does that with these four files: see ["Compare two teams"](../05-excel/README.md#compare-two-teams).

The fantasy points in these files use the `ESPN_League` scoring and count only quarterbacks (QB), running backs (RB), wide receivers (WR), tight ends (TE), kickers (K) and team defense and special teams (D/ST). Columns that start with `ff_` are points a team scored; columns that start with `ffa_` are points it allowed. Except for `upcoming`, the files cover the seasons published here.

**`ESPN_League` is one fantasy league's own scoring, not ESPN's standard scoring.** For example, every rushing or receiving first down scores 1 point, and a team defense scores 1 point for every tackle and for every kick or punt return yard, so a D/ST often has more than 100 points in one game. All the rules are in `config/scoring_weights.csv` and `config/bonus_rules.csv`. For a player's points under standard, half-PPR or PPR scoring, use the `scored/` files; those three give no points for kicking or team defense.

1. Every game has two rows in `team_games`, one per team, so a sum over all rows counts each game twice.
2. `team_season` has a `LEAGUE` row for each season. Leave it out before you add up or average the teams. This table covers the regular season only; the other tables include the playoffs.
3. Rank 1 means the highest number. For points **allowed**, rank 1 is therefore the defense that gives up the **most**.
4. `top_players_vs_opp` holds the top 5 per position only, often from a single game. Do not add it up, and do not use it to look up any player.
5. To find the players of a team's game, match on `season`, `week` and `team`. The player files have no game id.
6. D/ST is on average more than half of `ff_total`. Use `ff_off` to compare offenses.
7. From 2025 the NFL's new kickoff rule raised D/ST points by about half, because this scoring counts return yards. Do not compare `ff_dst`, `ffa_dst`, `ff_total` or `ffa_total`, or their averages in `team_season`, between seasons before 2025 and seasons from 2025 on.
8. Players count under the position nflverse lists for them today. A two-way player listed as a defender is not counted.
9. Dates and times in `upcoming` are as nflverse listed them when the data was last published. Games the league has not scheduled yet, usually those of the last regular-season week, show a placeholder. A listed game may already have been played. Between playoff rounds, and after the Super Bowl, the list can be empty until the next games are known and published.

## When it changes

The workflows publish here only when every blocking check passes, so a failed run leaves the last good data in place. `status.csv` says when the data was last published. For about five minutes after a publish, the web addresses above can still serve the previous copy, and not every file switches at the same moment. [`../03-pipeline/AUTOMATION.md`](../03-pipeline/AUTOMATION.md) explains the schedule and what to do when an update is missing.

## Licence and attribution

This data is derived from [nflverse](https://github.com/nflverse/nflverse-data) data, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The league scores, the long-touchdown counts, the D/ST rows and the totals, averages and rankings in the matchup files are this repository's own calculations. [`../../DATA-LICENSE.md`](../../DATA-LICENSE.md) gives the full attribution and lists what was changed.

This README is written by hand. The pipeline does not write it, and `manifest.csv` does not list it.
