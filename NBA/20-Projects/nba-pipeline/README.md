# NBA pipeline

Downloads the SportsDataverse files, cleans them, calculates the tables, checks them and publishes them to `data/`. The tables, rules and checks are defined in [`TABLES.md`](../../00-Governance/TABLES.md).

## Folders

| Folder | Holds |
|---|---|
| `config/` | The files a person may edit |
| `src/nbapipe/` | The program (Python 3.11 or later, nothing to install) |
| `scripts/` | The steps of the workflows: commit the files, open the alert, and the clock |
| `tests/` | Tests, using an invented league |
| `data/` | The published tables. Never edit them by hand. |

## Files to edit

| File | To |
|---|---|
| `config/fantasy_scoring.csv` | Change the fantasy scoring, or add a column for another league |
| `config/known_source_errors.csv` | Accept a source error that stopped an update |
| `config/player_id_fixes.csv` | Join two IDs of the same player |
| `config/player_line_fixes.csv` | Correct single games in which the source wrongly says that a player did or did not play |
| `config/game_date_fixes.csv` | Correct the date of a game |

## Run it

From this folder:

```bash
PYTHONPATH=src python3 -m nbapipe run --dry-run
```

`--dry-run` does everything except publish. Leave it out to update `data/`.

| Option | Effect |
|---|---|
| `--if-new` | Looks first whether the source has anything new, and stops within seconds if not |
| `--allow-fewer` | Publishes although games disappeared since the last update. Use it only after checking that the source removed them on purpose. |
| `--raw FOLDER` | Keeps the downloaded files. Never commit them. |
| `--offline` | Uses the files already in the `--raw` folder |
| `--today YYYY-MM-DD` | Sets the update date, for testing |

| Exit code | Meaning |
|---|---|
| 0 | Published, or a dry run whose checks all passed |
| 3 | Nothing new |
| 4 | Held: a check failed or a settings file has a mistake. The published files are unchanged. |
| 1 | The program itself failed. The published files are unchanged unless it stopped while copying. |

## Daily update

[`nba-daily.yml`](../../../.github/workflows/nba-daily.yml) runs the pipeline on GitHub and commits the new files to `main`:

| Months | Days |
|---|---|
| October to June | Every day |
| July | Monday, Wednesday and Friday |
| August and September | Sunday |

On these days it starts every hour from 7:47 to 11:47 am and once more at 4:47 pm US Eastern, an hour later in summer time. The source publishes last night's games at about 7:30 am. GitHub delays or skips many starts, so six of them make it likely that one comes soon after. Two updates never run at the same time: a start waits until the one before it has ended. If several come late at once, GitHub drops those in between, and nothing is lost.

**Only new data counts.** A scheduled start first compares the files at the source with those of the last update. If none has changed, it stops within seconds. It still does a full update when an alert is open, when the last run did not succeed, when `upcoming_games.csv` runs short, when a game has had no result for two days, or when the games seem to have stopped.

A change to `config/` or `src/` on `main` always starts a full update, and so does a start by hand.

To start it by hand: **Actions**, **nba-daily**, **Run workflow**.

## The clock

GitHub's own timer starts the update hours late. [`nba-clock.yml`](../../../.github/workflows/nba-clock.yml) is there to bring the games in the morning, at about 7:35 to 8:10 am US Eastern: it waits 30 minutes, starts itself again, and starts the daily update when the source has new files, at most 8 times in 24 hours. No machine runs during the wait.

It is on trial. The timer above stays on, so without the clock the games still come, only later.

**Set the wait, once:**

1. On GitHub, open **Settings**, **Environments**, **New environment**. Name it `nba-clock` and click **Configure environment**.
2. Tick **Wait timer**, type `30` and click **Save protection rules**.

The clock starts when its files change on `main`, or by hand: **Actions**, **nba-clock**, **Run workflow**.

| What happens | Why |
|---|---|
| About 50 short runs of nba-clock a day | One every half hour, and a few that GitHub's timer starts. Each needs less than a minute, or up to ten more while the source is still uploading. |
| The issue "NBA clock stopped" opens | The wait is not set, or somebody skipped it. The issue lists the steps, and closes by itself once the clock waits again. |
| The clock stops for another reason | Its own hourly timer starts it again. GitHub skips many of these starts, so it can take a few hours. |
| No clock from July to September | There are no games. It starts again in October. |

A start of nba-daily by hand counts as an update, also with "Only check". If you tick that in the morning, start it once more without it.

To switch the clock off: **Actions**, **nba-clock**, the menu with three dots, **Disable workflow**.

## When an alert opens

A problem opens one issue, "NBA update needs attention". It closes by itself when a later run finds no problem.

| The issue says | Do |
|---|---|
| A settings file has a mistake | Correct the file it names in `config/`. The update then runs again. |
| The update was held | Wait for the next run, because the source often corrects itself within a day. Then see below. |
| The update went through, but someone should look | See below. The data is published. |
| The update failed, or a later step failed | Open the run from the link. If the next run fails too, the program needs a fix. |

**Source errors.** The issue ends with lines such as:

```
2026,401810760,2026-03-05,CHI,points mismatch,Player statistics kept as the source gives them
```

Look the game up. If only the source is wrong, [edit `config/known_source_errors.csv`](https://github.com/wes-blue/sports-analysis/edit/main/NBA/20-Projects/nba-pipeline/config/known_source_errors.csv), paste the lines at the end and commit. The update then runs again and closes the issue. Without this, errors in one or two games of a date are published and the issue stays open. Three games of a date, or more than ten in total, keep the update held.

**A player has two IDs.** The source sometimes gives a player a new ID, which would split them into two players. The issue shows two lines. Add the one that fits to [`config/player_id_fixes.csv`](https://github.com/wes-blue/sports-analysis/edit/main/NBA/20-Projects/nba-pipeline/config/player_id_fixes.csv): the first joins the two IDs, the second says that they are two people with the same name.

**The new season's schedule cannot be used yet.** The source has not finished it. The old season stays as it is, and the issue closes when the schedule is complete.

**No roster file can be used.** The file is missing, or it cannot be right: it does not list 10 to 25 players for every team, or it has most players on another team than in their latest game. Until it is back, `fantasy_players.csv` has only the players with a game this season, on the team of their latest game. Everything else is up to date. If it lasts, the program needs a fix.

**The rosters of the coming season cannot be used yet.** The same, for the new season's file. Until it is right, this season's rosters stay in place.

**Games still have no result, no new game, or no games left.** The source is late or has stopped updating. Compare with the [source files](https://github.com/sportsdataverse/sportsdataverse-data/releases). There is nothing to change here.

**No shrinking, or "went back".** Games disappeared from the source. If that is right, start the update by hand and tick "Publish although games disappeared".

**Second method, or "no known position".** The program needs a fix. The published files stay as they are until then.

## How it works

| File | Does |
|---|---|
| `settings.py` | Columns, addresses, and reading `config/` |
| `source.py` | Downloads and reads the source files |
| `clean.py` | Decides which games and players count, and finds source errors |
| `tables.py` | Calculates the tables |
| `checks.py` | The checks on the finished tables |
| `second_method.py` | Recalculates everything a different way, written separately from the definitions. Keep it separate: it must not use code from the files above. |
| `publish.py` | Compares with the published files and replaces them |
| `quick.py` | Decides whether a scheduled start needs an update at all |
| `run.py` | Puts the steps in order. Every update downloads about 200 MB and recalculates all 10 seasons, so no old result is carried over. It takes about 20 seconds without the download. |

## Tests

```bash
pip install -r requirements-dev.txt
```

```bash
python3 -m pytest
```
