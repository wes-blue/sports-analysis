# Table definitions

What the pipeline will publish, what each column means and which checks must pass. The code follows this file; change it here first.

Status: defined 2026-12-25.

## 1. Rules for every table

- Plain CSV files in `NBA/20-Projects/nba-pipeline/data/`: comma-separated, UTF-8, one header row. Once published, a file's address and column names do not change. New columns are added at the end, in `player_history.csv` at the end of each of its four parts, so read columns by name.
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
| `team_games.csv` | a team and a final game | 10 |
| `defense_by_position.csv` | a team, season, season type and opposing position | 10 |
| `player_games/player_games_<season>.csv` | a player and a game played | 10, one file each |
| `upcoming_games.csv` | a scheduled game in the next 7 days | Current |
| `schedule.csv` | a game, played or not | Current |
| `fantasy_players.csv` | a player on a roster | Current |
| `player_history.csv` | a player and a split, such as one opponent | This season and the past 3, 5 and 9 |
| `seasons.csv`, `teams.csv` | a season; a team | Lists for the workbook |
| `status.csv`, `sources.csv`, `known_gaps.csv` | the last update; a source file; a known source error | Data notes |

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
| `oreb_pg`, `dreb_pg`, `pf_pg`, `fgm_pg`, `fga_pg`, `fg3a_pg`, `ftm_pg`, `fta_pg` | Allowed per game, like the columns above |
| `dd`, `td` | Double-doubles and triple-doubles of the group's players in all `box_games` together, not per game |

With the last ten columns, fantasy points allowed can be calculated with any scoring.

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

The workbook leaves out the games of earlier days whenever it refreshes, so the next game is never one of yesterday.

When the source has no new files for days, as around the All-Star game, the file may hold only the next 5 days.

### 2.7 Lists and data notes

| File | Columns |
|---|---|
| `seasons.csv` | `season`, `season_label`, `is_current`, `first_game_date`, `last_game_date`, `games`, `player_months_file`, `player_box_url` (the SportsDataverse file for that season) |
| `teams.csv` | `team_id`, `team`, `team_name` |
| `status.csv` | One row: `updated_utc`, `data_through`, `current_season`, `pipeline_version`, `checks_passed`, `known_gaps` |
| `sources.csv` | `season`, `kind`, `url`, `last_modified`, `bytes`, `sha256` |
| `known_gaps.csv` | `season`, `game_id`, `game_date`, `teams`, `problem`, `effect` |

In the workbook, `UpcomingGames` has two more columns: `game`, the label for the list on the Matchup sheet, and `game_order`, which counts up by date and time.

### 2.8 `player_games/player_games_<season>.csv`

One row per player and game played, one file per season. Sorted by date, game, team ID and player ID, so that a new day adds lines at the end. A finished season's file changes only when a name, a scoring value or a correction does.

| Columns | Meaning |
|---|---|
| `season`, `season_type`, `game_id`, `game_date` | |
| `game_no` | The player's first game of the season is 1. All season types count, in order of date. |
| `player_id`, `player`, `position` | The name as in every table (section 1), and the position listed for that game |
| `team_id`, `team`, `home_away`, `opponent_id`, `opponent` | `home_away` is `HOME`, `AWAY` or, on a neutral court, `NEUTRAL` |
| `team_score`, `opponent_score` | |
| `starter` | 1 or 0 |
| `min`, `pts`, `reb`, `ast`, `fg3m`, `stl`, `blk`, `tov`, `oreb`, `dreb`, `pf`, `plus_minus`, `fgm`, `fga`, `fg3a`, `ftm`, `fta` | As in 2.1, for the one game |
| `fp_<scoring>` | Fantasy points in the game |

The rows are exactly the ones that the averages of 2.1 are made of. Games with known source errors are included as they are counted there.

### 2.9 `schedule.csv`

Every game of the current season between two NBA teams, played or not, sorted by date, tip-off (games without a time first) and game. Before a new season's first game, the file holds the new season, as `upcoming_games.csv` does. Games over without a result are left out.

`season`, `season_type`, `game_id`, `game_date`, `tipoff_et`, `neutral_site`, `home_team_id`, `home_team`, `away_team_id`, `away_team`, `final` (1 or 0), `home_score`, `away_score` (blank until final)

### 2.10 `fantasy_players.csv`

One row per player who is on a team's roster or has played this season, sorted by player ID. It feeds the Fantasy sheet, which applies the owner's own scoring values. Until a new season's first game is final, the figures stay those of the finished season, and only the rosters move on.

| Columns | Meaning |
|---|---|
| `season`, `player_id`, `player`, `position` | The position listed most often this season (section 1). Without a game this season, the roster's. |
| `team_id`, `team` | The team whose roster lists the player now. Blank: on no roster. |
| `games`, `last_game_date` | Regular-season games this season, and the date of the last one |
| `missed` | Games in a row that the player's team has played without the player: its final regular-season games after the date of the player's last regular-season game, or all of them when the player has not played. Games without player statistics do not count. Blank without a team, and while `schedule.csv` holds the coming season. |
| `last_season_games` | Regular-season games last season |
| `mix_min`, `mix_pts`, `mix_reb`, `mix_ast`, `mix_fg3m`, `mix_stl`, `mix_blk`, `mix_tov`, `mix_oreb`, `mix_dreb`, `mix_pf`, `mix_fgm`, `mix_fga`, `mix_fg3a`, `mix_ftm`, `mix_fta`, `mix_dd`, `mix_td` | What to expect in a game that the player plays, rounded to 3 decimals. It knows nothing of injuries: look at `missed`. |

**The mix** is 70% season average and 30% average of the last 10 games, regular season only. The last 10 games are of this season only. In the season average, last season counts as 10 more games, at last season's average, if the player had at least 10 games in it. Without a game this season, the mix is last season's average. Without enough games in either, it is blank. Over nine seasons this mix came closer to the next four weeks than the season average or the last 10 games alone (average error 4.5 fantasy points, against 4.8 and 5.2).

**Rosters** come from the source's roster file: the coming season's while `schedule.csv` holds that season, otherwise the current season's. A file counts only when it lists 10 to 25 players for each of the 30 teams, and when at least half of its players who have played this season are on the team of their latest game (before anyone has played, only the first rule applies). IDs are read as numbers (`123.0` is 123), rows without a player ID or an NBA team are left out, and of repeated players the first row counts. When the coming season's file does not count, the current season's is used. When that does not count either, the table has only the players with a game this season, with the team of their latest game, until the file is back.

### 2.11 `player_history.csv`

Totals of every player of `fantasy_players.csv`, for the Matchup Props sheet: this season, and the seasons before it. An average is a total divided by the games beside it. Shooting percentages, fantasy points and `eff` (section 2.14) follow from the totals too.

| Columns | Meaning |
|---|---|
| `season` | The current season, as in `fantasy_players.csv` |
| `player_id`, `player` | |
| `split` | `ALL`: every game. `HOME`, `AWAY`: a game at a neutral site counts in neither. A team abbreviation: games against that team, wherever played. Teams are matched by their ID and carry the abbreviation of `teams.csv`. |
| `now_games`, `now_min`, `now_pts`, `now_reb`, `now_ast`, `now_fg3m`, `now_stl`, `now_blk`, `now_tov` | Games played this season, and the player's totals in them |
| `now_oreb`, `now_pf`, `now_fgm`, `now_fga`, `now_fg3a`, `now_ftm`, `now_fta` | More totals. Defensive rebounds are `now_reb` minus `now_oreb`. |
| `now_dd`, `now_td` | Games with a double-double, and with a triple-double, as in 2.1 |
| The same with `past3_`, `past5_` and `past9_` | The 3, 5 and 9 seasons before this one, together. This season is not in them. The columns stand in this order in each of the four parts. |

All season types count, for any team the player was on. The games are those of 2.8, so a game without player statistics does not count. A row exists when the player has at least one such game this season or in the past 9 seasons; a part without games holds zeros, and a player without any game has no row. Until a new season's first game is final, "this season" is the finished one, as in 2.10. Sorted by player ID, then `ALL`, `HOME`, `AWAY`, then the teams by abbreviation.

In the workbook, `PlayerHistory` has one more column, `key`: the player ID and the split in one text, such as `1966|HOME`, so that one look-up finds a row.

### 2.12 `team_games.csv`

One row per team and final game of all 10 seasons, so each game has two rows. Sorted by date, game and team ID, the oldest first, so that a new day adds lines at the end. It feeds the past meetings on the Matchup sheet and, from workbook 1.004.00 on, the teams' single games on Trends.

| Columns | Meaning |
|---|---|
| `season`, `season_type`, `game_id`, `game_date`, `team_id`, `team`, `home_away`, `opponent_id`, `opponent`, `team_score`, `opponent_score` | As in 2.8 |
| `minutes` | Length of the game: 48, and 5 more for each overtime |
| `reb`, `ast`, `fg3m`, `stl`, `blk`, `tov`, `oreb`, `dreb`, `fgm`, `fga`, `fg3a`, `ftm`, `fta` | The team's own totals. `reb` is `oreb` plus `dreb`. |
| `paint_pts`, `fastbreak_pts`, `pts_off_tov` | Points in the paint, on fast breaks and off turnovers |

The opponent's totals are in the other row of the game. With both rows, the formulas of 2.3 give every statistic of `team_seasons.csv` for one game. For several games, add up first and divide last: possessions are FGA - OREB + TOV + 0.44 x FTA, averaged over the two teams, and pace is 48 x possessions / `minutes`.

All totals are blank, `minutes` too, in a game without team statistics (section 4): the ones that `games` counts and `box_games` does not. The last three columns are also blank for all of 2017-18, and in later games where the source has no value or an impossible one, sometimes for one team only.

The games are those counted in `games`, `wins` and `losses` of `team_seasons.csv`. They come from the schedule, so games without player statistics are included. To find a team's games, match `team_id`, because an abbreviation can change between seasons. None has in the 10 seasons up to 2026-27.

In the workbook, `TeamGames` has two more columns: `result`, `W` or `L`, and `game_order`, which counts up by date over all rows.

### 2.13 `GameLog` and `PlayerGames`, only in the workbook

Both are read from the files of 2.8. `GameLog` holds every player of the season picked on the Start sheet. `PlayerGames` holds the players of `fantasy_players.csv` over the last seasons, as many as the Start sheet says. In `GameLog` the newest game comes first. In `PlayerGames` the games of a player stand together, the newest first: the Milestones sheet counts on it.

| Columns | Meaning |
|---|---|
| The columns of 2.8 | `GameLog` leaves out `game_no`. `PlayerGames` leaves out the IDs of games and teams, position, scores, offensive and defensive rebounds and fouls. |
| `result` | `W` or `L` |
| `pra`, `pr`, `pa`, `ra`, `sb`, `eff`, the percentages, `dd`, `td` | As in 2.1 and 2.14, for the one game. `dd` and `td` are 1 or 0. `PlayerGames` leaves out the percentages, `dd` and `td`. |
| `game_order` | Counts up by date over all rows. The sheets use it to find the latest games. |

### 2.14 My own points and efficiency, only in the workbook

`PlayerSeasons`, `PlayerMonths`, `PlayerForm` and `DefenseByPosition` have two more columns at the end. `GameLog` and `PlayerGames` have the same without `_pg`.

| Columns | Meaning |
|---|---|
| `fp_My own points_pg` | Fantasy points per game with the points typed on the Fantasy sheet, as they were at the last Refresh All. A cell without a number counts 0. Rounded to 6 decimals, so that times `games` it gives the exact season total. |
| `eff_pg` | Efficiency per game: points + rebounds + assists + steals + blocks, minus missed field goals, missed free throws and turnovers |

The averages in the files are rounded. Times the games and rounded to whole numbers, they give a player's or team's exact totals again. A `LEAGUE` row is the sum of its teams. With ESPN's points typed, the result rounded to 2 decimals equals `fp_ESPN_Points_pg`, apart from 0.01 in fewer than 1 of 100 rows. A statistic that counts but is missing in a file leaves the result blank.

`Scoring` holds the scoring file of section 3: `stat`, `meaning`, a column for each set, and `My own points`, the typed points as they were at the last Refresh All.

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
| Values in range | Percentages from 0 to 1 (`efg_pct` and `ts_pct` up to 1.5), no negative counts, makes never above attempts, overtime that fits the players' minutes, and a known position for at least 99% of a season's player lines. Points in the paint, on fast breaks and off turnovers are each no more than the team's score. Months, single games and `player_history.csv` add up to the same totals. In `team_games.csv` the two rows of a game mirror each other, a row has all of its totals or none, and the games of each team and of the whole league, added up, give every figure of `team_seasons.csv`. |
| No shrinking | No season has fewer games or box scores than at the last update, or over 1% fewer player lines. Each team also has at least as many games up to the date of the last update as it had then, so new games cannot hide lost ones. |
| Second method | Every row, recalculated by separately written code, matches |

An alert does not stop the update but asks someone to look: a new source error that was published, a game from two or more days ago without a result (`no result`, which can be added to the list too), no new game for more than 8 days between November 1 and June 10, no game left to play in the schedule between November 1 and April 5, a player of the current season whose name also has another ID (the alert gives the line for `player_id_fixes.csv`), a next-season schedule that cannot be read yet, or a roster file that is missing or does not count (section 2.10). The coming season's roster file may be missing without an alert.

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
| `espn_nba_rosters` | `rosters_<season>.csv` | Current teams for `fantasy_players.csv`. Only the newest season. |

`sources.csv` lists the files behind the last update. Before its first game, a new season has only its schedule there, and its rosters once they count.
