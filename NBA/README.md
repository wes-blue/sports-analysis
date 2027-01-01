# NBA

AI: read AGENTS.md, then 00-Governance/HANDOFF.md, before you do anything.

NBA statistics for ten seasons. They update daily on GitHub from October to June, less often in summer, and load into an Excel workbook.

## Status

The [data files](20-Projects/nba-pipeline/data/) update by themselves. Workbook 1.007.01 is new: on the Fantasy sheet, a name can now be dragged, or cut and pasted, without breaking the formulas. This version has no test in desktop Excel yet. In 1.007.00, all sheets passed that test but Tonight Milestones and four of the five Draft sheets, which have none yet. What comes next stands in the [plan](00-Governance/PLAN.md). [`status.csv`](20-Projects/nba-pipeline/data/status.csv) shows how recent the data is.

## The workbook

**[Download NBA-Analysis-1.007.01.xlsx](https://github.com/wes-blue/sports-analysis/raw/main/NBA/30-Deliverables/NBA-Analysis-1.007.01.xlsx)** (about 1.7 MB, no data inside). It needs desktop Excel 2019 or newer, or Microsoft 365, on Windows.

1. Open it. If Excel shows a yellow bar, click **Enable Editing**, then **Enable Content**.
2. On the **Data** tab, click **Refresh All**. Do this whenever you want the newest data.
3. The first time, Excel asks how to connect: choose **Anonymous**, then **Connect**.
4. If Excel asks about privacy levels, choose **Public** for each entry and click **Save**.

| Sheet | Shows |
|---|---|
| Start | Whether the data is up to date, the settings, and what each sheet is for |
| Player | Recent form against the season average, the next opponent's defense, past seasons and the latest games |
| Matchup | Two teams: who has the edge in each statistic, their past meetings since 2017-18, then every number, and what each allows to guards, forwards and centers |
| Matchup Props | Every player of the two teams in a game, by position: 12 statistics, fantasy points, efficiency and true shooting % this season and in past seasons, at home, away and against this opponent, next to the team's and the NBA's average. Three views. |
| Milestones | The main players of a game: for each statistic ten steps, such as 20+ points, and how often the player reached each one. Marked: the step of the average, and a safer one. |
| Tonight | Every player who plays on a day: averages, recent form and what the opponent allows to the position. One list with the best first, or game by game. |
| Tonight Milestones | The same table, and to the right of it one line of steps for every player, such as 20+ points in 7 of 10 games, for the statistic you pick |
| Props | Up to 12 players, each with a statistic and a number of yours: how often they reached it this season, lately and against the opponent |
| Trends | Up to three players or teams over ten seasons, one of them game by game and month by month. Filters for home or away, opponent, starts and results. |
| Fantasy | Your fantasy team in a points league: nights with empty lineup slots, whom to drop, and whom to add |
| Draft | For the live draft: type your picks and the players others took, and see the best players left, in one list from any NBA team and in one only from teams you don't have yet |
| Draft Teams | All 30 NBA teams with their three best players left, the teams you don't have first |
| Draft Positions | The best guards, forwards and centers left, and where a position gets thin |
| Draft History | The best players left: fantasy points and share of games played in four seasons |
| Draft Nights | On which nights your players play, for two weeks |
| Dictionary | What the short names, the marks and the columns of the data sheets mean |

Yellow cells are the ones to change. Sheets with a red tab only inform: Draft Teams, Draft Positions, Draft History, the Dictionary, and the data, one table each, for your own PivotTables.

**Your own fantasy points:** type them on the Fantasy sheet and pick **My own points** right above them, at "Points that count". Then every sheet counts with them. After typing other points, click **Refresh All** once.

**Draft day:** click **Refresh All** before the draft starts. A last name is enough if only one player fits it; a name turns red if it is unknown, entered twice, or fits several players. The other four draft sheets read the names from Draft, so you can delete any of those four, but keep Draft.

What you type stays in your copy of the file. A new version starts empty: copy your yellow cells over.

If a message about privacy or `Formula.Firewall` keeps coming back: **Data**, **Get Data**, **Query Options**, **Current Workbook**, **Privacy**, choose **Ignore the Privacy Levels**, then refresh again. Everything this workbook reads is public.

## What it covers

- Player statistics by season and by month, and recent form
- Team statistics, pace and recent form
- Every game's final score and both teams' totals, ten seasons
- What each team allows to guards, forwards and centers
- Every player's single games, ten seasons
- Every current player's totals against each opponent, at home and away: this season and the past 3, 5 and 9
- This season's full schedule, and the upcoming games
- Every team's current players, with what to expect per game and games missed in a row
- Fantasy points, scored with a [file of scoring values](20-Projects/nba-pipeline/config/fantasy_scoring.csv)
- Ten seasons: 2017-18 to 2026-27 today, moving forward one season each October

[`00-Governance/TABLES.md`](00-Governance/TABLES.md) defines every table and column.

## Folders

| Folder | Holds |
|---|---|
| [`00-Governance/`](00-Governance/) | The plan, handoff and table definitions |
| [`05-Archived/`](05-Archived/) | Replaced versions |
| [`10-Assets/`](10-Assets/) | Files that support testing and checking |
| [`20-Projects/`](20-Projects/) | Code, tests, settings and the published data |
| [`30-Deliverables/`](30-Deliverables/) | The current workbook |

## Data credit

Data: SportsDataverse ([sportsdataverse.org](https://sportsdataverse.org)), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The data originally comes from ESPN. See [`DATA-LICENSE.md`](../DATA-LICENSE.md#nba-data).

This is a non-commercial project. It is not affiliated with or endorsed by the NBA, ESPN or SportsDataverse.
