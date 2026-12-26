# NBA

AI: read AGENTS.md, then 00-Governance/HANDOFF.md, before you do anything.

NBA statistics for ten seasons. They update daily on GitHub from October to June, twice a month in summer, and load into an Excel workbook.

## Status

The [data files](20-Projects/nba-pipeline/data/) update by themselves. The workbook works in desktop Excel; a refresh took about 15 seconds. New sheets for player props and fantasy leagues are planned: see the [plan](00-Governance/PLAN.md). [`status.csv`](20-Projects/nba-pipeline/data/status.csv) shows how recent the data is.

## The workbook

**[Download NBA-Analysis-1.000.00.xlsx](https://github.com/wes-blue/sports-analysis/raw/main/NBA/30-Deliverables/NBA-Analysis-1.000.00.xlsx)** (about 0.1 MB, no data inside). It needs desktop Excel 2019 or newer, or Microsoft 365, on Windows.

1. Open it. If Excel shows a yellow bar, click **Enable Editing**, then **Enable Content**.
2. On the **Data** tab, click **Refresh All**. Do this whenever you want the newest data.
3. The first time, Excel asks how to connect: choose **Anonymous**, then **Connect**. It can ask once for `raw.githubusercontent.com` and once for `github.com`.
4. If Excel asks about privacy levels, choose **Public** for each entry and click **Save**.

| Sheet | Shows |
|---|---|
| Player | Recent form against the season average, the next opponent's defense, past seasons and the latest games |
| Matchup | Two teams side by side, and what each allows to guards, forwards and centers |
| Trends | Up to three players or teams over ten seasons, and one of them month by month |

Yellow cells are the ones to change. The other sheets hold the data, one table each, for your own PivotTables.

If a message about privacy or `Formula.Firewall` keeps coming back: **Data**, **Get Data**, **Query Options**, **Current Workbook**, **Privacy**, choose **Ignore the Privacy Levels**, then refresh again. Everything this workbook reads is public.

## What it covers

- Player statistics by season and by month, and recent form
- Team statistics, pace and recent form
- What each team allows to guards, forwards and centers
- Every player's single games, ten seasons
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
