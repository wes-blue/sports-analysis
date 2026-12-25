"""Whole updates, from source files to the published folder."""

import csv
import http.server
import threading
from datetime import date
from pathlib import Path

import pytest
from world import World

from nbapipe import __main__ as cli
from nbapipe import settings, source
from nbapipe.run import HELD, NOTHING_NEW, PUBLISHED, Options, run

TODAY = date(2026, 10, 28)


@pytest.fixture(autouse=True)
def two_seasons(monkeypatch):
    monkeypatch.setattr(settings, "SEASONS_KEPT", 2)


@pytest.fixture
def raw(tmp_path):
    folder = tmp_path / "raw"
    for w in (World(2026), World(2027, scheduled_days=2)):
        w.write(folder)
    return folder


@pytest.fixture
def options(tmp_path, raw, config_dir):
    return Options(tmp_path / "data", config_dir, TODAY, raw, offline=True)


def table(options, name) -> list[dict]:
    with (options.data_dir / f"{name}.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def snapshot(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_publish_then_nothing_new(options):
    result = run(options)
    assert (result.code, result.checks.lines()) == (PUBLISHED, [f"PASS  {n}" for n in result.checks.failures])
    expected = {f"{t}.csv" for t in settings.table_columns(["x"]) if t != "player_months"}
    assert set(snapshot(options.data_dir)) == expected | {
        "player_months/player_months_2026.csv", "player_months/player_months_2027.csv"}
    status = table(options, "status")[0]
    assert (status["data_through"], status["current_season"], status["checks_passed"]) == ("2026-10-26", "2027", "8")
    assert [r["is_current"] for r in table(options, "seasons")] == ["1", "0"]
    assert len(table(options, "upcoming_games")) == 30
    before = snapshot(options.data_dir)
    assert run(options).code == NOTHING_NEW
    assert snapshot(options.data_dir) == before


def test_dry_run_publishes_nothing(options):
    options.dry_run = True
    result = run(options)
    assert result.code == PUBLISHED and result.changed and not options.data_dir.exists()


def test_a_new_source_error_holds_the_update(options, raw):
    run(options)
    before = snapshot(options.data_dir)
    w = World(2027, days=5)
    gone = w.game(-1)["game_id"]
    w.players = [p for p in w.players if p["game_id"] != gone]
    w.write(raw)
    result = run(options)
    assert result.code == HELD
    assert gone in result.checks.failures["No missing games"][0]
    assert snapshot(options.data_dir) == before


def test_a_listed_source_error_is_published_as_a_known_gap(options, raw, config_dir):
    w = World(2027)
    gone = w.game(-1)["game_id"]
    w.players = [p for p in w.players if p["game_id"] != gone]
    w.write(raw)
    with (config_dir / "known_source_errors.csv").open("a") as f:
        f.write(f"2027,{gone},2026-10-26,T{w.game(-1)['away_id']} at T{w.game(-1)['home_id']},"
                "no player statistics,Missing\n2026,1,2026-01-01,T1,points mismatch,Fixed since\n")
    result = run(options)
    assert result.code == PUBLISHED, result.checks.lines()
    assert [(g["game_id"], g["problem"]) for g in table(options, "known_gaps")] == [(gone, "no player statistics")]
    assert any("Fixed at the source" in n for n in result.checks.notes)


def test_a_season_that_shrinks_holds_the_update(options, raw):
    run(options)
    World(2026, days=3).write(raw)
    result = run(options)
    assert result.code == HELD and "2026" in result.checks.failures["No shrinking"][0]


def test_a_broken_file_holds_the_update(options, raw):
    path = raw / "team_box_2027.csv"
    path.write_text(path.read_text().replace("turnover_points", "renamed", 1))
    result = run(options)
    assert result.code == HELD and "turnover_points" in result.checks.failures["Sources"][0]
    path.write_text(path.read_text()[:-40])
    assert run(options).code == HELD


def test_before_opening_night(options, raw):
    """The old season stays current; the new one only supplies the upcoming games."""
    World(2027, days=0, scheduled_days=3).write(raw)
    World(2025).write(raw)
    options.today = date(2026, 10, 19)
    assert run(options).code == PUBLISHED
    assert [r["season"] for r in table(options, "seasons")] == ["2026", "2025"]
    upcoming = table(options, "upcoming_games")
    assert len(upcoming) == 45
    assert {(r["home_wins"], r["home_last10_games"]) for r in upcoming} == {("0", "")}


def test_a_new_season_moves_the_window(options, raw):
    World(2025).write(raw)
    options.today = date(2026, 6, 30)
    assert run(options).code == PUBLISHED
    options.today = TODAY
    assert run(options).code == PUBLISHED
    assert [r["season"] for r in table(options, "seasons")] == ["2027", "2026"]
    assert not (options.data_dir / "player_months" / "player_months_2025.csv").exists()


def test_one_name_per_player(options, raw):
    w = World(2027)
    for p in w.players:
        if p["athlete_id"] == "100":
            p["athlete_display_name"] = "New Spelling"
    w.write(raw)
    run(options)
    for name in ("player_seasons", "player_months/player_months_2026", "player_form"):
        assert {r["player"] for r in table(options, name) if r["player_id"] == "100"} == {"New Spelling"}


def test_a_changed_scoring_file_recalculates_everything(options, config_dir):
    run(options)
    old = table(options, "player_seasons")
    path = config_dir / "fantasy_scoring.csv"
    path.write_text(path.read_text().replace("ast,,2", "ast,,3"))
    assert run(options).code == PUBLISHED
    new = table(options, "player_seasons")
    assert {r["season"] for r in new} == {"2026", "2027"}
    for a, b in zip(old, new, strict=True):
        assert float(b["fp_ESPN_Points_pg"]) == pytest.approx(float(a["fp_ESPN_Points_pg"]) + float(a["ast_pg"]), abs=0.02)


# -- downloads -----------------------------------------------------------------------------------


@pytest.fixture
def server(raw, monkeypatch):
    """Serves the raw folder and records which files were fully downloaded."""
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args):
            super().__init__(*args, directory=str(raw))

        def log_message(self, *args):
            pass

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setattr(source, "source_url", lambda kind, season:
                        f"http://127.0.0.1:{httpd.server_port}/{settings.source_name(kind, season)}")
    monkeypatch.setattr(source.time, "sleep", lambda s: None)
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    yield httpd
    httpd.shutdown()


def test_only_changed_seasons_are_downloaded(options, raw, server, tmp_path):
    options.offline = False
    options.raw_dir = tmp_path / "first"
    first = run(options)
    assert (first.code, first.built) == (PUBLISHED, [2026, 2027]), first.checks.lines()
    published = snapshot(options.data_dir)

    options.raw_dir = tmp_path / "second"
    again = run(options)
    assert (again.code, again.built) == (NOTHING_NEW, [2027])
    assert sorted(p.name for p in options.raw_dir.iterdir()) == [
        "nba_schedule_2027.csv", "player_box_2027.csv", "team_box_2027.csv"]
    assert snapshot(options.data_dir) == published

    World(2026, days=5).write(raw)                       # the source corrects a finished season
    options.raw_dir = tmp_path / "third"
    third = run(options)
    assert (third.code, third.built) == (PUBLISHED, [2026, 2027]), third.checks.lines()

    options.raw_dir = tmp_path / "fourth"
    options.full = True
    before = snapshot(options.data_dir)
    assert run(options).code == NOTHING_NEW               # kept and recalculated rows are identical
    assert snapshot(options.data_dir) == before


def test_a_missing_file_holds_the_update(options, raw, server, tmp_path):
    (raw / "team_box_2026.csv").unlink()
    options.offline, options.raw_dir = False, tmp_path / "other"
    result = run(options)
    assert result.code == HELD and "team_box_2026.csv does not exist" in result.checks.failures["Sources"][0]


# -- command line --------------------------------------------------------------------------------


def test_command_line(options, capsys, config_dir):
    arguments = ["run", "--offline", "--raw", str(options.raw_dir), "--data", str(options.data_dir),
                 "--config", str(config_dir), "--today", TODAY.isoformat()]
    assert cli.main(arguments) == PUBLISHED
    assert "PASS  Second method" in capsys.readouterr().out
    (config_dir / "fantasy_scoring.csv").write_text("stat,meaning,X\npts,,a\n")
    assert cli.main(arguments) == HELD
    assert "not a number" in capsys.readouterr().out
