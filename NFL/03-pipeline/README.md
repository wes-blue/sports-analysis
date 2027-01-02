# 03-pipeline: the `nflpipe` Python pipeline

`nflpipe` turns public NFL statistics into scored fantasy-football tables. It downloads the weekly player and team statistics, schedules and play-by-play that [nflverse](https://github.com/nflverse/nflverse-data) publishes, derives long-touchdown counts and one team defense / special teams (D/ST) row per team-game, scores every league defined in [`../02-config/`](../02-config/), checks the result with 13 gates, and publishes plain CSV files to [`../04-data/`](../04-data/). The `export` command then turns those files into one finished, values-only Excel workbook (nothing to refresh), and `refresh-workbook` writes a second, small workbook that loads the published files in Excel and compares two teams. Both are described in [`../CONTRACTS.md`](../CONTRACTS.md) section 13. Every file format is defined in [`../CONTRACTS.md`](../CONTRACTS.md).

**Where it runs.** On GitHub. Scheduled GitHub Actions workflows run the pipeline during the season, after every change to `NFL/02-config/` on `main`, and once a month, and commit what it publishes. Nobody needs Python on their own computer to use the data or to change the scoring rules. How the workflows work, and what to do when one turns red, is in [`AUTOMATION.md`](AUTOMATION.md). This page is for developers: what the code does, how to run it and how to test it.

**Data licence.** The published data is derived from nflverse data, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The attribution and the list of changes are in [`/DATA-LICENSE.md`](../../DATA-LICENSE.md). Every publish also records the source and licence in `04-data/status.csv` (keys `data_source` and `data_license`).

## Layout

```
NFL/
  02-config/            scoring rules and settings (input; CONTRACTS.md section 1)
  03-pipeline/          this folder
    nflpipe/            the package (standard library only); nflpipe/pq/ holds the query texts of the refresh workbook
    tests/              pytest suite, offline (a fabricated miniature nflverse in tests/miniverse.py)
    tools/              write_fixture_contracts.py
    AUTOMATION.md       how the GitHub Actions workflows run it
    checks/             fixed-rule code checks (see checks/README.md)
    pytest.ini, requirements-dev.txt
  04-data/              what the pipeline publishes (output; never edited by hand)
  06-qa/fixtures/       expected values the gates compare with
  06-qa/evidence/       ESPN pages the fixtures were taken from
  .work/                git-ignored scratch: download cache, staging folder, last-run report
```

| Module | Job |
|---|---|
| `__main__.py` | Command dispatcher (`run`, `check`, `resolve`, `watchdog`, `export`, `refresh-workbook`, `version`) |
| `config.py` | Reads and checks `02-config`; resolves the season window |
| `http.py` | Downloads with retries, proxy and certificate support, and the cache |
| `ingest.py` | Reads the nflverse CSV files (only the columns needed) |
| `derive.py` | One pass over play-by-play (long touchdowns, defensive scores); team D/ST rows |
| `scoring.py` | League scoring (`../CONTRACTS.md` section 4), the arithmetic of the verified 1.x engine |
| `matchup.py` | Builds the four matchup tables of `../CONTRACTS.md` section 5.6 (team games, team seasons, top scorers per opponent, upcoming games) |
| `workbook_data.py` | Builds and checks the three workbook data files of `../CONTRACTS.md` section 5.7 (player games, schedule with spreads and totals, about) |
| `publish.py` | Writes CSV files deterministically; copies changed files into `04-data`, all or nothing |
| `run.py` | The `run` command, step by step |
| `gates.py` | The 13 gates of `../CONTRACTS.md` section 6 and the check files they write |
| `matchup_gates.py` | The eight advisory checks of the matchup tables and `checks/matchup_gates.csv` |
| `check.py` | The read-only `check` command |
| `resolve.py`, `freshness.py` | The `resolve` command: is there new work for a scheduled run? |
| `watchdog.py` | The `watchdog` command: has a publish landed recently enough? |
| `export_xlsx.py` | The `export` command: writes the values-only Excel workbook from `04-data`, and with `--tables-dir` the two CSV tables |
| `refresh_workbook.py` | The `refresh-workbook` command: writes `NFL-Analysis-Refresh.xlsx`, a workbook without data whose six Power Query queries load the published files |
| `compare_sheet.py` | The sheets `Compare` (two teams side by side) and `Lists` of that workbook: formulas, drop-downs, formats and the chart |
| `pq/*.m` | The text of the six queries, one file each |

The version is `pipeline_version` in `nflpipe/__init__.py` (now **1.4.0**). By the project's versioning rule, a change to scoring arithmetic or to a derived-metric rule raises the middle number, as does a new published table, and a breaking change raises the first. Every publish records it in `status.csv` and `run_log.csv`; a new version makes the next run rebuild every season.

## How a run works

1. Read `02-config`. If a setting or a column is wrong, the run stops with `HOLD` before downloading anything.
2. Find the newest season nflverse has published ("Latest") and work out the window (`Latest-9` to `Latest`, 10 seasons). An `EndSeason` after the newest published season is clamped to it.
3. Choose the seasons to rebuild. `current` means the latest season, plus older seasons whose upstream files have a newer `Last-Modified` than `04-data/sources.csv` records, plus seasons not yet published. A changed config (compared after normalizing, so re-saving a file from Excel is not a change) or a new pipeline version rebuilds every season.
4. Build a complete candidate `04-data` in `../.work/stage/`: rebuilt seasons from nflverse, the other seasons copied unchanged. Then build the workbook data files and the matchup tables from the staged files of all seasons and the schedule, and check them.
5. Run the gates on the candidate.
6. Replace only the files whose content changed, all or nothing, with the index files written last.

Identical inputs give byte-identical files. The files that hold time stamps (`status.csv`, `run_log.csv`, `manifest.csv`, `checks/gates.csv`, `sources.csv`) are rewritten only when real data changed, so a run with nothing new makes no commit.

### Derived metrics

`../CONTRACTS.md` section 3 has the rules; in short:

- **Long touchdowns** (`pass_td_40` ... `rec_td_50`) per player-game, from play-by-play.
- **Team D/ST rows** (`player_id = DST_<TEAM>`), from `stats_team_week` and `games.csv`.
- **Points allowed** in three versions:
  - `dst_points_allowed`: the opponent's full final score.
  - `dst_points_allowed_excl_def` (new in 1.2.0): **ESPN's points allowed**, which the ESPN league's bands use. It is the opponent's final score minus the points the opponent's *defense* scored against this team's offense.
    - Subtracted: interception and fumble returns for a touchdown (a touchdown on a scrimmage play by the team without the ball), safeties on scrimmage plays, and two-point tries returned by the defense, all found in play-by-play.
    - Not subtracted: special-teams touchdowns, an offense recovering its own fumble in the end zone, and the extra point after a defensive touchdown.
    - The value is never below 0. It stays blank until the game has a final score and while play-by-play has no plays for the game.
    - Play-by-play is needed because `stats_team_week` puts defensive fumble-return touchdowns and an offense's own end-zone recoveries in the same column.
    - It reproduces the `PA` column of ESPN's game log for all ten 2026 weeks of the Arizona D/ST (`../06-qa/evidence/`).
  - `dst_points_allowed_excl_def_st`: the older reference figure (weight 0; not ESPN's rule).

All three are blank, never 0, until the game is final ("missing is never zero").

## Running it as a developer

Python 3.11 or later; nothing to install for the pipeline itself . Run every command from this folder, `NFL/03-pipeline`, so that `python -m nflpipe` finds the package. Default folders are found from the package's location, so the commands work in any clone. A full run takes about half a minute once the downloads (about 290 MB) are cached in `../.work/cache/`; a later run downloads a file again only when nflverse has published a newer one.

| Command | Does |
|---|---|
| `python -m nflpipe run --seasons all` | Rebuild every season in the window and publish |
| `python -m nflpipe run --seasons current` | Weekly refresh: latest season plus corrected older ones |
| `python -m nflpipe run --seasons 2025` or `--seasons 2023-2025` | Rebuild one season or a range |
| `python -m nflpipe run --seasons all --dry-run` | Everything except changing `04-data` |
| `python -m nflpipe check` | Read-only check of what is published (manifest hashes and the structural gates) |
| `python -m nflpipe resolve` | Print whether a scheduled run has work (`action=run` or `skip`) |
| `python -m nflpipe watchdog --max-age-hours N` | Fail when the last publish is older than N hours in season |
| `python -m nflpipe export` | Build the values-only Excel workbook from `04-data` (see below) |
| `python -m nflpipe refresh-workbook` | Write the small refresh workbook with the `Compare` sheet (see below) |
| `python -m nflpipe version` | Print `pipeline_version` |

On Windows use `py` in place of `python`.

| Option | Default | What it does |
|---|---|---|
| `--seasons` | `current` | `current`, `all`, a year, or a range such as `2017-2026`, inside the window |
| `--dry-run` | off | Do everything except change `--data-dir` |
| `--force` | off | Ignore the download cache and publish even when no data changed |
| `--trigger` | `manual` | Free text saved in `run_log.csv` (the workflows write `weekly`, `monthly` ...) |
| `--config-dir` | `../02-config` | The config files |
| `--data-dir` | `../04-data` | Where the published files go |
| `--fixtures-dir` | `../06-qa/fixtures` | Expected values for the gates |
| `--cache-dir` | `../.work/cache` | Download cache (git-ignored) |
| `--report-dir` | `../.work/last-run` | Gate results and a summary of the last run, written even on `HOLD` |

A run on your own computer publishes into your clone's `04-data`. On `main` the published data is the workflows' job, so commit only what they would commit, or leave publishing to them.

### Exit codes

| Code | `run` | `check` | `resolve` | `watchdog` |
|---|---|---|---|---|
| 0 | `PUBLISH`: changed files replaced | pass | `run` | healthy |
| 3 | `SKIP`: nothing changed, `04-data` untouched | | `skip` | |
| 4 | `HOLD`: a blocking gate failed, `04-data` untouched | a blocking check failed | | |
| 5 | | | | stale: no recent publish |
| 1 | error (no network, unreadable file ...), `04-data` untouched | | error | error |

Publishing is all or nothing: the run first proves it can write every file it will replace, writes the index files last, and puts back the old files from `../.work/publish-backup/` if anything fails part-way.

## Excel workbook export

`export` reads only the published files in `04-data` and writes one workbook with the standard library (no formulas, queries or connections). It never downloads anything and never changes `04-data`. It refuses a `status.csv` whose `data_contract_version` is missing or is not the one it understands.

```bash
python -m nflpipe export
python -m nflpipe export --data-dir ../04-data --out ../.work/workbook/NFL-Analysis.xlsx
```

Exit code `0` means the file was written; `1` means an error, with one line on stderr that names the cause (the file, line and column for a bad value) and no partial file at `--out`. The same data gives byte-identical output. The sheets and rules are in `../CONTRACTS.md` section 13. The workflows upload the file as a release asset; it is not committed.

What the export checks before it writes (any failure is exit 1 and nothing is replaced):

- **Scored values are matched by key and column name.** Each `scored_<season>.csv` row is found by `season, week, season_type, player_id` and each league by its `FF_<League>` column name, never by position. A scored file with a missing league or key column, or whose keys do not match its `player_week` file, is an error.
- **Column names are legal Excel table names:** unique once case and white space are ignored, at most 255 characters, and written identically in the header cell and the table definition (Excel's `_xHHHH_` escape is protected in both).
- **Numbers are finite and storable.** `nan`, `inf` and values outside about 1e-300 to 1e300 are errors, not text. League values must be plain numbers.
- **`generated_utc` must be an ISO 8601 UTC time stamp** such as `2026-01-02T03:04:05Z`; it is the only value that reaches the file properties.
- **Text** may be at most 32,767 UTF-16 code units; `week` must be a whole number and `season` must match the file name.
- Blank lines in any CSV are ignored.

`PlayerGames` is written newest first (season, then week, descending) with your leagues' `FF_` columns right after `opponent_team`; `SeasonTotals` is newest first, REG before POST, highest first league total first. Both freeze the header row and the columns through `player_display_name`. `Dictionary` has one row for every `PlayerGames` column. The design version is the module constant `WORKBOOK_VERSION`.

## The refresh workbook and its Compare sheet

`refresh-workbook` writes `NFL-Analysis-Refresh.xlsx` with the standard library. It reads no data and needs no network: the file holds six empty tables, each bound to a query, and the formulas of the `Compare` sheet. Excel fills the tables when the user chooses Data, Refresh All. The full description is in `../CONTRACTS.md` section 13.6.

```bash
python -m nflpipe refresh-workbook
python -m nflpipe refresh-workbook --out ../.work/workbook/NFL-Analysis-Refresh.xlsx
```

If you change it:

- **Raise `TABLES_VERSION`** in `export_xlsx.py` and add the new digest to `REFRESH_PINS` in `tests/test_tables.py`. A test fails until you do. The new version is also what makes the workflows replace the published file.
- **Leave the older entries and the two older queries alone.** `PlayerGames` and `SeasonTotals` are byte-identical to the first version, and a test keeps them so.
- **Use classic formulas only,** and name only columns that the published header has. The four matchup tables take their header from the constants in `matchup.py`; a new or renamed column there changes this workbook too.
- **Test it in desktop Excel before you publish it.** No test here runs Excel, and LibreOffice ignores the queries.

## Tests

```bash
python -m pip install -r requirements-dev.txt     # pytest, openpyxl and their exact dependencies; tests only
python -m pytest
```

The suite runs offline in a few minutes. `tests/miniverse.py` fabricates a two-season nflverse release (players, team stats, schedule, play-by-play) and installs it in place of the downloader, so `run`, `check` and every gate are exercised end to end without the network. `tests/test_evidence.py` checks that the ESPN fixtures carry the ESPN game log unchanged. `tests/test_workflows.py` checks the workflow files in `/.github/workflows/`; it needs PyYAML. `tests/test_tables.py` checks the two CSV tables and the structure of the refresh workbook. `tests/test_compare_sheet.py` fills that workbook with made-up and published tables and compares every formula cell of `Compare` with an independent calculation from the CSV files (`tests/compare_oracle.py`). The formulas are calculated by a small evaluator (`tests/mini_excel.py`) and, when LibreOffice is installed, by LibreOffice as well.

## Gates

Every run checks the candidate data before anything is published. A failed **blocking** gate is a `HOLD`: nothing is published and the scheduled workflow raises an alert. An **advisory** gate publishes with a `WARN`. Each gate is specified in [`../CONTRACTS.md`](../CONTRACTS.md) section 6. Results go to `04-data/checks/gates.csv` (on a publish) and always to `../.work/last-run/`.

| Gate | Checks | Severity |
|---|---|---|
| G-CONFIG | Every league has a weights column, every metric exists, bands are well-formed, no unknown setting | blocking |
| G-GRAIN | One row per season, week, season type and player | blocking |
| G-RECON | The control leagues equal nflverse's own fantasy points on at least 99.9% of rows | blocking |
| G-GOLDEN | 25 hand-checked player-games reproduce their expected score in every league | blocking |
| G-ESPN | The ESPN league's scores: players exact, D/ST within 1 point (25 values); and ESPN's D/ST game-log columns TD, INT, FR, SCK, SFTY, BLK and PA equal our derived columns exactly (70 values, `checks/espn_dst_stats.csv`) | blocking |
| G-DST | Every team-game has a D/ST row; points allowed is filled exactly for finished games; ESPN points allowed is filled for finished games and lies between 0 and the final score; play-by-play and team stats agree on defensive touchdowns and safeties | blocking |
| G-SHRINK | No season loses more than 1% of its rows | blocking |
| G-INDEX | Index files, scored files and the manifest agree with the data | blocking |
| G-ROWS | Completed seasons match the row-count baseline | advisory |
| G-LONGTD | Completed-season long-touchdown totals match the baseline | advisory |
| G-RESTATE | Values nflverse changed in finished seasons are logged | advisory |
| G-WINDOW | The season window asks only for published seasons | advisory |
| G-OVERLAP | No league scores a total and its parts (or two versions of points allowed); every position code exists | advisory |

**Workbook data check.** WB-DATA compares the three files in `04-data/workbook/` with the season files and the schedule; its result is in `04-data/checks/workbook_gates.csv`. Files that fail are not published: the last published copy stays, the rest of the data goes out, and the run's notes say so. `nflpipe check` runs it too.

**Matchup checks.** Eight more checks look at the four matchup tables. All of them are advisory: a `WARN` (problems found, or the league `ESPN_League` is not active) or a `FAIL` (a check could not run, or the tables could not be built) never holds a publish and raises no alert. The results go to their own file, `04-data/checks/matchup_gates.csv`, and the run's notes name every result that is not `PASS`. If the tables cannot be built, the rest of the data is still published; `../CONTRACTS.md` section 5.6 says what happens to the four files. `nflpipe check` verifies the hashes of these files but does not run the eight checks.

| Check | Looks at |
|---|---|
| TG-SUM | Team points add up to the player rows they are made of |
| TG-MIRROR | Points allowed equal the opponent's points |
| TG-KEY | Two rows per game, as in the schedule, numbered in order |
| TG-JOIN | Every player row belongs to one scheduled game |
| TG-ROWS | Every played game has its team games; a game with statistics for only one team is named here |
| TS-AVG | Season averages and ranks agree with the games |
| PV-TOP | Top scorers agree with the player rows |
| UP-KEY | Upcoming games are open games, as in the schedule |

**Expected values follow the rules they were made with.** G-GOLDEN and the points part of G-ESPN compare a league only while its rules hash and `RoundDecimals` match `../06-qa/fixtures/fixture_contracts.csv`. After someone changes a league in `02-config`, its expected values report `WARN` "not applicable" instead of holding the publish, and every other league is still checked. G-RECON does the same for a changed control league. The ESPN stat columns do not depend on any league's rules and are always checked.

**Re-establishing expected values.** When a league's rules change on purpose, first verify each stored expected value the change can affect (recompute it, or compare it with new evidence), then record the new rules:

```bash
python tools/write_fixture_contracts.py
```

Running it without that verification would make the gates compare values made with other rules.
