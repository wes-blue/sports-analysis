# Interface Contracts: NFL-Analysis Pipeline

These are the file formats and command behaviours that the pipeline, the GitHub Actions workflows and the workbook hand to each other.

This file lives in the repository `wes-blue/sports-analysis` (public). Each sport has its own top-level folder; this is the contract for `NFL/`. **Paths are relative to `NFL/`** unless they start with `/`, which means the repository root (for example `/.github/workflows/`).

Changing a contract needs the maintainer's approval, because other parts of the project depend on it. The data contract version is **1**; it is written to `04-data/status.csv` as `data_contract_version`. Adding a metric (a new row in `scoring_weights.csv`, and so a new column in `player_week`) does not change the contract version, because §5.1 defines the metric columns as whatever the config lists; readers must find columns by name.

**Published data address.** Once on the default branch `main`, every file under `04-data/` is readable by anyone at
`https://raw.githubusercontent.com/wes-blue/sports-analysis/main/NFL/04-data/<path>`.
The refresh workbook reads its four matchup tables from there (§13.6), so these addresses must not move.

## 0. Architecture in one picture

```
nflverse releases (public)        02-config/*.csv (you edit)
  stats_player_week_<season>.csv    leagues, weights, bonus bands, settings
  stats_team_week_<season>.csv              |
  schedules/games.csv                       v
  play_by_play_<season>.csv.gz ---> 03-pipeline  (Python, standard library only)
                                    ingest -> derive long-TD and Team D/ST -> score -> gates
                                            |
                                            v  PUBLISH only if every blocking gate passes
                                    04-data/*.csv   (plain CSV files, committed)
                                            |
                                            v
                                    python -m nflpipe export  (§13)
                                            |
                                            v
                                    NFL-Analysis.xlsx  (values only; GitHub Release asset)
                                    you download it and open it: nothing to refresh
```

GitHub Actions (`/.github/workflows/nfl-pipeline-*.yml`) runs the same command on a schedule, and whenever `02-config` changes on `main`, commits `04-data`, and then builds and publishes the workbook (§13.5). A PC needs only Excel: no Python, git, copy of the repository or Power Query. Anyone can also read the CSV files in `04-data` from the web address above.

## 1. Config files: `02-config/` (inputs; the single source of scoring rules)

All are UTF-8 CSV with a header row.

| File | Columns | Rules |
|---|---|---|
| `pipeline_config.csv` | `Setting,Value,Allowed_Values,Description` | Settings: `StartSeason`, `EndSeason` (a year, `Latest` or `Latest-N`), `SeasonTypes` (`REG`, `POST`, `REG+POST`), `RoundDecimals` (0–6), `PublishExtraColumns` (blank, a comma list of nflverse columns, or `ALL`), `ReconcileTolerance`. |
| `leagues.csv` | `League,Description,Active,Reconcile_To,Notes` | `League` is an identifier (letters, digits, underscore; starts with a letter) and exactly matches a column header in `scoring_weights.csv`. `Active` is `Yes` or `No`. `Reconcile_To` is `fantasy_points`, `fantasy_points_ppr` or blank. |
| `scoring_weights.csv` | `Metric,Category,Description,<one column per League, same order as leagues.csv>,Notes,Applies_To` | `Metric` is an nflverse `stats_player_week` column or a derived metric (§3). Weights are numeric; blank counts as 0. `Applies_To` is the position gate (§4). |
| `bonus_rules.csv` | `League,Metric,Lower,Upper,Points,Applies_To,Notes` | A row awards `Points` when `Lower ≤ value ≤ Upper`. A blank bound means no limit on that side. Bands are independent: overlapping bands stack, disjoint bands do not. |

**"Latest"** means the newest season for which nflverse has published `stats_player_week_<season>.csv`. An `EndSeason` after the newest published season is clamped to it (gate G-WINDOW names the unpublished seasons). A `StartSeason` after the newest published season is an error, because no season would be left. `Latest-9` to `Latest` is a rolling 10 seasons (2017–2026 today).

## 2. Upstream sources

Base: `https://github.com/nflverse/nflverse-data/releases/download/`

| Kind | Path | Used for |
|---|---|---|
| `stats_player` | `stats_player/stats_player_week_<season>.csv` | Player rows (150 columns). Rows with an empty `player_id` are placeholders and are dropped. |
| `stats_team` | `stats_team/stats_team_week_<season>.csv` | Team D/ST rows. |
| `schedules` | `schedules/games.csv` | Final scores (points allowed), season types, week calendar; game dates, kickoff times, venue and upcoming games (§5.6); rest, spread, total and roof (§5.7). |
| `pbp` | `pbp/play_by_play_<season>.csv.gz` | Long-TD counts. |

All upstream content is untrusted data: parse it, never execute it.

## 3. Derived metrics

**Long TDs** (per player-game, from play-by-play; same rules as the earlier, Excel-based version of this project):
- Only plays with `touchdown = 1` and `pass_touchdown = 1` or `rush_touchdown = 1`. Length is `yards_gained`.
- Pass TD: `passer_player_id` gets `pass_td_40` / `pass_td_50`; `td_player_id` (the scorer, so laterals are credited correctly) gets `rec_td_40` / `rec_td_50`.
- Rush TD: `td_player_id` gets `rush_td_40` / `rush_td_50`.
- Counts are cumulative: a 55-yard TD adds 1 to both the `_40` and the `_50` column.

**Team D/ST rows** (one per team-game; same rules as the earlier, Excel-based version of this project, reconciled to ESPN):
- `player_id = DST_<TEAM>`, `position = DST`, `position_group = DST`, `player_display_name = "<TEAM> D/ST"`.
- `dst_sacks`, `dst_interceptions`, `dst_fumble_recoveries` (opponent fumbles only), `dst_fumbles_forced`, `dst_safeties`, `dst_blocked_kicks` (punt + PAT + FG blocks), `dst_tackles` (solo + assists + tackles-with-assist), `dst_kr_yards`, `dst_pr_yards`, `dst_int_tds`, `dst_fumble_tds`, `dst_st_tds`, `dst_2pt_returns`.
- `dst_points_allowed` = the opponent's full final score from `games.csv`. Blank until the game has a final score. **Missing is never zero.**
- `dst_points_allowed_excl_def` = the opponent's final score minus the points the opponent's **defense** scored against this team's offense; never below 0. Counted from play-by-play:
  - 6 for a touchdown on a scrimmage play (pass, run, kneel, spike) where the scoring team was on defense (an interception or fumble returned for a touchdown);
  - 2 for a safety that the defense scored on a scrimmage or penalty play;
  - 2 for a two-point try (a scrimmage play) returned by the defense.

  Kick and punt plays never count, so special-teams touchdowns (including a blocked kick returned for a touchdown) stay in points allowed, and so does the extra point after a defensive touchdown. Blank until the game has a final score and play-by-play has its plays. The team-stats file cannot give this alone: its `fumble_recovery_tds` mixes defensive returns with an offense recovering its own fumble in the end zone.

  This is ESPN's "points allowed" as far as the project's evidence shows (`06-qa/evidence/`: the ESPN game logs of the Arizona D/ST for 2026 weeks 1–10, the Indianapolis D/ST for weeks 1–11 and the New York Jets D/ST for weeks 1–10): in week 4 the opponent scored 36 including one defensive touchdown and ESPN counts 30, and the metric reproduces ESPN's points-allowed column in all 31 games of the three logs. They also confirm three of the choices above: special-teams touchdowns stay in points allowed (Jets week 8), so does a blocked-kick return touchdown (Colts week 6), and a safety the defense scored on a scrimmage play is subtracted (Colts week 11). A blocked extra point returned for 2 and a safety on a kick play are not yet shown by any log; they follow the same play-type rule. The ESPN league's points-allowed bands use this metric.
- `dst_points_allowed_excl_def_st` (an older approximation from the team-stats file that also subtracts special-teams touchdowns and an offense's own end-zone fumble recoveries) is kept at weight 0 for reference; it is not ESPN's rule.
- `dst_yards_allowed` = opponent passing yards + rushing yards + sack yards lost (net yards).

## 4. Scoring semantics

For one row and one league:

1. **Linear:** sum of `weight × value` over every metric whose position gate allows the row. A null value counts as 0.
2. **Bands:** add `Points` for each bonus row of that league where the value is not null, `Lower ≤ value ≤ Upper` (inclusive; a blank bound is open), and the gate allows the row.
3. **Position gate (`Applies_To`):** blank allows every row. Otherwise it is a comma list, matched case-insensitively against the row's `position` **or** `position_group`.
4. **Rounding:** the sum is first rounded to 9 decimals, which removes binary floating-point noise, and then rounded half away from zero to `RoundDecimals`. (Added in pipeline 1.1.0 after QA finding m-02: without the first step, a sum that is exactly 13.5 could be stored as 13.499999999999998 and round down when `RoundDecimals` is 0. No published value changes at 2 decimals.)
5. The result column is named `FF_<League>`.

## 5. Published data: `04-data/` (outputs)

Common rules for every file:
- UTF-8 without a byte-order mark, comma-separated, a header row, `\n` line endings, RFC 4180 quoting.
- **Blank means null** (not applicable or not yet known). A real zero is written as `0`.
- Whole numbers have no decimal point. Other numbers use the shortest text that round-trips.
- Rows of the season files (§5.1 to §5.3) are sorted by `season`, `week` (numeric), `season_type`, `player_id`. The matchup and workbook files state their own order in §5.6 and §5.7. Re-runs therefore produce identical bytes when nothing changed.
- A file is rewritten only when its content changes.

### 5.1 `player_week/player_week_<season>.csv`: the scoring-ready table

One row per player-game plus one row per team D/ST game.

Columns, in order:
1. `season,week,season_type,player_id,player_display_name,position,position_group,team,opponent_team`
2. One column per metric, in `dictionary.csv` order: every `Metric` in `scoring_weights.csv` (file order), then any `bonus_rules.csv` metric not already listed, then `PublishExtraColumns`.
3. `fantasy_points,fantasy_points_ppr` (nflverse's own figures; blank on D/ST rows).

Player rows carry real values for nflverse and long-TD metrics and blanks for `dst_*` metrics. D/ST rows carry values for `dst_*` metrics and blanks elsewhere.

### 5.2 `scored/scored_<season>.csv`: the pipeline's own scores

Columns: `season,week,season_type,player_id,player_display_name,position,team,fantasy_points,fantasy_points_ppr`, then `FF_<League>` for each Active league in `leagues.csv` order. Same rows and order as the matching `player_week` file.

### 5.3 `long_td/long_td_<season>.csv`

Columns: `season,week,season_type,player_id,pass_td_40,pass_td_50,rush_td_40,rush_td_50,rec_td_40,rec_td_50`. Only player-games with at least one long TD.

### 5.4 Index and run files

| File | Columns |
|---|---|
| `seasons.csv` | `season,season_type,player_rows,dst_rows,max_week,season_status,refreshed_utc`. One row per season and season type. `season_status` is `complete` or `in_progress`. |
| `sources.csv` | `season,kind,url,last_modified,size_bytes,sha256,fetched_utc`. One row per upstream file used. `last_modified` is the upstream HTTP `Last-Modified` in ISO 8601 UTC. `season` is blank for `schedules`. |
| `manifest.csv` | `file,kind,season,rows,columns,size_bytes,sha256,written_utc`. One row per published file except `manifest.csv` itself. `file` is the path relative to `04-data/` with `/` separators. |
| `status.csv` | `key,value`. Keys: `run_id`, `generated_utc`, `pipeline_version`, `data_contract_version`, `outcome`, `window_start`, `window_end`, `season_types`, `latest_season`, `latest_week`, `latest_season_type`, `upstream_last_modified_max`, `config_sha256`, `gates_pass`, `gates_warn`, `gates_fail`, `seasons_refreshed`, `data_source` and `data_license` (the nflverse attribution), and `contract_<League>` (a hash of that league's weights and bands) for each Active league. |
| `run_log.csv` | `run_id,started_utc,finished_utc,trigger,seasons_requested,seasons_refreshed,outcome,latest_season,latest_week,latest_season_type,gates_fail,gates_warn,pipeline_version,notes`. Append-only, newest last. Only PUBLISH runs are recorded here. |
| `dictionary.csv` | `metric,category,description,source,applies_to`. `source` is `nflverse`, `derived:long_td` or `derived:team_dst`. One row per metric column of `player_week`, in column order. |
| `config/leagues.csv`, `config/scoring_weights.csv`, `config/bonus_rules.csv`, `config/pipeline_config.csv` | Normalized copies of the config used for the run, so the workbook can compare its own rules with the pipeline's. Normalized means the common rules of §5 apply: no byte-order mark, `\n` line endings, and empty trailing columns and rows (which Excel adds when it saves a CSV) removed. `config_sha256` is computed over these normalized copies, so re-saving a config file from Excel without changing a value does not trigger a rebuild. |

`04-data/README.md` is a hand-written note. It is not written by the pipeline and is not listed in `manifest.csv`.

### 5.5 Check files: `checks/`

| File | Columns |
|---|---|
| `gates.csv` | `gate_id,gate,severity,result,detail,checked_utc`. `severity` is `blocking` or `advisory`. `result` is `PASS`, `WARN` or `FAIL`. |
| `matchup_gates.csv` | `gate_id,gate,severity,result,detail`. The eight checks of the matchup tables (§6), always eight rows in the order of §6. `severity` is `advisory`; `result` is as in `gates.csv`. There is no time stamp column. |
| `workbook_gates.csv` | Columns as in `matchup_gates.csv`. One row: the check WB-DATA of the workbook data files (§6). |
| `reconciliation.csv` | `league,reconcile_to,season,rows_compared,rows_matched,max_abs_diff,match_pct`. One row per control league and season, plus a row with `season = ALL`. |
| `row_counts.csv` | `season,season_type,baseline_rows,actual_rows,difference,status`. Baseline from `06-qa/fixtures/row_count_baseline.csv` (`expected_stats_raw_rows`). |
| `golden.csv` | `season,week,season_type,player_id,player_display_name,league,expected,actual,difference,status`. Expected values from `06-qa/fixtures/golden_sample.csv`. |
| `espn_reconciliation.csv` | `season,week,season_type,player_id,player_display_name,league,espn_points,our_points,difference,tolerance,status,note`. ESPN values from `06-qa/fixtures/espn_actuals.csv`. |
| `espn_dst_stats.csv` | `season,week,season_type,player_id,player_display_name,stat,espn_value,our_value,our_columns,status,note`. ESPN's own stat columns for a team defense (TD, INT, FR, SCK, SFTY, BLK, PA) against the published inputs, from `06-qa/fixtures/espn_dst_stats.csv`. It tests the inputs to the score, where `espn_reconciliation.csv` tests the score. |
| `restatements.csv` | `detected_utc,season,week,season_type,player_id,column,old_value,new_value`. Values in a previously published season that changed upstream. Capped at 5,000 rows per run, with the true count in `gates.csv`. |

### 5.6 Matchup tables: `matchup/`

Four files built from the published player rows, their scores and the schedule. The first three cover **the seasons published here** (the season window of §1), so their oldest rows leave when the window moves; `upcoming.csv` depends on the schedule only. `manifest.csv` lists them with `kind` = `matchup` and a blank `season`.

| File | One row per | Key | Sorted by |
|---|---|---|---|
| `team_games.csv` | team and played game (30 columns) | `game_id, team` | `season`, `week` (numbers), `game_id`, `team` |
| `team_season.csv` | team and season, plus one `LEAGUE` row per season; regular season only (35 columns) | `season, team` | `season`, then `team`, with `LEAGUE` last in its season |
| `top_players_vs_opp.csv` | place 1 to 5 for each team, opponent and position (10 columns) | `key` | `team`, `opponent`, `position_group`, `rank` (number) |
| `upcoming.csv` | listed game without a final score (11 columns) | `game_id` | `game_date`, `game_time`, `game_id`; a blank date or time last |

**Rules for all four**
- Text is sorted by code point.
- `ff_*` and `ffa_*` are fantasy points under the league `ESPN_League` (`FF_ESPN_League` in `scored`). `ff` = scored by the team. `ffa` = allowed, that is, scored by the opponent in the same game.
- **`ESPN_League` is one fantasy league's own scoring, not ESPN's standard scoring.** For example, a rushing or receiving first down scores 1 point, and a D/ST scores 1 point for every tackle and for every kick or punt return yard. The rules a run used are in `config/scoring_weights.csv` and `config/bonus_rules.csv`.
- **Sums** add the published `FF_ESPN_League` values as exact decimals, then round as in §4 rule 4 to `RoundDecimals`. **Averages** divide the unrounded sum by the number of games, then round in the same way.
- A position in which nobody scored is `0`, never blank. The only blanks are `points_for`, `points_against` and `result` of a game without a final score, the rank cells of a `LEAGUE` row, and a date or time the schedule does not give.
- Team codes are the 32 current ones: ARI ATL BAL BUF CAR CHI CIN CLE DAL DEN DET GB HOU IND JAX KC LA LAC LV MIA MIN NE NO NYG NYJ PHI PIT SEA SF TB TEN WAS. The schedule codes OAK, SD and STL become LV, LAC and LA. `game_id` keeps the original code.
- Dates (`YYYY-MM-DD`) and times (`HH:MM`, US Eastern) are copied from the schedule as text. A date that does not have that form, does not exist, or whose year is not the game's `season` or `season + 1` counts as blank.
- **Kickoff dates and times can be placeholders.** Until the league schedules a game, nflverse lists a stand-in; usually this affects the last regular-season week, whose games then all show the same date and time. The files pass on what nflverse lists and do not mark it.
- Text columns are copied from nflverse as they are. Treat them as text, not as formulas.

**Which schedule rows are read.** Rows with a numeric `season` and `week` and a `game_type` of `REG`, `WC`, `DIV`, `CON` or `SB`; text is stripped of surrounding spaces. A game is **final** when both scores are numbers. Otherwise it is unscored, and both scores count as unknown even when one is present. The round always comes from `game_type`, never from the week number.

**Which player rows count, and in which position.** The first match wins, and the comparison is exact:

| Test on the `player_week` row | Counts in |
|---|---|
| `position_group` is `DST` | `dst` |
| `position` is `K` | `k` (kickers have `position_group` `SPEC`; there is no position group `K`) |
| `position_group` is `QB`, `RB`, `WR` or `TE` | `qb`, `rb`, `wr`, `te` (fullbacks are in group `RB`) |
| anything else | not counted: defensive players, offensive linemen, punters, long snappers |

The position is the one nflverse lists for the player now, not his role in that game. nflverse puts one position on all of a player's rows. Therefore:
- A two-way player listed as a defender is not counted at all, not even his catches (for example Travis Hunter, listed as `CB`).
- A player used in another role counts under his listed position. Taysom Hill is a `TE`, so his 2020 starts at quarterback are in `ff_te`, and `ff_qb` is 0 for New Orleans in those games.
- When nflverse changes a player's position, his old rows move to the other position, or drop out, when their season is next rebuilt. No check can see this.

**Matching players to games.** `player_week` and `scored` have no `game_id`. To find the players of a team-game, match on `season`, `week` and `team`. The tables are built with the same key. The opponent and the season type come from the schedule. If one team ever had two games in the same week, the key would be ambiguous, and every game that involves that team and week would be left out of the first three tables. A game that lists the same team twice counts as two games of that team.

**Which games are in `team_games`.** A team-game is *loaded* when `player_week` has its D/ST row **and** at least one row that counts as `qb`, `rb`, `wr`, `te` or `k`. A game is published, always with two rows, when its season is in the window and both of its team-games are loaded.

| Case | Result |
|---|---|
| Final score in the schedule, but no statistics yet | No rows: "played" means "has statistics" |
| Statistics for both teams, but no final score yet | Both rows, with blank `points_for`, `points_against` and `result`. The game counts in game numbers and averages. **Its D/ST points are incomplete:** points allowed are scored only once the game is final, so `ff_dst`, `ff_total`, the opponent's `ffa_dst` and `ffa_total`, and the averages change when the score arrives |
| Statistics for one team only, or a team with only its D/ST row or only player rows | Neither row. The game appears when the missing rows arrive. Its players do not count in `top_players_vs_opp` until then |
| Postponed or cancelled game, or a bye | No row. "The last N rows" of a team are therefore games, not weeks |

#### `matchup/team_games.csv`

| # | Column | Definition |
|---|---|---|
| 1 | `game_id` | nflverse game id, unchanged |
| 2 | `season` | Season year |
| 3 | `season_type` | `REG` when `game_type` is `REG`, otherwise `POST` |
| 4 | `game_type` | `REG`, `WC`, `DIV`, `CON` or `SB` |
| 5 | `week` | nflverse week number; the playoffs continue the count |
| 6 | `game_date` | The schedule's `gameday` |
| 7 | `team` | This row's team |
| 8 | `opponent` | The other team |
| 9 | `venue` | `Neutral` in both rows when the schedule's `location` is exactly `Neutral`; otherwise `Home` for the schedule's home team and `Away` for the other |
| 10 | `team_game_no` | 1, 2, 3 ... over all of the team's published games in the window, regular season and playoffs together |
| 11 | `season_game_no` | The same count, restarting at 1 each season |
| 12, 13 | `points_for`, `points_against` | The real final scores of `team` and `opponent`, or blank |
| 14 | `result` | `W`, `L` or `T` from the two scores, or blank |
| 15–20 | `ff_qb`, `ff_rb`, `ff_wr`, `ff_te`, `ff_k`, `ff_dst` | The team's points by position |
| 21 | `ff_off` | `ff_qb + ff_rb + ff_wr + ff_te + ff_k` |
| 22 | `ff_total` | `ff_off + ff_dst` |
| 23–30 | `ffa_qb`, `ffa_rb`, `ffa_wr`, `ffa_te`, `ffa_k`, `ffa_dst`, `ffa_off`, `ffa_total` | The same eight values from the opponent's row |

Header and a sample row:

```
game_id,season,season_type,game_type,week,game_date,team,opponent,venue,team_game_no,season_game_no,points_for,points_against,result,ff_qb,ff_rb,ff_wr,ff_te,ff_k,ff_dst,ff_off,ff_total,ffa_qb,ffa_rb,ffa_wr,ffa_te,ffa_k,ffa_dst,ffa_off,ffa_total
2017_01_ARI_DET,2017,REG,REG,1,2017-09-10,ARI,DET,Away,1,1,23,35,L,9.92,33.7,46.9,5.5,4,119,100.02,219.02,29.08,28.9,74.2,3.9,7,166,143.08,309.08
```

The two game numbers follow the order `season`, `game_date` (blank first), `week`, `game_id`, so a game played out of week order is numbered by its date. They have no gaps. `team_game_no` changes for every game when the window moves.

#### `matchup/team_season.csv`

A season is included when `team_games` has `REG` rows for it, and a team when it has at least one of them. Playoff games are never counted.

| # | Column | Definition |
|---|---|---|
| 1 | `season` | Season year |
| 2 | `team` | Team code, or `LEAGUE` |
| 3 | `games` | The team's `REG` rows in `team_games`. For `LEAGUE`: the `REG` rows of all teams, so each game counts twice (512 up to 2020 and 544 from 2021 when every game is played; 542 in 2022, when one game was cancelled) |
| 4–35 | `ff_<b>_avg`, `ff_<b>_rank`, `ffa_<b>_avg`, `ffa_<b>_rank` for each `<b>` in `qb, rb, wr, te, k, dst, off, total` | Average per game, and its rank |

Header and a sample `LEAGUE` row:

```
season,team,games,ff_qb_avg,ff_qb_rank,ffa_qb_avg,ffa_qb_rank,ff_rb_avg,ff_rb_rank,ffa_rb_avg,ffa_rb_rank,ff_wr_avg,ff_wr_rank,ffa_wr_avg,ffa_wr_rank,ff_te_avg,ff_te_rank,ffa_te_avg,ffa_te_rank,ff_k_avg,ff_k_rank,ffa_k_avg,ffa_k_rank,ff_dst_avg,ff_dst_rank,ffa_dst_avg,ffa_dst_rank,ff_off_avg,ff_off_rank,ffa_off_avg,ffa_off_rank,ff_total_avg,ff_total_rank,ffa_total_avg,ffa_total_rank
2017,LEAGUE,512,17.05,,17.05,,30.46,,30.46,,39.02,,39.02,,14.44,,14.44,,7.75,,7.75,,131.01,,131.01,,108.73,,108.73,,239.74,,239.74,
```

- **The `LEAGUE` average** is the sum over all team rows divided by the `LEAGUE` `games`. It is not the mean of the team averages.
- **Rank** 1 is the highest published (rounded) average: 1 plus the number of teams in that season with a strictly higher value. Ties share the lower number (1, 2, 2, 4). For `ffa_*`, rank 1 is therefore the defense that allows the **most**. `LEAGUE` has no ranks. Early in a season there can be fewer than 32 teams.
- **The parts do not always add up.** The `off` and `total` averages come from the summed points, not from the rounded averages of the positions, so they can differ from the sum of the parts by a few hundredths. In `team_games` the parts add up exactly.

#### `matchup/top_players_vs_opp.csv`

The **top 5 only**: the highest scorers of each team against each opponent at each position, over all their published meetings, regular season and playoffs. It is not a complete record: most lists are cut at 5, and many rows rest on one game. D/ST is not in it.

| # | Column | Definition |
|---|---|---|
| 1 | `team` | The team the player played for in those games |
| 2 | `opponent` | The other team |
| 3 | `position_group` | `QB`, `RB`, `WR`, `TE` or `K`: the position the row counts in (table above), so `K` here is not nflverse's own `position_group` |
| 4 | `rank` | 1 to 5: highest `ff_sum` first, ties in `player_id` order. No shared ranks and no gaps |
| 5 | `player_id` | nflverse player id |
| 6 | `player_display_name` | From the player's latest row (highest season, then week) in this group |
| 7 | `games` | The number of those games in which the player has a row |
| 8 | `ff_sum` | The player's points over those games; may be 0 or negative |
| 9 | `ff_avg` | `ff_sum / games`, by the rule for averages above |
| 10 | `key` | The first four columns joined with a vertical bar, without spaces |

Header and a sample row:

```
team,opponent,position_group,rank,player_id,player_display_name,games,ff_sum,ff_avg,key
ARI,ATL,K,1,00-0023853,Matt Prater,2,32,16,ARI|ATL|K|1
```

A player who changed team is listed under each team, with only that team's games.

#### `matchup/upcoming.csv`

The games without a final score in the open week and in the next week that has such games. A listed game may already have been played: it stays until its final score is in the schedule, so it can be in `team_games` at the same time.

| # | Column | Definition |
|---|---|---|
| 1 | `season` | Season year |
| 2 | `week` | nflverse week number |
| 3 | `season_type` | `REG` or `POST` |
| 4 | `game_type` | As in `team_games` |
| 5 | `game_id` | nflverse game id, unchanged |
| 6 | `game_date` | The schedule's `gameday` |
| 7 | `game_time` | The schedule's `gametime`, US Eastern |
| 8 | `away` | The schedule's away team |
| 9 | `home` | The schedule's home team, also at a neutral site |
| 10 | `neutral` | `1` when `location` is exactly `Neutral`, otherwise `0` |
| 11 | `label` | `<away> at <home>`, or `<away> v <home> (neutral)` at a neutral site. When two listed games would have the same label, ` (week <week>)` is added to each of them. `label` is therefore unique as long as the schedule lists a pairing at most once per week. If it ever lists one twice in the same week, their labels repeat and UP-KEY warns |

Header and a sample row:

```
season,week,season_type,game_type,game_id,game_date,game_time,away,home,neutral,label
2026,15,REG,REG,2026_15_NE_KC,2026-12-21,20:15,NE,KC,0,NE at KC
```

Which games are listed is decided from the schedule alone, for every season in it (not only the window) and without reading a clock:
1. The **anchor week** is the highest `season, week` with a final game. The **anchor date** is the latest valid date among the final games of that week; it can be missing.
2. The **candidates** are the unscored games between two different teams of the 32 that are not stale. A game is **stale** when its `season, week` is lower than the anchor week **and** its date is blank or earlier than the anchor date. When no final game of the anchor week has a valid date, only undated games of earlier weeks are stale. When no game is final, nothing is stale.
3. The **open week** is the lowest `season, week` among the candidates, and the **next week** is the next higher one, if there is one. The file holds the candidates of those two weeks.

So a cancelled game leaves the list once a game of a later week has its score. A game postponed to a later date stays, under its old week number. A playoff game appears once both teams are known. Between playoff rounds the file can therefore hold only its header, until nflverse lists the next games and a later run publishes them. After the Super Bowl the file holds only its header, until the next season's schedule is published.

#### Comparing D/ST points

- D/ST is on average more than half of `ff_total`. Use `ff_off` and `ffa_off` to compare offenses.
- **The level changed in 2025.** The NFL's new kickoff rule led to more returns, and the `ESPN_League` rules score return yards, so D/ST points rose by about half. Do not compare `ff_dst`, `ffa_dst`, `ff_total` or `ffa_total`, or their averages, between seasons before 2025 and seasons from 2025 on.

#### How the tables are built, and when they change

- Every run builds all four tables from the complete set of season files, rebuilt and kept, and from the schedule it has just downloaded. Equal season files and an equal schedule give identical bytes, whichever seasons were rebuilt. `player_week` and `scored` are read side by side; a difference in their keys, or a score that is blank or not a number, stops the build of the tables.
- **The refresh workbook reads these four files** at their public addresses, and the formulas of its `Compare` sheet name their columns (§13.6). A file or column that is renamed or removed breaks every copy people have already downloaded, and no later publish can repair those copies.
- They are ordinary data files: a change in any of them, or in `checks/matchup_gates.csv`, makes a run PUBLISH. `resolve` does not look at the schedule for this, so a moved kickoff or a late final score alone does not start a scheduled weekly run. It is picked up by the next run that starts.
- **Corrected history.** When nflverse corrects an old game, its rows change when that season is rebuilt. One exception: a final score corrected only in the schedule reaches `points_for`, `points_against` and `result` at once, but `ff_dst` and the values that contain it only when that season is next rebuilt, at the latest in the monthly run. Until then the row shows the new score beside D/ST points computed from the old one.
- **`ESPN_League` is not active** (renamed or switched off in `leagues.csv`): the first three files hold only their header, `upcoming.csv` is built as usual, and all checks except UP-KEY say "not applicable" (`WARN`).

**Input guard.** A renamed or damaged schedule column must not overwrite good tables. The build stops when any of these is true. Rules 1 to 4 look at the window, rule 5 at the whole schedule:
1. more than 20 final games have no valid date;
2. more than 20 final games have a `location` other than `Home` or `Neutral`;
3. more than 20 published games have no final score;
4. more than 40 D/ST team-games are not in a published game;
5. the schedule has rows, but none that can be read (a numeric `season` and `week` and a known `game_type`). This rule is checked first, and the checks give the reason as `no schedule row has a known game type`.

Rules 1, 2 and 5 apply with or without the league. Rule 5 has no limit: one readable row is enough to pass it, and rows with an unknown `game_type` are ignored. For rules 1 to 4, at or below the limit the tables are built. While the league is active, TG-KEY then warns about the published games among the cases of rules 1 and 2, and TG-ROWS about cases of rule 4; a game without a final score (rule 3) is only counted in the text of TG-KEY. A final game that has no statistics yet counts for rules 1 and 2, but no check names it until it is in `team_games`.

The guard does not cover the schedule's `gametime`. If that column is missing, the tables are built and `game_time` in `upcoming.csv` is blank.

**When the build fails,** for the guard or any other reason, the run goes on and publishes everything else:
- The last published copy of the four files is kept, and all eight checks of §6 say `FAIL` with the reason.
- If the rules of `ESPN_League` or the season types have changed, or the league was switched on or off, since the last publish, the three points tables are emptied to their header instead, because old points must not stand beside new rules. `upcoming.csv` is still kept. If the build then fails again under the same rules, the files kept are those header-only ones, and the checks say that the last published copy is kept. A changed `RoundDecimals` or a moved window does not empty the tables, so until the next successful build the kept copy can show the old rounding or the old seasons.
- A file that was never published is not created.
- The failure does not turn the run red, raises no alert and is not retried by itself. The next attempt comes with the next run that starts.

### 5.7 Workbook data files: `workbook/`

The three files the one workbook (roadmap 4.0) loads and scores itself. `manifest.csv` lists them with `kind` = `workbook` and a blank `season`; `rows` and `columns` of the compressed file are those of the CSV inside.

| File | One row per | Key | Sorted by |
|---|---|---|---|
| `player_games.csv.gz` | player game or D/ST game of the seasons published here, no individual defenders | `season, week, season_type, player_id` | `season`, `week`, newest first; then as in `player_week` |
| `games.csv` | scheduled game from the first published season on, regular season and playoffs, upcoming games and a later season's games included | `season, week, away, home` | `season`, `week`, `gameday`, `gametime`, `away`, `home` |
| `about.csv` | one row | | |

**`player_games.csv.gz`** is a gzip file without a time or a file name. Columns: `season,week,season_type,player_id,player,position,team,opponent,venue`, then the metrics, then `published_points,data_season,built_no`.
- Rows: `position_group` is `QB`, `RB`, `WR`, `TE` or `DST`, or `position` is `K`.
- Metrics: every metric of `scoring_weights.csv` (file order) whose `Applies_To` does not name `DL`, then any other metric of an `ESPN_League` band. A new rule can therefore add a column; readers find columns by name.
- `venue` is `Home`, `Away` or `Neutral`, from the schedule.
- `published_points` is `FF_ESPN_League` of `scored`, unchanged.
- **No blank numbers.** A statistic that is blank in `player_week` is `0`. One exception: a D/ST's points or yards allowed (`dst_*_allowed*`) that are not known yet, because the game has no final score, are `-1`. A `0` would earn the bonus for a shutout.
- `data_season` and `built_no` have the same value in every row: the newest season in the file, and when this file last changed (`player_built_no` of `about.csv`).

**`games.csv`** columns: `season,week,season_type,game_type,gameday,gametime,away,home,neutral,away_score,home_score,away_rest,home_rest,away_spread,home_spread,total_line,roof,last_day_no,built_no`.
- Which schedule rows are read, dates and times: as in §5.6. Team codes are the 32 current ones.
- Spreads have the betting sign: the favorite is negative, and `home_spread` is `-away_spread`. (nflverse's `spread_line` is positive when the home team is favored.)
- An unknown score, spread, total or roof is blank. A score is given only when both are known. `neutral` is `1` or `0`; rest is in days.
- `last_day_no` and `built_no` have the same value in every row: `last_gameday` of `about.csv` as digits (`20261221`), and when this file last changed (`games_built_no` of `about.csv`).

**Why the two files say this about themselves.** A workbook query that reads one of them needs no second download, and every table shows which copy of the file it was made from. The added values are whole numbers, because a workbook made before a column existed reads any column it does not know as a number. A new column must therefore be numeric, must not have `_allowed` in its name (those columns turn `-1` into a blank), and goes at the end.

**`about.csv`** columns: `data_season,data_week,last_gameday,built_utc,player_rows,game_rows,player_built_no,games_built_no`. The first three name the newest week with player rows and the latest `gameday` among its games with player rows. `built_utc` is the start of the run that last changed anything else in the three files. `player_built_no` and `games_built_no` are the start of the run that last changed the one or the other big file, as 14 digits in UTC (`20261225150000`); the later of the two equals `built_utc`.

**When they change.** Every run builds them from the staged season files and the schedule, checks them (WB-DATA, §6) and publishes them with the other files, in one commit. They are ordinary data files: a moved line or total in `games.csv` makes a run PUBLISH. `resolve` does not look at the schedule for this, so new lines come with the next run that starts. When nothing changed, `built_utc` and the two `built_no` values stay too, and a file that did not change keeps its own `built_no` when the other one changes, and the run can SKIP. A compressed file that holds the same rows but was packed by another zlib version counts as unchanged.

**When they fail** to build or do not pass their check, the last published copy of all three stays, with its `built_utc`, and everything else is published. The same happens when no active league is named `ESPN_League`. Files never published are not created.

## 6. Gates

A run publishes only when no **blocking** gate fails. Advisory gates publish with a `WARN`.

| ID | Gate | Severity |
|---|---|---|
| G-CONFIG | Every league has a weights column; every metric exists in the data or is derived; bands are well-formed; no unknown setting. | blocking |
| G-GRAIN | `season, week, season_type, player_id` is unique in every `player_week` file. | blocking |
| G-RECON | Each control league equals its nflverse reference within `ReconcileTolerance` on at least 99.9% of rows. Like G-GOLDEN, it applies only while the control league's rules match `fixture_contracts.csv`; a control league the user has changed is reported as WARN. When `RoundDecimals` is below 2 the tolerance widens to half a unit of the last kept decimal. | blocking |
| G-GOLDEN | Every golden-sample value is reproduced exactly, for each league whose rules still match the rules the expected values were made with (`06-qa/fixtures/fixture_contracts.csv`: league, rules hash, `RoundDecimals`). A league whose rules the user has changed is reported as WARN "not applicable" and never holds the publish. | blocking |
| G-ESPN | ESPN actuals: players exact; D/ST within the row's `tolerance`: 1 point, or 2 on the rows whose score already differs from ESPN's by 1 (the nflverse feed differs from ESPN's by a tackle or a return yard in places, and a later correction of one stat must not stop every run). ESPN's D/ST stat columns, points allowed included, must match exactly. The same rule as G-GOLDEN applies when the league's rules have changed. | blocking |
| G-DST | Every team-game in `stats_team` has a D/ST row; finished games have `dst_points_allowed`; unfinished games leave it blank; the defensive scores counted from play-by-play agree with the team-stats file. | blocking |
| G-SHRINK | No season loses more than 1% of its rows compared with the last publish. | blocking |
| G-ROWS | Completed seasons match the row-count baseline. | advisory |
| G-LONGTD | Completed-season long-TD totals match `06-qa/fixtures/long_td_baseline.csv`. | advisory |
| G-RESTATE | Counts values that changed in previously published completed seasons (nflverse back-corrects old games). Differences caused by the user's own config change (for example `SeasonTypes`) are not restatements and are not logged as such. | advisory |
| G-WINDOW | The season window asks only for published seasons. An `EndSeason` after the newest published season is clamped to it and the unpublished seasons are named; the run does not fail. | advisory |
| G-OVERLAP | No league weights both a total and its components (for example `fumbles_lost_total` with the sack, rushing and receiving fumble columns, or `fg_missed` with the `fg_missed_<range>` columns), and every `Applies_To` code is a position or position group that exists in the data. | advisory |
| G-INDEX | `seasons.csv` row counts equal the rows in each `player_week` file; `scored` files have the same keys in the same order; `season_type` is only `REG` or `POST`; `manifest.csv` hashes match the files. | blocking |

**Matchup checks (advisory).** Eight more checks look at the matchup tables (§5.6). They are written to their own file, `checks/matchup_gates.csv`, and not to `gates.csv` or the counts in `status.csv`. **They never hold a run.** `WARN` means a check found problems, or does not apply because no active league is named `ESPN_League`. `FAIL` means the check could not run or the tables could not be built. The `detail` of a check that found problems gives their number and the first three in text order, each cut at 200 characters and separated by `; `. When a result is not `PASS`, the run's `notes` name it, for example `matchup tables: TG-ROWS WARN`. The checks work out the expected values with their own code, from the published files and the schedule. "Counted rows" are the player and D/ST rows that count in a position and whose team-game is in `team_games`.

| ID | Check | Severity |
|---|---|---|
| TG-SUM | Per season, the sum of `ff_total` equals the sum of `FF_ESPN_League` over the counted rows. In every row, for `ff` and `ffa`, `off` is the sum of its five parts and `total` is `off + dst`. Tolerance 0.005. In every row, each of `ff_qb`, `ff_rb`, `ff_wr`, `ff_te`, `ff_k` and `ff_dst` also equals the rounded sum of the counted rows of that team, game and position, exactly. | advisory |
| TG-MIRROR | In the two rows of a game, teams, scores and results mirror each other, and every `ffa_*` equals the opponent's `ff_*`. | advisory |
| TG-KEY | `game_id, team` is unique and every game has two rows. Season, week, types, date, teams, venue and scores equal the schedule. The result agrees with the scores. No points cell is blank. The schedule's `location` is `Home` or `Neutral` and its date is valid. Both game numbers equal a recount. A game without a final score yet is counted in the text and is not a warning. | advisory |
| TG-JOIN | Every player or D/ST row that counts in a position belongs to exactly one scheduled game, with the same opponent and season type. | advisory |
| TG-ROWS | Per season, `team_games` has as many rows as `seasons.csv` has `dst_rows`, no game of the window that is missing from `team_games` has a player or D/ST row that counts in a position for either team, and both teams of every game in `team_games` have a team defense row and at least one player row that counts. | advisory |
| TS-AVG | `team_season` has exactly the expected rows, and its games, averages and ranks equal values recomputed from `team_games`. | advisory |
| PV-TOP | `top_players_vs_opp` equals the top 5 recomputed from the counted player rows, in the same order, `key` is well formed, and no player has more games than the two teams have meetings. | advisory |
| UP-KEY | `upcoming` holds exactly the games the rule in §5.6 gives, without a final score, in order, at most two weeks, with unique `game_id` and `label` and every value as in the schedule. Listed dates are valid or blank. No open regular-season game has an unknown team code. | advisory |

The checks read the same positions and the same schedule as the tables, so they cannot detect a plausible but wrong value in those sources. The checks share the builder's constants (file paths, bucket names and order, positions, number of ranks, franchises, game types, league name). A wrong constant is caught by the unit tests, not by the checks. The row order of `team_games` and `team_season`, and the column order of all four tables, are covered by the unit tests only.

**Workbook data check (advisory in `run`).** WB-DATA looks at the three files of §5.7 and is written to `checks/workbook_gates.csv`. It fails on a wrong number of rows, a blank or impossible number, a duplicate key, an unknown team code, points that differ from `scored`, a statistic that differs from `player_week`, another opponent or venue than the schedule, spreads that do not mirror, a schedule column that is blank in every row, an `about.csv` that does not agree, or a `built_no`, `data_season` or `last_day_no` that is not the same in every row or differs from `about.csv`. A `FAIL` does not hold the run: files that fail are not published, and the last published copy stays (§5.7). `WARN` means that games with player statistics have no score in the schedule yet (the `detail` names them; the files are published), or that the league is not active. A result that is not `PASS` is in the run's `notes`. `check` runs WB-DATA too, without the schedule; there a `FAIL` gives exit code 4, unless the last run recorded that it kept older files.

## 7. Command line: `03-pipeline/`

Run from `03-pipeline/` as `python -m nflpipe <command>`. Python 3.11 or later. **Run time uses the standard library only**; `pytest` is needed only for tests.

Common options: `--config-dir` (default `../02-config`), `--data-dir` (default `../04-data`), `--fixtures-dir` (default `../06-qa/fixtures`), `--cache-dir` (default `../.work/cache`), `--report-dir` (default `../.work/last-run`).

| Command | Does | Exit codes |
|---|---|---|
| `run --seasons current\|all\|YYYY\|YYYY-YYYY [--dry-run] [--force] [--trigger TEXT]` | Ingests, derives, scores, runs the gates and publishes. `current` refreshes the latest season, plus any other season in the window whose upstream `Last-Modified` changed since `sources.csv` was written. `--dry-run` does everything except change `--data-dir`. Gate results always go to `--report-dir`. | `0` PUBLISH, `3` SKIP (nothing changed), `4` HOLD (a blocking gate failed; `--data-dir` untouched), `1` error |
| `check` | Read-only: verifies `manifest.csv` hashes, the structural gates and the workbook data files (WB-DATA) against what is published. | `0` pass, `4` fail |
| `resolve` | Decides whether there is work to do: reads the schedule for the latest finished week, the upstream `Last-Modified`, and `status.csv`. It also says `run` when the config in `--config-dir` or the pipeline version differs from what `status.csv` records, so a pushed scoring change is published at the next scheduled attempt. Prints `key=value` lines and appends them to `$GITHUB_OUTPUT` when that variable is set. Keys: `action` (`run` or `skip`), `season`, `week`, `season_type`, `upstream_last_modified`, `published_through`, `reason`. | `0` run, `3` skip, `1` error |
| `watchdog --max-age-hours N` | Fails when the last PUBLISH is older than N hours during the season. | `0` healthy, `5` stale, `1` error |
| `version` | Prints `pipeline_version`. | `0` |

Modules inside `nflpipe/`, by function:
- **Pipeline core:** `__init__.py`, `__main__.py` (dispatcher), `config.py`, `http.py`, `ingest.py`, `derive.py`, `scoring.py`, `matchup.py`, `workbook_data.py` (with its check WB-DATA), `publish.py`, `run.py`.
- **Gates and checks:** `gates.py`, `matchup_gates.py`, `check.py`; the tests are under `tests/`.
- **Workbooks:** `export_xlsx.py` (§13.1 to §13.4); `refresh_workbook.py`, `compare_sheet.py` and the query texts `pq/*.m` (§13.6).
- **Automation:** `resolve.py`, `watchdog.py`, `freshness.py`; their tests are `tests/test_resolve.py`, `tests/test_watchdog.py` and `tests/test_workflows.py`; the workflow files are under `/.github/workflows/`.

Each command module exposes `main(argv: list[str]) -> int`. `__main__.py` imports the module for a command only when that command is called.

## 8. GitHub Actions: `/.github/workflows/`

The workflow files are **installed** at the repository root (by the maintainer's choice). They are active once they are on the default branch `main`. `03-pipeline/AUTOMATION.md` explains them for the maintainer.

Every workflow sets the working directory to `NFL/03-pipeline`. The pipeline needs no package installs.

| Workflow | Trigger | Does |
|---|---|---|
| `nfl-pipeline-weekly.yml` | Tue, Wed and Thu in season (months 1, 2, 9–12), off the hour; a push to `main` that changes `NFL/02-config/**` (not its README), `NFL/03-pipeline/nflpipe/**` or this workflow file; manual dispatch | A check for stray files in `02-config` (for example `scoring_weights (1).csv`); `resolve` on scheduled runs; `run --seasons current` (no `--force` on any push: a changed config or pipeline version makes `current` rebuild every season and PUBLISH; an unchanged re-save ends SKIP); commit `NFL/04-data` on PUBLISH; then the workbook steps (§13.5); open or update its rolling issue on HOLD or error. Started on a branch other than `main`, it is always a dry run, and `workbook_only` there ends red saying nothing was rebuilt. |
| `nfl-pipeline-monthly.yml` | The 1st of each month (`run --seasons all`, which repairs back-corrections) and the 16th (heartbeat only); manual dispatch | After a PUBLISH on the 1st, builds and publishes the workbook (§13.5). Both fires end with the heartbeat |
| `nfl-pipeline-watchdog.yml` | Fri in season | `watchdog`; turns red when no publish landed. It has its own concurrency group, so a queued watchdog never displaces a waiting publish. |
| `nfl-pipeline-ci.yml` | Push or pull request touching `NFL/03-pipeline/**`, `NFL/02-config/**`, `NFL/06-qa/fixtures/**` or the workflow files | `pytest`; on pull requests also `config-check`, a dry run of the pipeline with the proposed config |

**Alerts:** each scheduled workflow has its own rolling issue. An issue is closed only by a run of the same workflow that proves the problem is gone (a PUBLISH for the weekly and monthly runs, a healthy result for the watchdog). A SKIP never closes an alert.

**Config changes need no PC.** The maintainer edits a file in `NFL/02-config/` on GitHub (or pushes it). The push starts the weekly workflow, which rebuilds and publishes. A commit made by a workflow does not start another workflow, and the workflow commits only `NFL/04-data`, so there is no loop.

**Heartbeat.** GitHub disables scheduled workflows in a public repository after 60 days without repository activity; its documentation does not define "activity". The off-season is longer than that, so each monthly fire looks at the newest commit on `main` and, when it is 21 days old or more, pushes one empty commit (no file changes). Fires are 15 or 16 days apart, so the longest gap is under 37 days. It does nothing in season or when anyone has committed recently. Whether an empty commit made with the workflow token counts as activity is unverified until an off-season has passed.

**Security.** The repository is public. Workflows run only on `schedule`, `push`, `pull_request` and `workflow_dispatch` (never `pull_request_target`), give each job only the permissions it needs, do not leave the token on disk after checkout, pin third-party actions by commit SHA, pass inputs through `env:`, and use no secrets. The alert steps count only issues opened by the workflow's own bot, because anyone can open an issue in a public repository.

## 9. Power Query (retired, 2.x)

Retired with the 2.x workbook. Its description, the firewall rule and the query files are kept for the record in `NFL/maintainer/archive-2.x/` (see `powerquery/README.md` there) and are not maintained. The current workbook is §13.

## 10. Plan content: `NFL/maintainer/plan/plan.json`

`plan.json` is one JSON object with these top-level keys, in this order: `objective`, `what_you_are_trying_to_do`, `key_findings`, `architecture`, `scope_in`, `scope_out`, `roadmap`, `requirements`, `raid`, `controls`, `glossary`. `architecture[].where` names where a step runs, for example `nflverse (GitHub Releases)`, `Python pipeline`, `GitHub Actions`, `Published CSV`, `Excel sheet` or `PivotTable`; `validate_plan.py` holds the full list of allowed values. `PLAN.md` (same folder) is rendered from it by `render_plan_md.py`, and `validate_plan.py` checks the shape, the allowed values, the ID formats and the cross-references.

## 11. Blockers for the owner: `NFL/maintainer/BLOCKERS.csv`

Columns: `Question_ID,Question,Answer,Type,Default_Used_Meanwhile,Options,What_It_Blocks,Raised,Status,Claude_Response`. The owner fills in `Answer`. `Type` is `Answer needed` or `Action needed`. `Status` is `Open`, `Answered` (acted on; see `Claude_Response`) or `Still open` (the answer did not settle it; a follow-up question exists). Only the maintainer's coordinating session edits the other columns, and it never changes or removes an answer the owner wrote. Team members report blockers in their hand-back.

## 12. Releases: `NFL/maintainer/releases/`

`RELEASES.md` is the release register. From 3.001 the workbook is a GitHub Release asset rebuilt on every publish (§13.5), and the register records each design version with the run that first published it. The 2.001 workbook (`NFL-Analysis-2.001.xlsx`) stays there unchanged for the record; its working copies are in `NFL/maintainer/archive-2.x/`. Versions 1.001 to 1.006 were released from an earlier, separate repository and are listed for the record only.

## 13. The generated workbook (design generation 3.x)

**Why.** The first refresh of the 2.001 workbook was still running after five minutes: Power Query re-scoring 180,000 rows in Excel is too slow. From 3.001 the pipeline builds the finished workbook itself, on GitHub, every time it publishes. The workbook holds **values only**: no Power Query, no formulas, no connections, no macros, nothing to refresh. Scoring is changed by editing `02-config/` on GitHub (§8); the next run rebuilds the workbook.

### 13.1 Command

`python -m nflpipe export [--data-dir DIR] [--out FILE] [--tables-dir DIR]`, run from `03-pipeline/`. Defaults: `--data-dir ../04-data`, `--out ../.work/workbook/NFL-Analysis.xlsx`; `--tables-dir` has no default (off).

- Reads **only** the published files in `--data-dir` (§5). It never downloads anything and never changes `04-data`.
- Refuses (exit 1) when `status.csv` `data_contract_version` is missing or is not the version the exporter understands (today `1`), naming both values.
- Exit codes: `0` written; `1` error (message names the cause; no partial file is left at `--out`).
- **Standard library only** (by design): the file is written with `zipfile` and XML text. Test code may use `openpyxl` to read it back.
- **Deterministic:** the same `04-data` gives byte-identical output with the same Python build (verified across Python 3.11 and 3.13 here; a different zlib library could in principle compress differently, which changes the bytes but never a value). Time stamps inside the file come from `status.csv` `generated_utc`, never from the clock; zip entries use a fixed date and a fixed order.
- Runs in well under 5 minutes on a GitHub runner for the full window.
- **`--tables-dir DIR`** (from tables version `1`, §13.6): the same run also writes `DIR/NFL-PlayerGames.csv` and `DIR/NFL-SeasonTotals.csv`, the values of the `PlayerGames` and `SeasonTotals` sheets. Both files and the workbook come from one pass over one row generator, so they cannot differ. Without the option no CSV is written and the workbook's bytes are the same. Each file is written under a temporary name and renamed into place after the workbook is complete; on error (exit `1`) no partial file is left in `DIR` and an earlier file there is kept.
- **`python -m nflpipe refresh-workbook [--out FILE]`** writes the small workbook of §13.6, with its six Power Query queries and the `Compare` sheet (default `--out ../.work/workbook/NFL-Analysis-Refresh.xlsx`). It reads no data. Exit codes: `0` written; `1` error (message names the cause; no partial file at `--out`; the file is written under a temporary name and renamed). Deterministic: the same code and the same `.m` text give the same bytes. The workflows rebuild it on every publish (§13.5), so republishing it changes nothing unless the generator, the `.m` text or `TABLES_VERSION` changed (§13.6).

### 13.2 Sheets, in this order

| Sheet | Contents | Excel table |
|---|---|---|
| `About` | Title; workbook version (`3.002`); a line naming each league column (`FF_<League>`) and saying which leagues are scored; when the latest season is `in_progress` (`seasons.csv`), a line saying the latest week may still be incomplete; data through (`latest_season`, `latest_week`, `latest_season_type` from `status.csv`); generated (UTC); pipeline and data contract versions; gates passed / warned / failed; the data source and licence lines from `status.csv` (`data_source`, `data_license`) with the nflverse and licence addresses; where the latest file is (§13.5); how to change scoring (edit `NFL/02-config/` on GitHub, link to `NFL/03-pipeline/AUTOMATION.md`); one line per sheet saying what it holds. Two columns: item, value. | none |
| `PlayerGames` | One row per row of every `player_week/player_week_<season>.csv`, **newest first**: season descending, week descending (so a season's playoff weeks come before its regular season), then the published order within a week. Columns: `season, week, season_type, player_display_name, position, team, opponent_team`, then `FF_<League>` for each Active league (`config/leagues.csv` order, so the order is set in the config; values from the `scored/scored_<season>.csv` row with the same key, found by **column name**, never by position), then `player_id, position_group, fantasy_points, fantasy_points_ppr`, then every metric column of `player_week` in its file order. | `tblPlayerGames` |
| `SeasonTotals` | One row per `season, season_type, player_id`. Columns: `season, season_type, player_display_name, position, team, games`, then for each Active league `FF_<League>_total` and `FF_<League>_avg`, then `player_id`. `player_display_name`, `position` and `team` come from the player's last game in that season and season type (highest week; ties keep the later published row); `games` counts rows; `_total` is the sum rounded half away from zero to `RoundDecimals` (§4); `_avg` is `_total / games` rounded the same way. Sorted newest season first, `REG` before `POST`, then by the first Active league's total, highest first, then `player_id`. | `tblSeasonTotals` |
| `Leagues`, `Scoring`, `Bonus` | `config/leagues.csv`, `config/scoring_weights.csv`, `config/bonus_rules.csv` exactly as published: the rules these scores were made with. A note row above each table says: to change them, edit the file in `NFL/02-config/` on GitHub. | `tblLeagues`, `tblScoring`, `tblBonus` |
| `Checks` | `checks/gates.csv` | `tblGates` |
| `Dictionary` | One row per column of `PlayerGames`, in its order: the identity and `FF_<League>` columns described by the exporter (a league's description comes from `config/leagues.csv`), then the rows of `dictionary.csv` | `tblDictionary` |

### 13.3 Cell rules

- A CSV value that parses as a number is a **number cell** (whole numbers stay whole). A blank CSV value is an **empty cell** (no cell written). Everything else is a **text cell**.
- Identity columns (`player_id`, `season_type`, names, positions, teams) are always text, even if a value looks numeric. `season` and `week` are numbers.
- **Text is never a formula.** Text is written as a typed string cell, so a value that starts with `=`, `+`, `-` or `@` stays text. Upstream names are untrusted data.
- Characters XML 1.0 does not allow are removed; text longer than 32,767 characters (Excel's cell limit) is an error, not silently cut.
- Every table has a header row, AutoFilter, and a frozen header row. `PlayerGames` and `SeasonTotals` also freeze through `player_display_name`. Column widths are set for readability; number formats show whole numbers without decimals and fantasy points with `RoundDecimals` places.
- Every input value is validated before it reaches the file: numbers must be finite (`nan`, `inf` and values Excel cannot store are errors naming the file, row and column); `status.csv` `generated_utc` must be an ISO 8601 UTC time stamp; text that becomes a table column name or a header must be unique after Excel's own normalisation (case-insensitive, whitespace collapsed) and at most 255 characters; text longer than 32,767 UTF-16 code units is an error. Blank lines in a CSV are ignored everywhere. Scored values are matched to `player_week` rows by key and column name, and a `scored` file whose keys or leagues do not match is an error.
- The workbook carries no theme part and no style refers to a theme colour, so nothing depends on one.
- Limits are checked before writing: a sheet with more than 1,048,575 data rows or 16,384 columns is an error. (The rolling ten-season window is about 180,000 rows.)
- **Cell references (from design version 3.002).** In the data rows of `PlayerGames` and `SeasonTotals`, a cell that directly follows the previous written cell of the same row is written without its `r` attribute. The first written cell of every row, and the first written cell after a blank (omitted) cell, keep `r`. Every `<row>` keeps its `r`. Header rows and the small sheets keep `r` on every cell. The `r` attribute is optional in the ECMA-376 schema (`CT_Cell`). The readers tested (openpyxl, LibreOffice, pandas and python-calamine) place a cell without it in the column after the previous cell, so every value stays in the same cell; desktop Excel was confirmed by opening the 3.002 file with no repair message. On the real ten-season data this cut the file from 40,018,688 to 8,432,121 bytes (about 8 MB) and the `PlayerGames` XML from 409 MB to 240 MB, with no value changed (measured 2026-11-21).

### 13.4 Versions

- **Workbook design version** `3.002`: a constant in the exporter, shown on `About` and in the file properties (Title `NFL-Analysis 3.002`). 3.001 wrote `r` on every cell; 3.002 omits it as §13.3 says, and nothing else changes. It changes only when the workbook's design changes (sheets, columns, rules), not when the data changes.
- **Data version** is the `run_id` and "data through" of the `status.csv` it was built from, shown on `About`.
- File properties carry no personal data: author `NFL-Analysis pipeline`.

### 13.5 Publication: three or four release assets

- The workbook is **not committed to git**: a file of about 8 MB (design 3.002; 3.001 was about 38 MB; measured 2026-11-21 for 2017–2026; it grows with the window) rebuilt every week would grow the repository by hundreds of megabytes a season (more than a gigabyte at the 3.001 size).
- The 2.x Power Query workbooks are retired and no longer published in this repository.

The workbook, the two table files and (while the switch below is on) the refresh workbook are not committed to git. They are assets of one release, tag `nfl-workbook` (a pre-release, never "Latest", so it does not pose as a software release), at addresses that never change:

| Asset | Built by | Stable address (`https://github.com/wes-blue/sports-analysis/releases/download/nfl-workbook/<name>`) |
|---|---|---|
| `NFL-Analysis.xlsx` | `python -m nflpipe export --data-dir DIR --out FILE --tables-dir DIR2` | `.../NFL-Analysis.xlsx` |
| `NFL-PlayerGames.csv` | the same call (`--tables-dir`) | `.../NFL-PlayerGames.csv` |
| `NFL-SeasonTotals.csv` | the same call (`--tables-dir`) | `.../NFL-SeasonTotals.csv` |
| `NFL-Analysis-Refresh.xlsx` (only while the switch is `"true"`; about 48 KB) | `python -m nflpipe refresh-workbook --out FILE` | `.../NFL-Analysis-Refresh.xlsx` |

**Publish switch.** The workflow-level `env` value `PUBLISH_REFRESH_WORKBOOK` (a string, `"true"` or `"false"`, the same in `nfl-pipeline-weekly.yml` and `nfl-pipeline-monthly.yml`; any other value stops the step) decides whether the refresh workbook is published. It shipped as `"false"` until the refresh workbook was confirmed in desktop Excel on 2026-11-23, and is `"true"` since.
- `"false"`: the refresh workbook is neither built nor uploaded. "Missing", the swap, the address checks and the notes cover the three other assets, and the notes list three. A copy of `NFL-Analysis-Refresh.xlsx` already on the release is neither deleted nor replaced. The refresh workbook's temporary asset, if a dead run left one, is still removed.
- `"true"`: all four assets. A release that holds three counts the refresh workbook as missing, so the next run builds and publishes all four with no change to `TABLES_VERSION`.

**Freshness key.** The release notes end with `<!-- nfl-workbook-key: <run_id>|<pipeline_version>|<WORKBOOK_VERSION>|<TABLES_VERSION> -->`. `run_id` and `pipeline_version` are read from `NFL/04-data/status.csv`; `WORKBOOK_VERSION` and `TABLES_VERSION` are read as text from the lines `WORKBOOK_VERSION = "..."` and `TABLES_VERSION = "..."` in `nflpipe/export_xlsx.py` (never imported). Each field matches `[0-9A-Za-z._-]+`. A run compares the whole key with the line in the notes (followed by a space, so `1.2.1` is not a prefix match of `1.2.10`). A different key; any asset being published missing, in `starter` state or of size 0; or a temporary asset (`*.next.*`) left on the release by a dead run, means "build and publish all of them". `TABLES_VERSION` changes only when the column design of the two table files or the content of the refresh workbook changes; any change to `refresh_workbook.py`, `compare_sheet.py` or `pq/*.m` that changes the file must bump `TABLES_VERSION` (a test enforces it, section 13.6), and the bump is what carries the change to the release. The key had three fields up to 3.002; a release carrying a three-field key is always stale, so the first run after the tables were added republishes everything, whether or not the workbook asset exists.

**Build checks (before anything is uploaded).** The workbooks are zip files whose every member reads back (`testzip`) and that hold `xl/workbook.xml`; the finished workbook is at least 1,000,000 bytes, the refresh workbook (checked only while the switch is on) at least 5,000. Each CSV starts with the header `season,` (so no byte-order mark), and has at least 1,000,000 bytes and 1,000 lines (PlayerGames) or 100,000 bytes and 100 lines (SeasonTotals). Any failed check removes every built file, turns the run red and uploads nothing.

**Safe swap.** 1) Remove any leftover temporary asset of a dead run (all four temporary names, whatever the switch says). 2) Upload each file under a temporary name (`NFL-Analysis.next.xlsx`, `NFL-PlayerGames.next.csv`, `NFL-SeasonTotals.next.csv`, and `NFL-Analysis-Refresh.next.xlsx` while the switch is on): an upload is tried three times, and `--clobber` is never used on a live asset. 3) Verify **every** temporary asset (`state` `uploaded`, size equal to the local file) before any live asset is touched; on any failure every temporary asset is removed and the live assets are untouched. 4) For each asset, back to back: delete the live asset (none to delete for an asset that is new), rename the temporary one to the stable name (five tries). A reply to a delete or a rename can be lost although the server did the work: before a delete is declared failed the release's assets are listed again, and if the old asset is gone the delete counts as done; after a refused rename the assets are listed again, and if the new asset already has the stable name the rename counts as done. If the rename really failed, upload the file again under the stable name with `--clobber` (nothing is left to overwrite). A failed pair is recorded and the other pairs still run. For each asset the stable address answers "not found" for about a second, between the delete and the rename. 5) Ask for each public address with a ranged request (`curl -sL --max-time 20 -r 0-0`, five tries with waits of 5, 10, 15 and 20 s, none after the last); 200 or 206 passes. The worst case, if no address answers, is 4 assets × (5 × 20 s + 50 s) = 600 s, a third of the publish step's 30-minute limit. 6) Only if steps 4 and 5 had no failure, edit the release notes: a line per published asset with its address, the data lines and the key. A failure in any step turns the run red and opens or comments on the alert issue; the notes keep the old key, so the next run builds and publishes again.

**Runs.** The same three workflow steps (decide, build, publish) run after a PUBLISH, after a SKIP (reads only when every asset being published is current and no temporary asset is left), and for the `workbook_only` dispatch, which also rebuilds the two table files (and the refresh workbook while the switch is on). They never run on a dry run, off `main`, or for the monthly heartbeat. The 7-day run artifact `workbook-<run_id>-<attempt>` holds the files that were built.

### 13.6 The published tables and the refresh workbook

**Why.** Some people want to refresh in Excel instead of downloading a new workbook. Re-scoring in Excel is too slow (§13), so Excel refreshes only the finished tables the pipeline already scored: two plain CSV files, and a small workbook whose Power Query queries load them together with the four matchup tables (§5.6) and which compares two teams.

**The two tables** (written by `export --tables-dir`, §13.1):

| File | Same values as | Columns |
|---|---|---|
| `NFL-PlayerGames.csv` | the `PlayerGames` sheet (§13.2) | the sheet's columns, in its order: `season, week, season_type, player_display_name, position, team, opponent_team`, one `FF_<League>` per Active league, `player_id, position_group, fantasy_points, fantasy_points_ppr`, then every metric column |
| `NFL-SeasonTotals.csv` | the `SeasonTotals` sheet (§13.2) | `season, season_type, player_display_name, position, team, games`, then `FF_<League>_total` and `FF_<League>_avg` per Active league, `player_id` |

- The header row is the sheet's header row, and rows are in the sheet's order (§13.2). The columns follow the config (leagues) and the data (metrics), so a reader must pick columns by name.
- A field holds exactly the text the sheet cell shows: numbers as in `04-data` or the rounded sums (`.` decimal mark, no thousands separator, no scientific notation added), a blank cell as an empty field, text unchanged. The same characters XML 1.0 forbids are removed as in the workbook (§13.3). Every error that stops the workbook (non-finite numbers, text over 32,767 UTF-16 code units, unmatched scored rows) stops the CSV export too.
- **Encoding:** UTF-8 **without** a byte order mark. Records end with LF only: the writer never emits CRLF, and a CR is never a record terminator. RFC 4180 quoting: a field is quoted only when it holds a comma, a double quote, a CR or an LF (a field with a line break is always quoted, so a reader sees one field; a double quote inside is doubled). A CR can therefore appear only inside such a quoted field, and only if the source text holds one (none does today). No gzip.
- Text is data: a field is never prefixed or escaped for spreadsheets. To read the files in Excel use Data > From Text/CSV (file origin UTF-8), the Get Data > From Web guide in `NFL/05-excel/README.md`, or the refresh workbook; not a double click.
- **`TABLES_VERSION`** (`"2"`) is a constant in `nflpipe/export_xlsx.py`, on its own line after `WORKBOOK_VERSION`. It changes when the column design of the two files or the content of the refresh workbook changes, not when the data or the leagues change.

  | Tables version | What changed |
  |---|---|
  | `1` | The two CSV files, and a refresh workbook with two queries and the sheets `Start`, `PlayerGames` and `SeasonTotals` |
  | `2` | The refresh workbook gains the `Compare` sheet, its helper sheet `Lists` and four queries for the matchup tables. The two CSV files, the two older queries and their tables are unchanged |

- Publication (the same release as the workbook, §13.5): asset names `NFL-PlayerGames.csv` and `NFL-SeasonTotals.csv`, addresses `https://github.com/wes-blue/sports-analysis/releases/download/nfl-workbook/<name>`. Like the workbook they are release assets, not files in git.

**The refresh workbook** (`python -m nflpipe refresh-workbook`): file `NFL-Analysis-Refresh.xlsx`, about 48 KB at tables version `2`. **The file carries no data and does no scoring**: it holds six empty tables that Excel fills on Refresh All, and formulas that compare two teams from four of them.

**Sheets, in this order.** The workbook opens on `Compare`.

| Sheet | Contents |
|---|---|
| `Start` | What to click, in plain words: Data > Refresh All; connect as Anonymous every time Excel asks (once or more for each of `https://github.com/` and `https://raw.githubusercontent.com/`); answer Public to a privacy question; how to pick a game or two teams; how to refresh one table only, and that `Compare` needs all four small tables refreshed; that `ESPN_League` is one league's own scoring and not ESPN's standard scoring; the data source and licence line; the tables version |
| `Compare` | Team A beside Team B (below) |
| `Lists` | Helper cells for `Compare`: the drop-down lists, the picked teams and the lookups. Nothing to fill in |
| `PlayerGames`, `SeasonTotals` | The two release files above |
| `Upcoming`, `TeamGames`, `TeamSeason`, `TopPlayersVsOpp` | `matchup/upcoming.csv`, `team_games.csv`, `team_season.csv` and `top_players_vs_opp.csv` (§5.6) |

**The six queries and their tables**
- As Excel does for a query loaded to a table, sheet, table and query have one name. Each query is the text of `nflpipe/pq/<name>.m` and reads exactly one address: the release asset for `PlayerGames` and `SeasonTotals`, and `https://raw.githubusercontent.com/wes-blue/sports-analysis/main/NFL/04-data/matchup/<file>.csv` for the four others.
- Every query uses `Web.Contents` (the only option is `[Timeout = #duration(0, 0, 10, 0)]`, because the 38 MB PlayerGames file can take longer than the 100-second default; no headers, credentials or query string) and `Csv.Document` (`Delimiter = ","`, `Encoding = 65001`, `QuoteStyle.Csv`), promotes the headers, turns blank into null, and types the columns **by name** (`en-US` culture): the listed whole-number and text columns, and every other column as a number.
  - `PlayerGames` and `SeasonTotals`: `season` and `week` (`games` in SeasonTotals) are whole numbers, and the identity columns are text.
  - The four matchup tables: a test states the intended type of each of their 86 columns. Dates, times, `game_id`, `label` and `key` are text; scores, weeks, counts and ranks are whole numbers; points and averages are decimals.
- **Before the first refresh** each table holds a header row and an empty row. For `PlayerGames` and `SeasonTotals` the header names only columns that every build has, and Excel lays the table out to the query's real columns on refresh. For the four matchup tables it is the full published header, taken from the constants in `matchup.py`, because the formulas of `Compare` must find every column at once.
- **Structure, as Excel writes it for query tables.** The table name, the query name, the `FillTarget` and the metadata item path `Section1/<name>` are the same word. `xl/workbook.xml` carries one hidden, sheet-scoped defined name per table, `ExternalData_<n>` (`1` `PlayerGames`, `2` `SeasonTotals`, `3` `Upcoming`, `4` `TeamGames`, `5` `TeamSeason`, `6` `TopPlayersVsOpp`; `localSheetId` = the zero-based sheet index), that equals the `name` of its `queryTable` part and the table's `ref`. Connections are named `Query - <name>`. Connection ids, table ids and query table names are unique.
- The Power Query package (DataMashup, MS-QDEFF) is written by the generator. Its package skeleton (`Package.xml`, content types, permission list: firewall on, public workbook group) is embedded as constants, and the permission-bindings block is empty, so Excel asks its privacy question itself. Nothing is read from the archived 2.x files.

**The `Compare` sheet** (written by `nflpipe/compare_sheet.py`). All points are `FF_ESPN_League`; offense is QB + RB + WR + TE + K, and D/ST stands beside it. The sheet itself says that the points use one league's own scoring and not ESPN's standard scoring. Points of the final score are called "real points".

*Picking.* The yellow cells are drop-downs, all empty in the published file: an upcoming game (`Upcoming[label]`), Team A and Team B (the 32 codes of §5.6), and who is at home (`Team A`, `Team B` or `Neutral site`). When both teams are filled they are used instead of the game. In a picked game Team A is the listed home team. Two picked teams with an empty home box show the tag `HOME TEAM NOT SET`. The home box changes only the tags and the box around the home and away rows, never a number.

| Block | What it shows | Source |
|---|---|---|
| A | Per team: W-L-T, and the average offense scored, offense allowed and D/ST scored over eight groups of games (all, home, away, neutral, last 3, last 5, the latest season, the seasons before it), then season by season with a line chart. Playoffs included. The season table has 12 rows; a longer window would show its latest 12 | `TeamGames` |
| B | Head to head: all meetings on file, and those with Team A at home, away and at a neutral site, with W-L-T and the average real points, offense and D/ST; then each meeting, newest first, with its date and "Week 12" or, in the playoffs, "Wild card", "Divisional round", "Conference championship" or "Super Bowl". The list has 24 rows; a line below it says how many older meetings are not shown, and the averages count them all | `TeamGames` |
| C | Offense v defense by position: what one team scores per game, what the other allows, the league average and the rank (1 = allows the most; 1 to 8 green, 25 to 32 red). Regular season only. In the Offense and D/ST rows the team values are calculated from `TeamGames`, so the same average never shows two values on the sheet; the position rows, every league average and every rank come from `TeamSeason` | `TeamSeason`, `TeamGames` |
| D | The top 3 players per position and team in these meetings, by total points, with games and average | `TopPlayersVsOpp` |

*States of the data.* Outside the chart's helper cells on `Lists`, no cell shows an error value. The status line (`B11`) shows the first of these that applies:
1. None of the four matchup tables has rows, or only some of the three points tables have: refresh, and wait until it has finished.
2. `Upcoming` has rows but the points tables have none: wait if a refresh is running; choose Refresh All again if Excel showed an error; if nothing changes, the tables are empty at the source (§5.6).
3. Only one of the two team boxes is filled.
4. The picked game is no longer in the list.
5. Nothing is picked, or there are no upcoming games on file.
6. The same team is picked twice.
7. Otherwise: the season and week the data runs through, and the colour key. Orange marks a small sample: fewer than 5 games in block A, 3 meetings in the head-to-head rows and 2 games for a player.

- **A meeting without a final score** shows "no score yet". It is not counted in W-L-T or in the averages of real points; a note says so, and that its D/ST points are not complete.
- **Block C** uses the latest season in which both teams and the league have a row in `TeamSeason`, and its heading names that season.
- **Season names come from the data,** never from fixed text: the first season in the headings, and the groups "Season 2026 (latest)" and "Seasons before 2026".
- **A pair that never met** shows "No meetings on file (2017 to now).", with the first season of the data.
- **D/ST across 2025.** A line under the season table says not to compare D/ST points from before 2025 with those since 2025 (§5.6), and the note under the groups of games says that D/ST averages there mix both.

*Formulas.*
- Classic functions with structured references only: no array formulas, no function that needs the `_xlfn` prefix, nothing volatile (`OFFSET`, `INDIRECT`, `TODAY`, `NOW`).
- Every column a formula names is in that table's published header; a test checks each one.
- Every formula cell stores the value it has before the first refresh, and `fullCalcOnLoad` makes Excel calculate when it opens the file.
- `Compare` prints in landscape, one page wide; `Start` prints on one landscape page.

**Versions and bytes**
- Deterministic (fixed time stamp and zip order, ids derived from names); author and last modified by `NFL-Analysis pipeline`; no path, user name or machine name in any part.
- It is the same file for every data version: while the publish switch is on (§13.5) the workflows rebuild it on every publish and replace the asset with identical bytes. The workflows reject a file under 5,000 bytes.
- **Any change to the content of the refresh workbook must bump `TABLES_VERSION`**, and the new version's digest is added to `REFRESH_PINS` in `tests/test_tables.py`; the entries of older versions stay. A test builds the file and compares the SHA-256 of every part's name and uncompressed bytes with the pin for the current `TABLES_VERSION`; it fails with a message telling the developer to bump the version. (Compression is left out of the digest because it can differ between zlib builds.) The content comes from `refresh_workbook.py`, `compare_sheet.py`, `pq/*.m` and the headers, teams and positions in `matchup.py`.
- The parts of the two older queries (query text, tables, query tables, connections 1 and 2) are byte-identical to tables version `1`; a test keeps them so.

**What is checked, and where**
- The tests check the package structure and compare every formula cell of `Compare` with an independent calculation from the CSV files, for made-up tables that hold every state above and for the published files. When LibreOffice is installed, it recalculates the same workbooks for the same comparison. LibreOffice ignores the queries.
- **Tables version `1` was confirmed in desktop Excel on 2026-11-23** (Microsoft 365, Windows), with that exact file (14,375 bytes, two queries): it opened with no repair message, and Refresh All loaded both tables from the published files, 180,302 and 24,251 rows including the header, seasons 2017 to 2026, in under two minutes (about 30 seconds the second time).
- **That result does not cover tables version `2`.** Only desktop Excel can show that the file opens without a repair message, that all six queries refresh, how often Excel asks to connect (it may be more than once for each address), that the drop-down, the chart and the formulas follow a refresh, and how long it takes. The result for each version is recorded with its release in `NFL/maintainer/releases/RELEASES.md`.
