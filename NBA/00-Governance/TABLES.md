# Table definitions

What the pipeline will publish, what each column means and which checks must pass. The code follows this file; change it here first.

Status: defined 2026-12-25.

## 1. Rules for every table

- Plain CSV files in `NBA/20-Projects/nba-pipeline/data/`: comma-separated, UTF-8, one header row. Once published, a file's address and column names do not change. New columns are added at the end.
- A blank means "does not apply or not known". A real zero is written as `0`.
- `season` is the year the season ends: 2027 means 2026-27. `season_label` spells it out.
- Dates are US Eastern (`YYYY-MM-DD`).
- Columns ending in `_pg` are per game played. Columns ending in `_pct` are fractions: 0.475 means 47.5%.
- Per-game figures, pace and ratings are rounded to 2 decimals, percentages and rates to 4.
- Percentages come from totals (all makes divided by all attempts), not from averaging each game's percentage.

**Season types**

| `season_type` | Games |
|---|---|
| `REG` | Regular season |
| `CUP` | The NBA Cup final only, from 2023-24. It does not count in regular-season statistics. Every other Cup game is `REG`. |
| `PLAYIN` | Play-in tournament |
| `POST` | Playoffs |

**Which games count.** Both teams must have a source team ID from 1 to 30, which leaves out All-Star games, and the game must be final. Games that are over without a result (postponed, cancelled, suspended or forfeited) are left out.

**Incomplete source data.** These rules always apply. Section 4 decides whether the update may be published with them.

| What the source has | What the pipeline does | `problem` |
|---|---|---|
| A final game whose score is tied, 0 or not a whole number, or a finished game with an unknown status | Leaves the game out of everything | `no final score` |
| A player row not marked did-not-play that has no player ID, or a player row with minutes that names a team that did not play in the game, repeats a player ID already listed in the game, or has a number that is not whole | Leaves the row out (of repeated rows, keeps the first) | `unusable player line` |
| A team row that names a team that did not play in the game, repeats a team already listed, or has a number that is not whole (points in the paint and the like included) | Leaves the row out (of repeated rows, keeps the first) | `unusable team line` |
| Player or team rows of a game between two NBA teams that is not in the schedule file at all | Leaves the game out of everything | `not in the schedule` |
| No players with minutes for one or both teams | Leaves out all player rows of the game. Team rows still count when both are there. | `no player statistics`, or `no statistics` when a team row is missing too |
| Players on both sides, but a team row missing | Adds up both teams' figures from their players. Points in the paint, on fast breaks and off turnovers stay blank. | `no team statistics` |
| Players on both sides, but a team row whose shooting (2 x FGM + 3PM + FTM) is not the final score, or with any blank statistic | The same | `incomplete team statistics` |
| Overtime in the schedule that does not fit the players' minutes: both teams' minutes give the same number of overtimes, (minutes - 240) / 25 rounded and never below 0, and the schedule has another number | Uses the number from the players' minutes | `not overtime`, `missing overtime` |
| Points in the paint, on fast breaks or off turnovers below 0 or above the team's score | Leaves that value blank | `impossible value` |

**Which players count in a game.** Those with minutes recorded and not marked did-not-play. The source rounds minutes, so a player with 0 minutes was on court only briefly and counts as a game played. There are two exceptions:

- In 2023-24, 0 minutes, no statistics and no reason given means the player did not play. The source left the did-not-play mark off about 130 such rows in that season only.
- `config/player_line_fixes.csv` lists single rows that are wrong in the source. `played` is `1` when the player did play and `0` when not, whatever the row says otherwise. A listed row with `1` still needs minutes.

The list comes from comparing every player's games in all 10 seasons with Basketball-Reference. After it, 78 of about 8,900 rows still differ in games played: by 22 for Lachlan Olbrich (section 4), and by one or two for the others, mostly because the source has no statistics for the game or says did-not-play for a player who was on court for seconds.

**Wrong dates.** `config/game_date_fixes.csv` lists the four games, all from February 2020, that the source dates a day late, with the right date. Months, last games and days of rest use that date. Every other game has the same date, teams and score as at Basketball-Reference.

**Players with two IDs.** The source gives some players a second ID: Isaiah Canaan, Corey Brewer and Daryl Macon in the same games, Wayne Selden and Trevon Scott in another season. `config/player_id_fixes.csv` lists each second ID and the ID it becomes. When the player already has a row in that game, the second-ID row is dropped. An ID listed as its own `player_id` is another person with the same name, and is left alone.

**Player names.** A player has one name in every table: the spelling in the player's latest game. The source changed some spellings between seasons, such as O.G. Anunoby to OG Anunoby.

**Current season.** It changes on the day the new season's first game is final. Until then the previous season stays current and the new season's files are not required.

**Position.** Each game uses the position the source listed for that game: `G`, `PG` and `SG` become `G`; `F`, `SF` and `PF` become `F`; `C` stays `C`. A row covering several games shows the position listed most often, or the more recent one in a tie. Any other label is left blank and counts in no position group.

**League rows.** A `LEAGUE` row is calculated from all teams' totals together, not by averaging the teams' averages. Its `games`, `box_games`, `wins` and `losses` are the sums over the teams, so each game counts twice.

## 2. The tables

| File | One row is | Seasons |
|---|---|---|
| `player_seasons.csv` | a player, season, season type and team | 10 |
| `player_months/player_months_<season>.csv` | the same, per calendar month | 10, one file each |
| `player_form.csv` | a player and a split, such as the last 10 games | Current |
| `team_seasons.csv` | a team, season and season type | 10 |
| `team_months.csv` | the same, per calendar month | 10 |
| `team_form.csv` | a team and a split | Current |
| `defense_by_position.csv` | a team, season, season type and opposing position | 10 |
| `upcoming_games.csv` | a scheduled game in the next 7 days | Current |
| `seasons.csv`, `teams.csv` | a season; a team | Lists for the workbook |
| `status.csv`, `sources.csv`, `known_gaps.csv` | the last update; a source file; a known source error | Data notes |

Game-by-game logs are not published here. The workbook loads one chosen season of them straight from SportsDataverse (section 2.8).

### 2.1 `player_seasons.csv` and `player_months`

| Columns | Meaning |
|---|---|
| `season`, `season_label`, `season_type` | See section 1 |
| `year_month`, `month` | Months files only: `2026-12` and `12` |
| `player_id`, `player`, `position` | Source ID, name, and group: `G`, `F` or `C` |
| `team_id`, `team` | Team, or `0` and `TOT` for a traded player's combined row |
| `is_total` | `1` on exactly one row per player, season, season type (and month): the `TOT` row for a traded player, otherwise the only row. Filter on `1` to count each player once. |
| `games`, `starts`, `minutes` | Games played, games started, total minutes |
| `min_pg`, `pts_pg`, `reb_pg`, `ast_pg`, `fg3m_pg`, `stl_pg`, `blk_pg`, `tov_pg` | Per game |
| `pra_pg`, `pr_pg`, `pa_pg`, `ra_pg`, `sb_pg` | Combinations: points + rebounds + assists, points + rebounds, points + assists, rebounds + assists, steals + blocks |
| `oreb_pg`, `dreb_pg`, `pf_pg`, `plus_minus_pg` | Per game |
| `fgm_pg`, `fga_pg`, `fg3a_pg`, `ftm_pg`, `fta_pg` | Shooting volume per game |
| `fg_pct`, `fg3_pct`, `ft_pct` | Shooting percentages. Blank when there were no attempts. |
| `efg_pct` | (FGM + 0.5 x 3PM) / FGA |
| `ts_pct` | True shooting: PTS / (2 x (FGA + 0.44 x FTA)) |
| `dd`, `td` | Games with a double-double, and with a triple-double, from points, rebounds, assists, steals and blocks. A triple-double also counts as a double-double. |
| `fp_<scoring>_pg` | Fantasy points per game, one column per scoring set, for example `fp_ESPN_Points_pg` |

### 2.2 `player_form.csv`

Key and team columns as above, plus `last_game_date`, `split`, `games`, `starts`, `minutes`, and the same per-game, percentage, `dd`, `td` and fantasy columns.

| `split` | Games counted |
|---|---|
| `SEASON` | All games this season, every season type. It therefore differs from the `REG` row in `player_seasons.csv` once a player has played in the Cup final, play-in or playoffs. Compare recent form with `SEASON`. |
| `LAST5`, `LAST10`, `LAST20` | Any season type. The player's own most recent games played. `games` is lower when there are not enough yet. |
| `HOME`, `AWAY` | Games at a neutral site count in neither |
| `REST0`, `REST1`, `REST2PLUS` | Full days off the team had before the game: none (back-to-back), one, or two and more. Counts every game that season, of any season type. The team's first game of the season counts in none. |

A split with no games has no row. `last_game_date` is the latest game overall, not in the split. `team` is the team of the player's latest game, so a traded player shows the new team after playing for it.

### 2.3 `team_seasons.csv` and `team_months.csv`

| Columns | Meaning |
|---|---|
| `season`, `season_label`, `season_type`, `team_id`, `team` | Plus `year_month` and `month` in the months file. `team_id` 0 and `LEAGUE` is the league average. |
| `games`, `wins`, `losses` | Final games, from the schedule |
| `box_games` | Games with team statistics, the number the averages divide by. Lower than `games` only for the known gaps. |
| `pts_pg`, `opp_pts_pg`, `margin_pg` | Points scored, allowed and the difference |
| `pace` | Estimated possessions per 48 minutes: all possessions divided by all minutes |
| `off_rtg`, `def_rtg`, `net_rtg` | Points scored and allowed per 100 possessions, and the difference |
| `reb_pg`, `oreb_pg`, `ast_pg`, `stl_pg`, `blk_pg`, `tov_pg`, `fg3m_pg`, `fg3a_pg`, `fta_pg` | Team statistics per game. `reb_pg` is offensive plus defensive rebounds. The source's own total is not used, because until early 2021 it includes team rebounds. |
| `fg_pct`, `fg3_pct`, `ft_pct`, `efg_pct`, `ts_pct` | Shooting |
| `tov_rate`, `oreb_rate`, `ft_rate` | Turnovers per possession; OREB / (OREB + opponent DREB); FTM / FGA |
| `paint_pts_pg`, `fastbreak_pts_pg`, `pts_off_tov_pg` | Blank for all of 2017-18. Otherwise averaged over the games that have the figure. |
| `opp_` + any of the statistics above, from `reb_pg` to `pts_off_tov_pg` | The same, for the team's opponents |

**Possessions** are estimated from the box score: FGA - OREB + TOV + 0.44 x FTA, averaged over both teams in each game. The same average is used for both teams' pace, ratings and turnover rates. Pace adjusts for overtime, from the number of periods in the schedule. Turnovers are the players' own, the only figure the source has for all 10 seasons, so `tov_pg` is about 0.7 below official figures. With this simple estimate, pace runs about 2 above Basketball-Reference and the ratings about 2 below. Compare these columns with each other, not with other sites.

### 2.4 `team_form.csv`

The team columns, statistics and `opp_` columns of 2.3, with the splits of 2.2 and `last_game_date`. There are no `LEAGUE` rows.

### 2.5 `defense_by_position.csv`

What a team's opponents produced, by the opposing player's position group.

| Columns | Meaning |
|---|---|
| `season`, `season_label`, `season_type`, `team_id`, `team`, `position` | `team` is the defending team. `LEAGUE` rows hold the average for each position. |
| `box_games` | Games with player statistics |
| `pts_pg`, `reb_pg`, `ast_pg`, `fg3m_pg`, `stl_pg`, `blk_pg`, `tov_pg`, `pra_pg` | Allowed per game to all players in the group together |
| `fg_pct`, `fg3_pct` | Shooting allowed |
| `fp_<scoring>_pg` | Fantasy points allowed per game |

A team has a row for all three groups, with zeros when no opponent played at that position. Position is the source's listing, not who guarded whom. In 2024-25 the source stopped listing point guard, shooting guard, small forward and power forward for most players, and moved some forwards to guard. Compare a team with the `LEAGUE` row of the same season, not with its own figure from another season.

### 2.6 `upcoming_games.csv`

| Columns | Meaning |
|---|---|
| `game_id`, `game_date`, `tipoff_et`, `season_type`, `neutral_site` | `tipoff_et` is 24-hour `HH:MM`, blank while the time is not set. `neutral_site` is 1 or 0. |
| `home_team_id`, `home_team`, `away_team_id`, `away_team` | |
| `home_wins`, `home_losses`, `away_wins`, `away_losses` | Regular-season record so far |
| `home_last10_wins`, `home_last10_games`, `home_last10_net_rtg`, and the same for `away_` | The last 10 games of any season type this season |
| `home_rest_days`, `away_rest_days` | Full days off since the team's previous game this season, counting games still to be played. 0 is a back-to-back. Blank before the first game. |

Covers the update date (US Eastern) and the six days after it. Empty when nothing is scheduled. Just before a new season it already lists the first games, with records of 0 and blank form.

### 2.7 Lists and data notes

| File | Columns |
|---|---|
| `seasons.csv` | `season`, `season_label`, `is_current`, `first_game_date`, `last_game_date`, `games`, `player_months_file`, `player_box_url` (the SportsDataverse file for that season) |
| `teams.csv` | `team_id`, `team`, `team_name` |
| `status.csv` | One row: `updated_utc`, `data_through`, `current_season`, `pipeline_version`, `checks_passed`, `known_gaps` |
| `sources.csv` | `season`, `kind`, `url`, `last_modified`, `bytes`, `sha256` |
| `known_gaps.csv` | `season`, `game_id`, `game_date`, `teams`, `problem`, `effect` |

In the workbook, `UpcomingGames` has two more columns: `game`, the label for the list on the Matchup sheet, and `game_order`, which counts up by date and time.

### 2.8 `GameLog`, only in the workbook

One row per player and game of the season picked on the Start sheet. The rules for which players count are those of section 1. Known source errors are not marked here, and the NBA Cup final shows as `REG`.

| Columns | Meaning |
|---|---|
| `season`, `season_type`, `game_date`, `game_id` | |
| `player_id`, `player`, `position`, `team_id`, `team` | The name and team as listed for that game |
| `home_away`, `opponent_id`, `opponent`, `result`, `team_score`, `opponent_score` | `result` is `W` or `L` |
| `starter`, `min`, `pts`, `reb`, `ast` and the other statistics | As in 2.1, for the one game. `starter`, `dd` and `td` are 1 or 0. |
| `game_order` | Counts up through the season. The Player sheet uses it to find the latest games. |
| `fp_<scoring>` | Fantasy points in the game |

## 3. Fantasy scoring

One file: `NBA/20-Projects/nba-pipeline/config/fantasy_scoring.csv`. Each row is a statistic. Each column after `meaning` is a scoring set, and its header becomes the column name in the tables.

- `ESPN_Points` is ESPN's default points-league scoring, checked 2026-12-25 against [ESPN's explanation](https://www.espn.com.au/fantasy/basketball/story/_/id/30296896/espn-fantasy-default-points-league-scoring-explained): PTS 1, 3PM 1, FGM 2, FGA -1, FTM 1, FTA -1, REB 1, AST 2, STL 4, BLK 4, TOV -2.
- To change a value, edit its cell. To add a league, add a column with its own name (letters, digits and underscores).
- Every update recalculates all 10 seasons, so a change applies to all of them. Capitals, spaces and empty rows or columns do not matter.

## 4. Checks

A failed check stops the update and keeps the last good files.

| Check | Passes when |
|---|---|
| Sources | Every season has its three files and all the columns used here, and the source has not gone back to an earlier season or date than the last update |
| No duplicates | One row per player ID and per player name for each team in each game, one per team per game, and one per key in each published table |
| One game a day | No team has two final games on one date |
| No missing games | Every final game has two team rows and players on both sides |
| Points add up | Each team's player points equal the final score, and so do its team statistics (2 x FGM + 3PM + FTM) |
| Values in range | Percentages from 0 to 1 (`efg_pct` and `ts_pct` up to 1.5), no negative counts, makes never above attempts, overtime that fits the players' minutes, and a known position for at least 99% of a season's player lines. Points in the paint, on fast breaks and off turnovers are each no more than the team's score. |
| No shrinking | No season has fewer games or box scores than at the last update, or over 1% fewer player lines. Each team also has at least as many games up to the date of the last update as it had then, so new games cannot hide lost ones. |
| Second method | Every row, recalculated by separately written code, matches |

An alert does not stop the update but asks someone to look: a new source error that was published, a game from two or more days ago without a result (`no result`, which can be added to the list too), no new game for more than 8 days between November 1 and June 10, no game left to play in the schedule between November 1 and April 5, a player of the current season whose name also has another ID (the alert gives the line for `player_id_fixes.csv`), or a next-season schedule that cannot be read yet.

**Known source errors.** The checks skip only the games listed in `config/known_source_errors.csv`, which is published as `known_gaps.csv` for the seasons covered. When a listed error is no longer in the source, the update continues and says so. New errors in one or two games of a date are published, with the effect `New, not reviewed yet` in `known_gaps.csv` and an alert, until someone adds them to the list. New errors in three or more games of a date, or in more than ten games together, stop the update. The list, counted twice independently on files of 2026-12-24:

- `no statistics`: Brooklyn at Boston on 2017-12-31, and the 6 play-in games of 2021. Only the final score is known.
- `no player statistics`: New York at Orlando on 2018-11-18.
- `points mismatch`: 8 team-games where player points differ from the final score by 2 to 9: Philadelphia on 2020-12-29, where Mike Scott's line is missing, and 7 Chicago games in 2025-26. The published figures use the source's player statistics as they are.
- `unusable player line`: 22 Chicago games in 2025-26 with a line that has no player ID, minutes or statistics. It is Lachlan Olbrich's. **His 2025-26 averages therefore cover 15 of the 37 games he played** and are too high.
- `not overtime`: Sacramento at Golden State on 2020-02-25, which the source marks as overtime although the players' minutes add up to a normal game. It is treated as a normal game.
- `impossible value`: Atlanta on 2026-02-20, with 200 points off turnovers in a 97-point game. The value is left blank.
- `incomplete team statistics`: New Orleans at Portland on 2024-10-25, where the team statistics stop before the end of the game. Both teams' figures are added up from their players instead, and points in the paint, on fast breaks and off turnovers are left blank.

## 5. Source files

From the [SportsDataverse releases](https://github.com/sportsdataverse/sportsdataverse-data/releases), one file per season:

| Release | File | Used for |
|---|---|---|
| `espn_nba_player_boxscores` | `player_box_<season>.csv` | Player statistics |
| `espn_nba_team_boxscores` | `team_box_<season>.csv` | Team statistics |
| `espn_nba_schedules` | `nba_schedule_<season>.csv` | Final scores, season types, dates, overtime, upcoming games |
