# NBA data files

Written by the pipeline. Never edit them by hand: the next update replaces them.

| File | Holds |
|---|---|
| `player_seasons.csv` | Player averages, 10 seasons |
| `player_months/player_months_<season>.csv` | Player averages by month, one file per season |
| `player_games/player_games_<season>.csv` | Every player's single games, one file per season |
| `player_form.csv` | This season: last 5, 10 and 20 games, home and away, days of rest |
| `team_seasons.csv`, `team_months.csv` | Team statistics, 10 seasons |
| `team_form.csv` | The same splits as `player_form.csv`, for teams |
| `team_games.csv` | Every final game of the 10 seasons, once for each team, with the team's totals |
| `defense_by_position.csv` | What each team allows to guards, forwards and centers |
| `upcoming_games.csv` | The next 7 days, with both teams' records, form and rest |
| `schedule.csv` | All games of this season, played or not |
| `fantasy_players.csv` | Every player on a roster: team, games missed in a row, and what to expect per game |
| `player_history.csv` | The same players' totals this season and over the past 3, 5 and 9 seasons: overall, home, away and against each team |
| `seasons.csv`, `teams.csv` | Lists for lookups |
| `status.csv` | When the data last changed and which day it runs through. A run that finds nothing new leaves it as it is. |
| `sources.csv` | The source files used |
| `known_gaps.csv` | Games where the source is wrong or incomplete, and what was done |

A season is named by the year it ends: 2027 is 2026-27. Positions are the source's labels, and some are debatable: Victor Wembanyama, Domantas Sabonis and Anthony Davis are listed as forwards, for example. [`TABLES.md`](../../../00-Governance/TABLES.md) explains every column.

Data: SportsDataverse ([sportsdataverse.org](https://sportsdataverse.org)), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), originally from ESPN, modified here. See [`DATA-LICENSE.md`](../../../../DATA-LICENSE.md#nba-data).
