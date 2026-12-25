# NBA pipeline

Downloads the SportsDataverse files, cleans them, calculates the tables, checks them and publishes them to `data/`. The tables, rules and checks are defined in [`TABLES.md`](../../00-Governance/TABLES.md).

## Folders

| Folder | Holds |
|---|---|
| `config/` | The files a person may edit |
| `src/nbapipe/` | The program (Python 3.11 or later, nothing to install) |
| `tests/` | Tests, using an invented league |
| `data/` | The published tables. Never edit them by hand. |

## Files to edit

| File | To |
|---|---|
| `config/fantasy_scoring.csv` | Change the fantasy scoring, or add a column for another league |
| `config/known_source_errors.csv` | Accept a source error that stopped an update |
| `config/player_id_fixes.csv` | Join two IDs of the same player |

## Run it

From this folder:

```bash
PYTHONPATH=src python3 -m nbapipe run --dry-run
```

`--dry-run` does everything except publish. Leave it out to update `data/`.

| Option | Effect |
|---|---|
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

## When an update is held

The output names the check and the game, for example:

```
FAIL  Points add up
      2026 game 401810760 on 2026-03-05, CHI: points mismatch (players 101, final score 105)
```

1. Wait for the next run. The source often completes a game within a day.
2. If the error stays, look the game up. If only the source is wrong, add a line to `config/known_source_errors.csv` with the same season, game ID, date, teams and problem. One game can need two lines.

`ALERT` lines do not stop the update but need someone to look. `NOTE` lines are for information.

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
| `run.py` | Puts the steps in order. Every update downloads about 200 MB and recalculates all 10 seasons, so no old result is carried over. |

## Tests

```bash
pip install -r requirements-dev.txt
```

```bash
python3 -m pytest
```
