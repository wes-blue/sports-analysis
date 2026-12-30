"""Whether a scheduled start does an update, and on which days it starts."""

import os
import re
import urllib.error
from datetime import date, timedelta
from pathlib import Path

import pytest
from test_run import TODAY, options, raw, server, table, two_seasons  # noqa: F401
from world import World

from nbapipe import __main__ as cli
from nbapipe import publish, quick, settings, source
from nbapipe.run import NOTHING_NEW, PUBLISHED, run

WORKFLOW = Path(__file__).resolve().parents[4] / ".github" / "workflows" / "nba-daily.yml"


@pytest.fixture
def update(options, server, tmp_path):  # noqa: F811
    """An update from the test server on a given day."""
    options.offline, options.raw_dir = False, tmp_path / "downloads"

    def on(day: date) -> None:
        options.today = day
        result = run(options)
        assert result.checks.ok, result.checks.lines()
        done_on(options, day)

    return on


def done_on(options, day: date) -> None:  # noqa: F811
    """At noon UTC: that is the same day in New York, whenever the tests run."""
    path = options.data_dir / "status.csv"
    path.write_text(re.sub(r"(?m)^\d{4}-\d\d-\d\dT[\d:]+Z", f"{day}T12:00:00Z", path.read_text()))


def why(options, day: date = TODAY) -> str:  # noqa: F811
    return quick.why_update(options.data_dir, day)


def test_nothing_new(options, update, monkeypatch, capsys):  # noqa: F811
    update(TODAY)
    assert why(options) == ""
    monkeypatch.setattr(source, "fetch", lambda *a: pytest.fail("downloaded a file"))
    arguments = ["run", "--if-new", "--data", str(options.data_dir), "--today", TODAY.isoformat()]
    assert cli.main(arguments) == NOTHING_NEW
    assert capsys.readouterr().out.startswith("Nothing new")          # alert.sh leaves out these lines


def test_something_new_starts_the_update(options, raw, update, config_dir, capsys):  # noqa: F811
    update(TODAY)
    World(2027, days=5, scheduled_days=1).write(raw)
    arguments = ["run", "--if-new", "--data", str(options.data_dir), "--config", str(config_dir), "--today", "2026-10-29"]
    assert cli.main(arguments) == PUBLISHED
    out = capsys.readouterr().out
    assert out.startswith("NOTE  Update needed: ") and "Published data through 2026-10-28." in out
    done_on(options, date(2026, 10, 29))
    assert why(options, date(2026, 10, 29)) == ""


def test_the_same_file_uploaded_again_is_not_new(options, raw, update):  # noqa: F811
    update(TODAY)
    path = raw / "player_box_2027.csv"
    os.utime(path, (1, 1))
    assert why(options) == ""
    text = path.read_text()
    path.write_text(text[:-3] + ("1" if text[-3] != "1" else "2") + text[-2:])
    os.utime(path, (1, 1))
    assert why(options) == "player_box_2027.csv has changed"


@pytest.mark.parametrize("kind, season", [("player_box", 2026), ("team_box", 2027), ("nba_schedule", 2027), ("rosters", 2027)])
def test_every_file_counts(options, raw, update, kind, season):  # noqa: F811
    update(TODAY)
    path = raw / settings.source_name(kind, season)
    with path.open("a") as f:
        f.write("\n")
    assert why(options) == f"{path.name} has changed"
    path.unlink()
    assert why(options) == f"{path.name} is gone"


def test_in_doubt_an_update(options, update, monkeypatch, tmp_path):  # noqa: F811
    assert quick.why_update(tmp_path / "nowhere", TODAY) == "the published files are not complete"
    update(TODAY)
    with monkeypatch.context() as m:
        m.setattr(quick, "VERSION", "0")
        assert why(options) == "the program has changed"
    for error in (TimeoutError("slow"), urllib.error.HTTPError("u", 503, "busy", {}, None), source.http.client.BadStatusLine("x")):
        def fail(*a, error=error, **k):
            raise error
        with monkeypatch.context() as m:
            m.setattr(source.urllib.request, "urlopen", fail)
            assert "could not be checked" in why(options)


def test_the_upcoming_games_do_not_run_out(options, raw, update):  # noqa: F811
    World(2027, scheduled_days=8).write(raw)                              # a game day every second day
    update(TODAY)
    days = sorted({r["game_date"] for r in table(options, "upcoming_games")})
    assert days == ["2026-10-28", "2026-10-30", "2026-11-01", "2026-11-03"]
    assert why(options, date(2026, 10, 29)) == ""
    assert why(options, date(2026, 11, 1)) == "upcoming_games.csv lacks games of the next days"


def test_what_only_time_brings(options, update):  # noqa: F811
    """The same alerts as without the quick look, on the same day."""
    update(TODAY)
    assert why(options, date(2026, 10, 29)) == ""
    assert why(options, date(2026, 10, 30)) == "a game has been without a result for two days"
    done_on(options, date(2026, 10, 30))                                  # that update has said so
    assert why(options, date(2026, 10, 30)) == ""
    assert why(options, date(2026, 11, 1)) == "a game has been without a result for two days"        # the next one
    done_on(options, date(2026, 11, 1))
    assert why(options, date(2026, 11, 1)) == "the schedule has no games left"
    assert why(options, date(2026, 11, 4)) == "no new game since 2026-10-26"


def test_from_one_season_to_the_next(options, raw, update):  # noqa: F811
    World(2025).write(raw)
    coming = World(2027, days=0, scheduled_days=3)
    for kind in settings.SOURCES:
        (raw / settings.source_name(kind, 2027)).unlink()
    update(date(2026, 6, 30))
    for day in (date(2026, 6, 30), date(2026, 7, 1), date(2026, 9, 27)):
        assert why(options, day) == ""
    coming.write(raw)
    (raw / "rosters_2027.csv").unlink()
    day = date(2026, 9, 27)
    assert why(options, day) == "nba_schedule_2027.csv is new"
    update(day)
    assert [r["kind"] for r in table(options, "sources") if r["season"] == "2027"] == ["nba_schedule"]
    assert why(options, day) == ""
    coming.write(raw)
    assert why(options, day) == "rosters_2027.csv is new"
    update(day)
    assert why(options, day) == ""
    assert why(options, date(2026, 10, 16)) == "upcoming_games.csv lacks games of the next days"


def test_a_coming_season_with_only_exhibition_games(options, raw, update):  # noqa: F811
    """Its rosters do not count yet, so they are no reason to start again and again."""
    World(2025).write(raw)
    coming = World(2027, days=0, scheduled_days=1)
    for g in coming.games:
        g["season_type"] = "1"
    coming.write(raw)
    day = date(2026, 9, 27)
    update(day)
    assert {r["season"] for r in table(options, "schedule")} == {"2026"}
    assert why(options, day) == ""


def test_the_tables_it_reads_do_not_depend_on_the_scoring():
    a, b = settings.table_columns([]), settings.table_columns(["X"])
    assert all(a[t] == b[t] for t in quick.TABLES)
    assert quick.DAYS_AHEAD < settings.UPCOMING_DAYS and publish.file_for("sources") == "sources.csv"


def test_the_days_of_the_schedule():
    """Every day from October to June, Monday, Wednesday and Friday in July, Sunday in August and September."""
    def numbers(field: str, low: int, high: int) -> set[int]:
        if field == "*":
            return set(range(low, high + 1))
        ends = [part.split("-") for part in field.split(",")]
        return {n for e in ends for n in range(int(e[0]), int(e[-1]) + 1)}

    lines = re.findall(r'^    - cron: "([^"]+)"', WORKFLOW.read_text(encoding="utf-8"), re.M)
    assert len(lines) == 3
    day = date(2027, 1, 1)
    while day.year == 2027:
        starts = []
        for minute, hour, of_month, month, of_week in map(str.split, lines):
            assert of_month == "*"
            if day.month in numbers(month, 1, 12) and day.isoweekday() % 7 in numbers(of_week, 0, 6):
                starts += [(h, int(minute)) for h in sorted(numbers(hour, 0, 23))]
        wanted = {7: day.isoweekday() in (1, 3, 5), 8: day.isoweekday() == 7, 9: day.isoweekday() == 7}.get(day.month, True)
        assert starts == ([(12, 47), (13, 47), (14, 47), (15, 47), (16, 47), (21, 47)] if wanted else []), day
        day += timedelta(days=1)
