"""Every number on the Player, Matchup and Trends sheets, calculated by LibreOffice, against a separate calculation."""

import random
import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import openpyxl
import pytest

import fill
from nbaworkbook import FILE_NAME
from nbaworkbook.__main__ import build
from nbaworkbook.sheets import DEFENSE_STATS, MONTHS, NO_DATA, PLAYER_STATS, PLAYER_TRENDS, SPLITS, TEAM_STATS, TEAM_TRENDS

pytestmark = pytest.mark.skipif(not shutil.which("soffice"), reason="needs LibreOffice")

SCORING = next(c for c in fill.read(fill.PIPELINE / "config" / "fantasy_scoring.csv")[0] if c not in ("stat", "meaning"))
FANTASY = f"fp_{SCORING}_pg"
T = fill.tables([])
NOW = next(s["season"] for s in T["Seasons"] if s["is_current"])
SEASONS = {s["season"]: s["season_label"] for s in T["Seasons"]}
TEAM_IDS = {t["team_name"]: t["team_id"] for t in T["Teams"]}
ABBR = {t["team_id"]: t["team"] for t in T["Teams"]}


def one(table, **where):
    found = [r for r in T[table] if all(r[k] == v for k, v in where.items())]
    assert len(found) < 2, (table, where)
    return found[0] if found else {}


def players(condition):
    return next(r["player"] for r in T["PlayerSeasons"] if r["is_total"] == 1 and condition(r))


TRADED = players(lambda r: r["team"] == "TOT")           # of the newest season that has one
ACTIVE = {r["player_id"] for r in T["PlayerForm"]}
RETIRED = players(lambda r: r["player_id"] not in ACTIVE and r["season_type"] == "POST" and r["games"] > 5)
BUSY = {i for g in T["UpcomingGames"] for i in (g["home_team_id"], g["away_team_id"])}
teams = list(TEAM_IDS)
CASES = {
    "default": {},
    "traded": {"PlayerPick": TRADED, "ReachStat": "P+R+A", "ReachNumber": 12.5, "TrendStat": "Fantasy points",
               "TrendPick1": TRADED, "TrendPick2": "", "TrendPick3": "Nobody Atall",
               "GamePick": T["UpcomingGames"][-1]["game"] if T["UpcomingGames"] else "", "AwayPick": teams[3]},
    "retired": {"PlayerPick": RETIRED, "PlayerGamesPick": "Playoffs", "TrendGames": "Playoffs", "TrendStat": "Three-point %",
                "TrendPick1": RETIRED, "GameLogSeason": SEASONS[NOW - 1], "GamePick": "2001-01-01 A at B"},
    "teams": {"TrendKind": "Teams", "TrendPick1": teams[1], "TrendPick2": teams[20], "TrendPick3": "LeBron James",
              "TrendStat": "Offensive rebound %", "AwayPick": teams[7], "HomePick": teams[22]},
}
SORTED = ("traded", "retired", "teams")


def log_for(picks) -> list[dict]:
    """Invented games of the picked player and some others, enough to test the lists."""
    rng = random.Random(3)
    pid = next((p["player_id"] for p in T["Players"] if p["player"] == picks.get("PlayerPick", "LeBron James")))
    rows = []
    for order in range(1, 400):
        n = {k: rng.randrange(0, 30) for k in fill.COUNTS}
        rows.append(n | {
            "season": NOW, "game_order": order, "player_id": pid if order % 11 == 5 else f"x{order % 11}",
            "game_date": date(NOW - 1, 11, 1 + order % 28), "home_away": rng.choice(["HOME", "AWAY"]), "opponent": "BOS",
            "result": rng.choice("WL"), "pra": n["pts"] + n["reb"] + n["ast"], "fg_pct": rng.choice([None, 0.5, 0.25]),
            f"fp_{SCORING}": n["pts"] * 1.5})
    return rows[::-1] if picks.get("PlayerPick") != RETIRED else [r for r in rows if r["player_id"] != pid]


@pytest.fixture(scope="session")
def books(tmp_path_factory):
    folders = {name: tmp_path_factory.mktemp(name) for name in CASES}

    def make(name):
        folder, picks = folders[name], CASES[name]
        rows = T | {"GameLog": log_for(picks)}
        first = picks.get("TrendPick1", "LeBron James")
        rows["PlayerMonths"] = [r for r in T["PlayerMonths"] if r["player"] in (first, "Aaron Gordon")]
        if name in SORTED:                              # a person sorted the data sheets in another way
            rows = {q: random.Random(5).sample(t, len(t)) for q, t in rows.items()}
        fill.write(folder / "book.xlsx", rows, picks)
        return rows, openpyxl.load_workbook(fill.calculate(folder / "book.xlsx", folder), data_only=True)
    with ThreadPoolExecutor(4) as pool:
        return dict(zip(CASES, pool.map(make, CASES)))


@pytest.fixture(params=CASES)
def case(request, books):
    return {k: v for k, v in CASES[request.param].items()}, *books[request.param]


def same(cell, wanted, where=""):
    got = cell.value if cell.value != "" else None
    if isinstance(wanted, (int, float)):
        assert got == pytest.approx(wanted, abs=1e-9), (cell.parent.title, cell.coordinate, where)
    else:
        assert got == (wanted or None), (cell.parent.title, cell.coordinate, where)


def row_of(ws, text, after=1):
    return next(r for r in range(after, ws.max_row + 1) if str(ws.cell(r, 2).value or "").startswith(text))


def rank(rows, key, value, high=True):
    return 1 + sum((r[key] > value) if high else (r[key] < value) for r in rows if r["team"] != "LEAGUE" and r[key] is not None)


def test_player(case):
    picks, rows, wb = case
    ws, name = wb["Player"], picks.get("PlayerPick", "LeBron James")
    pid = next(p["player_id"] for p in T["Players"] if p["player"] == name)
    keys = [k or FANTASY for _, k in PLAYER_STATS]
    season = one("PlayerForm", player_id=pid, split="SEASON")
    for r, (split, label) in enumerate(SPLITS, start=row_of(ws, f"{SEASONS[NOW]}, per game") + 1):
        assert ws.cell(r, 2).value == label
        want = one("PlayerForm", player_id=pid, split=split)
        for c, key in enumerate(["games", *keys], start=3):
            same(ws.cell(r, c), want.get(key), (name, split, key))

    game = next((g for g in T["UpcomingGames"] if season and season["team_id"] in (g["home_team_id"], g["away_team_id"])), None)
    top = row_of(ws, "Allows per game")
    if game:
        home = game["home_team_id"] == season["team_id"]
        rival = game["away_team_id" if home else "home_team_id"]
        plural = {"G": "guards", "F": "forwards", "C": "centers"}[season["position"]]
        assert ws.cell(top - 1, 2).value == f"What {ABBR[rival]} allows to {plural}"
        assert (" against " if home else " at ") + ABBR[rival] in ws["I5"].value
        where = dict(season=NOW, season_type="REG", position=season["position"])
        allowed, league = one("DefenseByPosition", team_id=rival, **where), one("DefenseByPosition", team="LEAGUE", **where)
        group = [r for r in T["DefenseByPosition"] if all(r[k] == v for k, v in where.items())]
        for c, key in enumerate(keys, start=4):
            same(ws.cell(top, c), allowed.get(key), key)
            same(ws.cell(top + 1, c), league.get(key), key)
            same(ws.cell(top + 2, c), rank(group, key, allowed[key]) if key in allowed else None, key)
    else:
        assert not any(ws.cell(r, c).value for r in range(top, top + 3) for c in range(3, 22))
        assert season or ws["I4"].value.endswith("No games this season.")

    kind = "POST" if picks.get("PlayerGamesPick") == "Playoffs" else "REG"
    for r, year in enumerate(sorted(SEASONS, reverse=True), start=row_of(ws, "Season by season") + 1):
        want = one("PlayerSeasons", player_id=pid, season=year, season_type=kind, is_total=1)
        team = want.get("team", "").replace("TOT", "2+ teams")
        assert ws.cell(r, 2).value == SEASONS[year] + (f"  {team}" if team else "")
        for c, key in enumerate(["games", *keys], start=3):
            same(ws.cell(r, c), want.get(key), (name, year, key))

    games = sorted((g for g in rows["GameLog"] if g["player_id"] == pid), key=lambda g: -g["game_order"])
    top = row_of(ws, "Latest games") + 1
    for i in range(20):
        want = games[i] if i < len(games) else {}
        same(ws.cell(top + i, 3), want.get("result"))
        for c, key in enumerate(keys, start=4):
            same(ws.cell(top + i, c), want.get(key.removesuffix("_pg")), (name, i, key))
        if want:
            assert ws.cell(top + i, 2).value == f"{want['game_date']:%a, %b} {want['game_date'].day}  {'vs' if want['home_away'] == 'HOME' else 'at'} BOS"

    r = row_of(ws, "Pick a statistic")
    stat = dict(PLAYER_STATS)[picks.get("ReachStat", "PTS")].removesuffix("_pg")
    hits = [g[stat] >= picks.get("ReachNumber", 20) for g in games]
    for c, n in ((9, 5), (11, 10), (13, 20), (15, len(hits))):
        same(ws.cell(r, c), f"{sum(hits[:n])} of {len(hits[:n])}" if hits else None, n)
        same(ws.cell(r, c + 1), sum(hits[:n]) / len(hits[:n]) if hits else None, n)


def test_matchup(case):
    picks, _, wb = case
    ws, up = wb["Matchup"], T["UpcomingGames"]
    away, home = TEAM_IDS.get(picks.get("AwayPick")), TEAM_IDS.get(picks.get("HomePick"))
    game = None
    if not (away and home):
        game = next((g for g in up if g["game"] == picks.get("GamePick")), up[0] if up else None)
        away, home = (game["away_team_id"], game["home_team_id"]) if game else (None, None)
    title = ws["B7"].value
    assert ("no longer listed" in title) == (picks.get("GamePick", "").startswith("2001") and bool(up))
    if not away:
        return
    names = {i: n for n, i in TEAM_IDS.items()}
    assert f"{names[away]} at {names[home]}" in title and ("your own pick" in title) == (game is None)
    assert (ws["C9"].value, ws["G9"].value) == (names[away], names[home])
    assert ws["B10"].value == f"{SEASONS[NOW]} regular season, per game"
    now = [r for r in T["TeamSeasons"] if r["season"] == NOW and r["season_type"] == "REG"]
    top = row_of(ws, "Wins and losses")
    for first, team, split, side in ((3, away, "AWAY", "away"), (7, home, "HOME", "home")):
        season = one("TeamSeasons", team_id=team, season=NOW, season_type="REG")
        last, part = one("TeamForm", team_id=team, split="LAST10"), one("TeamForm", team_id=team, split=split)
        for c, r in ((first, season), (first + 2, last), (first + 3, part)):
            assert ws.cell(top, c).value == (f"{r['wins']}-{r['losses']}" if r else None)
        rest = game[f"{side}_rest_days"] if game else None
        assert ws.cell(top + 1, first).value == (None if rest is None else str(rest))
        for r, (label, key, direction, _) in enumerate(TEAM_STATS, start=top + 2):
            assert ws.cell(r, 2).value == label
            same(ws.cell(r, first), season[key], key)
            same(ws.cell(r, first + 1), rank(now, key, season[key], direction > 0), key)
            same(ws.cell(r, first + 2), last[key], key)
            same(ws.cell(r, first + 3), part.get(key), key)
            same(ws.cell(r, 11), next(t for t in now if t["team"] == "LEAGUE")[key], key)
    r = row_of(ws, "Allowed per game") + 1
    for position in "GFC":
        group = [d for d in T["DefenseByPosition"] if (d["season"], d["season_type"], d["position"]) == (NOW, "REG", position)]
        for team in (away, home, "0"):
            want = next(d for d in group if d["team_id"] == team)
            for c, (_, key) in enumerate(DEFENSE_STATS, start=3):
                key = key or FANTASY
                same(ws.cell(r, c), want[key], (position, team, key))
                if team != "0":
                    same(ws.cell(r + 1, c), rank(group, key, want[key]), (position, team, key))
            r += 1 if team == "0" else 2


def test_trends(case):
    picks, rows, wb = case
    ws = wb["Trends"]
    by_team = picks.get("TrendKind") == "Teams"
    key = dict(TEAM_TRENDS if by_team else PLAYER_TRENDS)[picks.get("TrendStat", "Points")] or FANTASY
    scale = 100 if key.endswith(("_pct", "_rate")) else 1
    kind = "POST" if picks.get("TrendGames") == "Playoffs" else "REG"
    names = [picks.get(f"TrendPick{i}", d) for i, d in enumerate(("LeBron James", "Stephen Curry", "Kevin Durant"), start=1)]
    ids = [TEAM_IDS.get(n) if by_team else next((p["player_id"] for p in T["Players"] if p["player"] == n), None) for n in names]

    def value(seasons, months, i, **where):
        table = ("TeamMonths" if months else "TeamSeasons") if by_team else ("PlayerMonths" if months else "PlayerSeasons")
        who = {"team_id": ids[i]} if by_team else {"player_id": ids[i], "is_total": 1}
        found = [r for r in rows[table] if all(r[k] == v for k, v in {**who, **where, "season": seasons, "season_type": kind}.items())]
        return found[0][key] * scale if found and found[0][key] is not None else None

    top = next(r for r in range(1, 30) if ws.cell(r, 2).value == SEASONS[min(SEASONS)])
    lists = wb["Lists"]
    for r, year in enumerate(sorted(SEASONS), start=top):
        assert ws.cell(r, 2).value == SEASONS[year]
        for i in range(3):
            want = value(year, False, i)
            same(ws.cell(r, 3 + i), want, (names[i], year, key))
            chart = lists.cell(3 + r - top, 13 + i).value
            assert chart == "#N/A" if want is None else chart == pytest.approx(want)
        league = one("TeamSeasons", team="LEAGUE", season=year, season_type=kind)
        same(ws.cell(r, 6), league[key] * scale if by_team and league else None)
    for c in range(3):
        same(ws.cell(top - 1, 3 + c), names[c] if ids[c] else None)
    wrong = [n for n, i in zip(names, ids) if n and not i]
    assert (ws["B10"].value or "") == ("".join(f"{n}, " for n in wrong) + f"not in the list of {'teams' if by_team else 'players'}. Pick again." if wrong else "")
    top = row_of(ws, "October")
    for r, (number, label) in enumerate(MONTHS, start=top):
        assert ws.cell(r, 2).value == label
        for c, year in enumerate(sorted(SEASONS), start=3):
            same(ws.cell(r, c), value(year, True, 0, month=number), (label, year))


def test_no_sheet_shows_an_error(case):
    _, _, wb = case
    for name in ("Start", "Player", "Matchup", "Trends"):
        assert not [c.coordinate for row in wb[name].iter_rows() for c in row if str(c.value).startswith("#")], name


def test_before_the_first_refresh_the_stored_text_is_what_the_formulas_give(tmp_path):
    """The published file: Excel shows the stored text until editing is enabled."""
    build(tmp_path / FILE_NAME)
    stored = openpyxl.load_workbook(tmp_path / FILE_NAME, data_only=True)
    calculated = openpyxl.load_workbook(fill.calculate(tmp_path / FILE_NAME, tmp_path), data_only=True)
    for name in ("Start", "Player", "Matchup", "Trends", "Lists"):
        for row in stored[name].iter_rows():
            for cell in row:
                got = calculated[name][cell.coordinate].value
                assert (cell.value or None) == (got or None), (name, cell.coordinate)
    assert stored["Player"]["I4"].value == stored["Matchup"]["B7"].value == stored["Trends"]["B10"].value == NO_DATA
