"""The designed tabs of the one workbook: every formula against ``screens_oracle``, which calculates the same cells without formulas.

Two calculators work out the formulas: ``one_screens.Calculator``, which also fills the stored values of the file, and LibreOffice.
The worlds below change the published files to reach the states that today's data does not show: week 2, the time between two
seasons, playoffs, games without a line, and more.
"""

from __future__ import annotations

import random
import re
import shutil
import subprocess
import zipfile
from datetime import date
from pathlib import Path
from xml.etree import ElementTree

import pytest

import screens_oracle as oracle
from nflpipe import tab_names
from nflpipe import one_screens as screens, one_tables as tables, one_workbook as book
from nflpipe.config import load_config
from nflpipe.export_xlsx import col_letter

NFL = Path(__file__).resolve().parents[2]
BOXES = {"game": (tab_names.MATCHUP, "B4"), "away": (tab_names.MATCHUP, "C4"), "home": (tab_names.MATCHUP, "E4"), "where": (tab_names.MATCHUP, "G4"), "show": (tab_names.MATCHUP, "H29"),
         "prop_team": (tab_names.PROPS_ONE, "B4"), "prop_player": (tab_names.PROPS_ONE, "C4"), "prop_stat": (tab_names.PROPS_ONE, "E4"), "prop_line": (tab_names.PROPS_ONE, "G4"),
         "prop_opponent": (tab_names.PROPS_ONE, "H4"), "bet_game": (tab_names.BETS, "B4"), "team": (tab_names.HISTORY, "B4"), "position": (tab_names.HISTORY, "C4"),
         "player": (tab_names.HISTORY, "E4"), "season": (tab_names.HISTORY, "G4")}
OWN, NEUTRAL, SAME, NEXT = "Any two teams", "Neutral site", f"Same game as on {tab_names.MATCHUP}", "Next opponent"
VIEWS = [tab_names.HOME, tab_names.MATCHUP, tab_names.BETS, tab_names.PROPS_ONE, tab_names.HISTORY, tab_names.GLOSSARY]


# ---------------------------------------------------------------- the worlds
@pytest.fixture(scope="module")
def files():
    if not (NFL / "04-data" / "workbook" / "player_games.csv.gz").exists():
        pytest.skip("04-data/workbook/ is not published yet")
    return tables.read_files(NFL / "04-data" / "workbook")


@pytest.fixture(scope="module")
def rules():
    return book.rules_in_use(book.rule_lines(load_config(NFL / "02-config")))


def until(files, season: int, week: int, coming: bool = True, **changes):
    """The files as they were after a week. ``coming``: the rest of the schedule was known."""
    at = {n: i for i, n in enumerate(files.names)}
    done = lambda s, w: (s, w) <= (season, week)
    games = [v for v in files.games if done(v[at["season"]], v[at["week"]])]
    schedule = [g if done(g["season"], g["week"]) else {**g, "away_score": None, "home_score": None, **changes}
                for g in files.schedule if done(g["season"], g["week"]) or coming and g["season"] <= season + (week >= 22)]
    last = max(g["gameday"] for g in schedule if done(g["season"], g["week"]))
    built = date.fromordinal(last.toordinal() + 1)
    number = f"{built:%Y%m%d}150000"                             # the two big files say the same about themselves
    games = [[*v[:-2], season, number] for v in games]
    assert files.names[-2:] == ["data_season", "built_no"]
    schedule = [{**g, "last_day_no": int(f"{last:%Y%m%d}"), "built_no": number} for g in schedule]
    return files._replace(games=games, schedule=schedule, about={**files.about, "data_season": season, "data_week": week, "last_gameday": last, "built_utc": f"{built}T15:00:00Z",
                                                                           "player_built_no": number, "games_built_no": number})


def begun(files, season: int, week: int):
    """After a week, with the first game day of the next one played: its scores are known, its statistics are not."""
    cut = until(files, season, week)
    played = {(g["season"], g["week"], g["home"]): g for g in files.schedule}
    ahead = [g for g in cut.schedule if g["away_score"] is None and g["season"] == season and g["gameday"]]
    day = min(g["gameday"] for g in ahead)
    schedule = [{**g, **{k: played[g["season"], g["week"], g["home"]][k] for k in ("away_score", "home_score")}} if g["gameday"] == day else g for g in cut.schedule]
    assert schedule != cut.schedule                       # the source knows the scores
    return cut._replace(schedule=schedule)


def odd_games(files):
    """The coming games in every form that can happen: no line, spread 0, neutral site, no date, no time, every kind of roof."""
    forms = [{"away_spread": None, "home_spread": None, "total_line": None, "roof": None}, {"away_spread": 0, "home_spread": 0, "total_line": 44, "roof": "dome"},
             {"neutral": 1, "away_spread": 7, "home_spread": -7, "roof": "closed"}, {"gametime": None, "roof": "open", "total_line": None},
             {"gameday": None, "gametime": None}, {"away_rest": None}]
    ahead = [(g["season"], g["week"]) for g in files.schedule if g["away_score"] is None]
    if ahead.count(min(ahead, default=None)) < len(forms):       # too few games are left in this week, or none at all
        files = until(files, 2026, 15)
        ahead = [(g["season"], g["week"]) for g in files.schedule if g["away_score"] is None]
    coming, todo = min(ahead), iter(forms)
    out = [{**g, **next(todo, {})} if g["away_score"] is None and (g["season"], g["week"]) == coming else g for g in files.schedule]
    assert next(todo, None) is None
    return files._replace(schedule=out)


@pytest.fixture(scope="module")
def worlds(files, rules):
    latest, week = files.about["data_season"], files.about["data_week"]
    make = {"today": lambda: files, "odd games": lambda: odd_games(files), "week 2": lambda: until(files, latest, 2), "before week 1": lambda: until(files, latest - 1, 22),
            "no coming games": lambda: until(files, latest - 1, 22, coming=False), "playoffs": lambda: until(files, latest - 1, 19), "week off": lambda: until(files, latest, 6)}
    assert week > 6
    built: dict[str, tuple] = {}

    def world(name: str):
        if name not in built:
            data = tables.build(make[name](), rules)
            built[name] = data, oracle.World(data, tables.COLUMNS, date.fromisoformat(data["About"][0][3][:10]))
        return built[name]
    return world


@pytest.fixture(scope="module")
def tabs(worlds):
    """The designed tabs, and a check of all their formulas for one choice in one world."""
    data, _ = worlds("today")
    styles = book.Styles()
    made = screens.Screens(book.rw.Strings(), styles, book.Looks(styles), [*book.FRONT_TABS, tab_names.SCORING, tab_names.GLOSSARY, tab_names.CHECKS], data)
    made.loaded = "today"
    return made


def constant(formula: str) -> bool:
    return re.fullmatch(r'(?:"[^"]*"|&|CHAR\(10\))*', formula) is not None


def equal(got, want) -> bool:
    if isinstance(got, (int, float)) and isinstance(want, (int, float)) and not isinstance(got, bool):
        return abs(got - want) < 1e-7
    return got == want or got in ("", None) and want in ("", None)


def differences(made, values: dict, expected: dict) -> list[str]:
    out = []
    for tab, want in expected.items():
        formulas = {f"{col_letter(c)}{r}" for r, row in made.sheets[tab].cells.items() for c, (v, _) in row.items() if isinstance(v, book.F) and not constant(v.text)}
        for ref in sorted(formulas | set(want)):
            if not equal(values[tab].get(ref), want.get(ref)):
                out.append(f"{tab}!{ref}: {values[tab].get(ref)!r}, expected {want.get(ref)!r}")
    return out


def check(made, worlds, world: str, **picks) -> dict[str, dict[str, object]]:
    data, truth = worlds(world)
    if made.loaded != world:
        made.load(data)
        made.loaded = world
    if "season" not in picks:
        picks["season"] = truth.cur
    if "game" not in picks:
        picks["game"] = truth.upcoming[0]["game"] if truth.upcoming else OWN
    values = made.values({BOXES[k]: v for k, v in picks.items()})
    wrong = differences(made, values, truth.tabs(made.shop.picks._replace(**picks)))
    assert not wrong, f"{world}, {picks}: {len(wrong)} cells\n" + "\n".join(wrong[:12])
    return values


# ---------------------------------------------------------------- 1. every number, for many choices
def any_picks(truth, seed: int) -> dict[str, object]:
    pick = random.Random(seed).choice
    teams = [f"{c} {n}" for c, n in oracle.NAMES.items()]
    games = [u["game"] for u in truth.upcoming if u["week_no"] <= 2]
    prop_team = pick([t for t in teams if truth.squad(t.split()[0])])
    label, player = pick(truth.squad(prop_team.split()[0]))
    stat = pick([k for k, v in oracle.STATISTICS.items() if player["position"] in v[2].split()])
    seen = float(pick(truth.of_player[player["player_id"]])[oracle.STATISTICS[stat][0]])
    seasons = pick([s for s in truth.seasons.values() if s[0]["position"] in oracle.PLURAL])
    return {"game": pick(games * (seed % 3 == 0) + [OWN]), "away": pick(teams), "home": pick(teams), "where": pick(["Home team's stadium"] * 2 + [NEUTRAL]),
            "show": pick([s for s, _ in screens.SHOW]), "bet_game": pick(games * (seed % 2) + [SAME]), "prop_team": prop_team, "prop_player": label, "prop_stat": stat,
            "prop_line": pick([seen, seen + 0.5, seen + 0.5, None]), "prop_opponent": pick([NEXT] * 20 + teams), "position": seasons[0]["position"], "player": seasons[0]["player"],
            "team": f"{seasons[0]['team']} {oracle.NAMES[seasons[0]['team']]}", "season": pick(seasons)["season"]}


@pytest.mark.parametrize("block", range(5))
def test_every_number_for_forty_choices(tabs, worlds, block):
    for seed in range(8 * block, 8 * block + 8):
        check(tabs, worlds, "today", **any_picks(worlds("today")[1], seed))


@pytest.mark.parametrize("world", ["odd games", "week 2", "before week 1", "no coming games", "playoffs", "week off"])
def test_every_number_at_other_times_of_the_year(tabs, worlds, world):
    truth = worlds(world)[1]
    for seed in range(100, 104):
        check(tabs, worlds, world, **any_picks(truth, seed))
    if world == "odd games":
        for u in truth.upcoming[:7]:
            check(tabs, worlds, world, game=u["game"], prop_team=f"{u['home']} {oracle.NAMES[u['home']]}", prop_player=truth.squad(u["home"])[0][0], prop_stat="Passing yards", prop_line=None)


# ---------------------------------------------------------------- 2. every state, in words
def bar(values, tab: str) -> list[str]:
    return values[tab]["B2"].split("\n")


def test_empty_and_wrong_boxes_ask_for_a_choice(tabs, worlds):
    see = lambda **picks: check(tabs, worlds, "today", **picks)
    assert bar(see(game=None), tab_names.MATCHUP)[0] == bar(see(game="something"), tab_names.MATCHUP)[0] == "Choose a game in the yellow box"
    assert bar(see(game=None), tab_names.BETS)[0] == f"Choose a game on {tab_names.MATCHUP}, or one here"
    assert bar(see(game=OWN, away=None), tab_names.MATCHUP)[0] == "Choose the away team in box 2"
    assert bar(see(game=OWN, home="Houston"), tab_names.MATCHUP)[0] == "Choose the home team in box 3"
    assert bar(see(game=OWN, away="KC Chiefs", home="KC Chiefs"), tab_names.MATCHUP)[0] == "Choose two different teams"
    assert bar(see(game=OWN, where=None), tab_names.MATCHUP)[0] == "Choose in box 4 where they play"
    assert bar(see(bet_game=None), tab_names.BETS)[0] == "Choose a game in the yellow box"
    assert bar(see(prop_team=None), tab_names.PROPS_ONE)[0] == "Choose his team in box 1"
    assert bar(see(prop_player=None), tab_names.PROPS_ONE)[0] == "Choose a player in box 2"
    assert bar(see(prop_player="Josh Allen (QB)"), tab_names.PROPS_ONE)[0] == "Josh Allen (QB) is not in the list of SEA Seahawks: choose a player in box 2"
    assert bar(see(prop_stat="Passing yards"), tab_names.PROPS_ONE)[0] == "Choose in box 3 what to count for Jaxon Smith-Njigba"
    assert bar(see(prop_opponent="SEA Seahawks"), tab_names.PROPS_ONE)[1].startswith("Choose another opponent in box 5")
    assert bar(see(team=None), tab_names.HISTORY)[0] == "Choose his latest team in box 1"
    assert bar(see(position=None), tab_names.HISTORY)[0] == "Choose a position in box 2"
    assert bar(see(position="WR"), tab_names.HISTORY)[0] == "Josh Allen is not in the list of BUF Bills, WR: choose a player in box 3"
    assert bar(see(season=2001), tab_names.HISTORY)[0] == "Josh Allen has no regular season 2001 in this workbook: choose another one in box 4"
    assert bar(see(season=None), tab_names.HISTORY)[0] == "Choose a season in box 4"
    for tab in (tab_names.MATCHUP, tab_names.BETS):                 # nothing below the bar claims a number
        assert not [v for ref, v in see(game=None)[tab].items() if isinstance(v, (int, float)) and int(re.sub(r"\D", "", ref)) > 5 and ref[0] not in ("QRST" if tab == tab_names.BETS else "PQ")]
    for wrong in ("nothing", None):                      # the heading beside the box says what to do
        seen = see(show=wrong)[tab_names.MATCHUP]
        assert seen["B29"] == "2  Choose what to show in the box →" and seen["C32"] == "–"


@pytest.mark.parametrize("sign", ["*", "?*", "~", "* at *", "<>", "=*"])
def test_signs_that_stand_for_any_text_are_not_a_choice(tabs, worlds, sign):
    see = lambda **picks: check(tabs, worlds, "today", **picks)
    asks = lambda tab, start, **picks: bar(see(**picks), tab)[0].startswith(start)
    assert asks(tab_names.MATCHUP, "Choose a game", game=sign) and asks(tab_names.BETS, "Choose a game", bet_game=sign)
    assert asks(tab_names.MATCHUP, "Choose the away team", game=OWN, away=sign) and asks(tab_names.MATCHUP, "Choose the home team", game=OWN, home=sign) and asks(tab_names.MATCHUP, "Choose in box 4", game=OWN, where=sign)
    assert see(show=sign)[tab_names.MATCHUP]["B29"].startswith("2  Choose what to show")
    assert asks(tab_names.PROPS_ONE, "Choose his team", prop_team=sign) and asks(tab_names.PROPS_ONE, f"{sign} is not in the list", prop_player=sign)
    assert asks(tab_names.PROPS_ONE, "Choose in box 3", prop_stat=sign) and bar(see(prop_opponent=sign), tab_names.PROPS_ONE)[1].startswith("Choose another opponent")
    assert asks(tab_names.HISTORY, "Choose his latest team", team=sign) and asks(tab_names.HISTORY, "Choose a position", position=sign)
    assert asks(tab_names.HISTORY, f"{sign} is not in the list", player=sign) and asks(tab_names.HISTORY, "Josh Allen has no regular season", season=sign)


def test_the_place_comes_from_the_first_coming_game_of_the_two_teams(tabs, worlds):
    truth = worlds("before week 1")[1]
    games = truth.upcoming
    of = lambda a, b: [u for u in games if {u["away"], u["home"]} == {a, b}]
    seen = set()
    for u in games:
        both = of(u["away"], u["home"])
        if u is not both[0]:
            continue
        team, opponent = (u["away"], u["home"]) if len(seen) % 2 else (u["home"], u["away"])
        kind = ("neutral" if u["neutral"] else "twice" if len(both) == 2 else "once", team == u["home"], truth.coming(team) is u)
        if kind in seen or not truth.squad(team):
            continue
        seen.add(kind)
        label, player = truth.squad(team)[0]
        full = lambda t: f"{t} {oracle.NAMES[t]}"
        values = check(tabs, worlds, "before week 1", prop_team=full(team), prop_player=label, prop_stat="Fantasy points", prop_opponent=full(opponent), prop_line=None)[tab_names.PROPS_ONE]
        where = "at a neutral site" if u["neutral"] else "at home" if team == u["home"] else "away"
        assert values["B9"] == f"{where[0].upper()}{where[1:]}, like this game?" and values["B27"].startswith(f"This game: {where}")
    assert {k[0] for k in seen} == {"neutral", "twice", "once"} and len(seen) >= 8
    team, other = next((a, b) for a in oracle.NAMES for b in oracle.NAMES if a < b and not of(a, b))
    values = check(tabs, worlds, "before week 1", prop_team=f"{team} {oracle.NAMES[team]}", prop_player=truth.squad(team)[0][0], prop_stat="Fantasy points", prop_opponent=f"{other} {oracle.NAMES[other]}", prop_line=None)[tab_names.PROPS_ONE]
    assert "no such game planned" in values["B2"] and "At home: " in values["E9"] and "Away: " in values["E9"]


def test_a_player_who_has_been_out_and_statistics_that_are_not_in(tabs, worlds):
    _, truth = worlds("today")
    regular = [s[0] for s in truth.seasons.values() if s[0]["position"] in oracle.PLURAL and s[0]["season"] == truth.cur]
    pick = lambda s: {"prop_team": f"{s['team']} {oracle.NAMES[s['team']]}", "prop_player": f"{s['player']} ({s['position']})", "prop_stat": "Fantasy points", "prop_line": None,
                      "team": f"{s['team']} {oracle.NAMES[s['team']]}", "position": s["position"], "player": s["player"]}
    last = lambda s: truth.of_player[s["player_id"]][0]
    warned = lambda values, tab: tabs.sheets[tab].conditions[0][1].endswith(f",{'p' if tab == tab_names.PROPS_ONE else 'y'}_out)") and "Has not played since week" in bar(values, tab)[1]
    for games, out in ((2, False), (3, True), (6, True)):
        s = next(s for s in regular if truth.missed(s["team"], last(s)) == games)
        values = check(tabs, worlds, "today", **pick(s))
        assert warned(values, tab_names.PROPS_ONE) is warned(values, tab_names.HISTORY) is out, games
        assert not warned(check(tabs, worlds, "today", **pick(s), season=truth.seasons[s["player_id"]][-1]["season"] if len(truth.seasons[s["player_id"]]) > 1 else 1999), tab_names.HISTORY)
    waiting = [g for g in truth.team_games if g["points_for"] is not None and g["fp_off"] is None and truth.of_team[g["team"]][0] is g]
    if waiting:
        s = next(s for s in regular if s["team"] == waiting[0]["team"] and truth.missed(s["team"], last(s)) == 0)
        values = check(tabs, worlds, "today", **pick(s))
        assert all(f"(week {waiting[0]['week']} statistics not in yet)" in values[tab]["B2"] for tab in (tab_names.PROPS_ONE, tab_names.HISTORY))
    summer = worlds("no coming games")[1]                # between two seasons nobody is late
    s = next(s[0] for s in summer.seasons.values() if s[0]["position"] == "WR" and s[0]["season"] == summer.cur and summer.missed(s[0]["team"], summer.of_player[s[0]["player_id"]][0]) >= 3)
    values = check(tabs, worlds, "no coming games", **pick(s))
    assert not warned(values, tab_names.PROPS_ONE) and not warned(values, tab_names.HISTORY)


def test_players_sends_nobody_to_a_list_without_him(tabs, worlds):
    retired = check(tabs, worlds, "today", team="NO Saints", position="QB", player="Drew Brees", season=2019)[tab_names.HISTORY]
    assert retired["K6"] == "" and retired["K7"] == f"He is not on {tab_names.PROPS_ONE}. It lists only players with a game this season."
    active = check(tabs, worlds, "today")[tab_names.HISTORY]
    assert active["K6"] == f"Go to {tab_names.PROPS_ONE} →" and active["K7"].endswith("choose him there.")


def test_the_check_marks_and_few(tabs, worlds):
    """The conditional formats of Matchup, worked out for each cell and compared with the rule in words (U2, U3)."""
    _, truth = worlds("today")
    sheet, skin = tabs.sheets[tab_names.MATCHUP], tabs.shop.skin
    ticks = marked = 0
    for picks in ({}, {"game": OWN, "away": "KC Chiefs", "home": "PHI Eagles", "where": NEUTRAL}, {"game": OWN, "away": "SEA Seahawks", "home": "SF 49ers"}, {"game": None}):
        values = check(tabs, worlds, "today", **picks)[tab_names.MATCHUP]
        get = lambda ref: values.get(ref) if isinstance(values.get(ref), (int, float)) else None
        found = {skin.TICK: set(), skin.FEW: set()}
        calc = screens.Calculator({"x": {}}, {})
        for area, formula, look in sheet.conditions:
            if look not in found or "SEARCH" in formula:
                continue
            (a, first), (b, last) = (re.fullmatch(r"([A-Z]+)(\d+)", x).groups() for x in area.split(":"))
            for r in range(int(first), int(last) + 1):
                text = re.sub(r"\$([A-Z])(\d+)", lambda m: f"{m[1]}{int(m[2]) + r - int(first)}", formula).replace("ROW()", str(r))
                calc.cells["x"] = {(int(m[1:]), book._col(m[0])): values.get(m) for m in re.findall(r"\b[A-Z]\d+\b", text)}
                calc.values.clear()
                if calc.scalar(calc.compile(text, "x")()):
                    found[look] |= {f"{chr(c)}{r}" for c in range(ord(a), ord(b) + 1)}
        want = {skin.TICK: set(), skin.FEW: set()}
        for rows, gap, least, better in ((range(17, 29), 1, 5, {"EF": 1, "GH": -1}), (range(68, 80), 5, 5, {"CD": 1, "EF": -1, "GH": 1}), (range(84, 95), 5, 5, {"CD": 1, "EF": -1, "GH": 1}),
                                         (range(43, 47), 5, 3, {"EF": 1, "GH": 1})):
            for r in rows:
                n = values[f"P{r}"], values[f"Q{r}"]
                for (a, b), sign in better.items():
                    x, y = get(f"{a}{r}"), get(f"{b}{r}")
                    if x is not None and y is not None and (n[1] if least == 3 else min(n)) >= least and round(abs(x - y), 9) >= gap:
                        want[skin.TICK].add(f"{a if (x > y) == (sign > 0) else b}{r}")
                if least == 3:
                    want[skin.FEW] |= ({f"D{r}"} if 0 < n[0] < 3 else set()) | ({f"{c}{r}" for c in "EFGH"} if 0 < n[1] < 3 else set())
                elif r not in (23, 74):
                    want[skin.FEW] |= ({f"{c}{r}" for c in "CEG"} if 0 < n[0] < 5 else set()) | ({f"{c}{r}" for c in "DFH"} if 0 < n[1] < 5 else set())
        assert found == want, picks
        ticks, marked = ticks + len(want[skin.TICK]), marked + len(want[skin.FEW])
    assert ticks > 60 and marked > 10


def test_the_colors_of_game_bets(tabs, worlds):
    """Which cells of Game Bets are green, red, slanted, blue or brown, against the numbers behind them."""
    _, truth = worlds("today")
    sheet, skin = tabs.sheets[tab_names.BETS], tabs.shop.skin
    names = {skin.EASY: "good", skin.BEATS: "good", skin.HARD: "bad", skin.LOSES: "bad", skin.FEW: "few", skin.AWAY: "away", skin.HOME: "home", skin.AWAY_2: "dark away", skin.HOME_2: "dark home"}
    col = lambda c: book._col(c)
    seen = {}
    for picks in ({}, {"game": OWN, "away": "KC Chiefs", "home": "PHI Eagles", "where": NEUTRAL}, {"game": OWN, "away": "GB Packers", "home": "CHI Bears"}, {"game": OWN, "away": "KC Chiefs", "home": "BUF Bills"}, {"game": None}):
        values = check(tabs, worlds, "today", **picks, bet_game=SAME)
        shown, single = values[tab_names.BETS], values["Lists"]
        code = {n: single.get(ref.split("!")[1].replace("$", "")) for n, ref in tabs.shop.names.items() if n in ("b_a", "b_h")}
        calc, found = screens.Calculator({"x": {}}, {}), {}
        for area, formula, look in sheet.conditions:
            if look not in names:
                continue
            (a, first), (b, last) = (re.fullmatch(r"([A-Z]+)(\d+)", x).groups() for x in area.split(":"))
            for r in range(int(first), int(last) + 1):
                for c in range(col(a), col(b) + 1):
                    text = re.sub(r"(\$?)\b([A-Z])(\$?)(\d+)\b", lambda m: (m[2] if m[1] else col_letter(col(m[2]) + c - col(a))) + str(int(m[4]) if m[3] else int(m[4]) + r - int(first)), formula)
                    text = re.sub(r"\bb_[ah]\b", lambda m: f'"{code[m[0]] or ""}"', text).replace("ROW()", str(r))
                    calc.cells["x"] = {(int(m[1:]), col(m[0])): shown.get(m) for m in re.findall(r"\b[A-Z]\d+\b", text)}
                    calc.values.clear()
                    if calc.scalar(calc.compile(text, "x")()):
                        found.setdefault(f"{col_letter(c)}{r}", names[look])
        want = {}
        paint = lambda columns, r, look: want.update({f"{c}{r}": look for c in columns} if look else {})
        for r in (10, 11, 12, 18, 24):                   # the records on top: the sign or "(few)" in the text says the same
            for columns in ("BCDEF", "KLMNO"):
                text = str(shown.get(f"{columns[0]}{r}") or "")
                paint(columns, r, {"✓": "good", "✗": "bad"}.get(text[:1]) or ("few" if "(few)" in text else None))
        for r in (14, 15):
            for columns in ("BCDEF", "KLMNO"):
                paint(columns, r, "few" if "(few)" in str(shown.get(f"{columns[0]}{r}")) else None)
        for r in (19, 20):
            for c in "BCDEFKLMNO":
                paint(c, r, {"✓": "good", "✗": "bad"}.get(str(shown.get(f"{c}{r}") or "")[:1]))
        side = lambda text, dark: {code["b_a"]: "dark away" if dark else "away", code["b_h"]: "dark home" if dark else "home"}.get(str(text or "?").split()[0])        # darker on every second row
        for r in range(26, 31):
            paint("DE", r, side(shown.get(f"D{r}"), r % 2))
            paint("IJ", r, {"✓": "good", "✗": "bad"}.get(str(shown.get(f"I{r}") or "")[:1]))
            paint("KL", r, side(shown.get(f"K{r}"), r % 2))
        for r in range(42, 58):
            for columns, few, n, mark in (("E", "EGHK", "Q", "S"), ("F", "FIJL", "R", "T")):
                paint(few, r, "few" if 0 < shown[f"{n}{r}"] < 5 and r != 50 else None)
                paint(columns, r, {1: "good", -1: "bad"}.get(shown[f"{mark}{r}"]))
            paint("MNO", r, "few" if "(few)" in str(shown.get(f"M{r}")) else None)
        for r in range(78, 104):
            paint("E", r, side(shown.get(f"E{r}"), r % 2))
            paint("IJ", r, side(shown.get(f"I{r}"), r % 2))
        assert found == want, picks
        for look in want.values():
            seen[look] = seen.get(look, 0) + 1
    assert set(seen) == {"good", "bad", "few", "away", "home", "dark away", "dark home"} and min(seen.values()) > 20


def test_every_form_of_the_answers_on_game_bets(tabs, worlds):
    """The odd games of a fixture have no line, spread 0, a whole number, a neutral site; other pairings met never, or not often."""
    _, odd = worlds("odd games")
    see = lambda **picks: check(tabs, worlds, "odd games", **picks)[tab_names.BETS]
    games = {(u["away_spread"], u["total_line"], u["neutral"]): see(bet_game=u["game"]) for u in odd.upcoming}
    said = {str(v[c]) for v in games.values() for c in ("B8", "G8", "K8", "G6")}
    for part in ("no spread posted yet", "beats it by winning", "No over/under posted yet", "Over/under 44: over is 45 or more points (exactly 44: bet returned)", "v (neutral site)", "(exactly 7: bet returned)"):
        assert any(part in x for x in said), part
    full = lambda t: f"{t} {oracle.NAMES[t]}"
    pairs = {(a, h): sum(g["opponent"] == h for g in odd.of_team[a]) for a in oracle.NAMES for h in oracle.NAMES if a < h}
    seen = set()
    for (a, h), n in sorted(pairs.items(), key=lambda x: x[1]):
        if n not in seen and (n < 6 or n > 15):
            seen.add(n)
            values = see(game=OWN, away=full(a), home=full(h), bet_game=SAME)
            assert values["G6"].endswith("your own pairing") and values["B8"] == "only coming games have a line" and (values["B26"] in ("", None)) == (n == 0)
            assert ("(few)" in values["B24"]) == (0 < n < 3) and ("have not met" in values["G24"]) == (n == 0)
    assert min(seen) <= 2 and max(seen) > 15
    tables_ = [see(game=OWN, away=full(a), home=full(h), bet_game=SAME) for a, h in sorted(pairs, key=lambda p: -sum(g["opponent"] == p[1] and g["beat_spread"] == "push" for g in odd.of_team[p[0]]))[:4]]
    assert any("= push" == v[f"I{r}"] for v in tables_ for r in range(26, 31)) or any(v[f"I{r}"] == "push" for v in tables_ for r in range(78, 104))


def test_what_beats_a_spread(tabs, worlds):
    """All spreads of half a point and more, on both sides, in the words of the tab."""
    data, _ = worlds("today")
    at = tables.COLUMNS["Upcoming"].index
    for own in (0, 0.5, 1, 1.5, 2, 3, 3.5, 10, 14.5):
        for sign in (1, -1):
            changed = {**data, "Upcoming": [list(r) for r in data["Upcoming"]]}
            changed["Upcoming"][0][at("away_spread")] = sign * own
            tabs.load(changed)
            tabs.loaded = None
            values = tabs.values()
            truth = oracle.World(changed, tables.COLUMNS, date.fromisoformat(changed["About"][0][3][:10]))
            assert not differences(tabs, {tab_names.BETS: values[tab_names.BETS]}, {tab_names.BETS: truth.tabs(tabs.shop.picks)[tab_names.BETS]}), sign * own


def test_the_typed_line(tabs, worlds):
    see = lambda line, **picks: check(tabs, worlds, "today", prop_line=line, **picks)[tab_names.PROPS_ONE]
    assert see(None)["B2"].startswith("Jaxon Smith-Njigba, receiving yards, no line typed: averages only") and see(None)["C28"] == "–"
    assert see("abc")["B2"].startswith("Box 4 needs a number") and see(-5)["B2"].startswith("Box 4 needs a number")
    left_over = see(99.5, prop_stat="Catches")           # U7: yards typed, then another statistic chosen
    assert left_over["B2"].startswith("Is 99.5 still the right line for catches?") and left_over["C7"].endswith(" catches a game") and left_over["C28"] == "–"
    assert "your line: 0.5" in see(0.5, prop_stat="Rushing yards", prop_team="KC Chiefs", prop_player=next(p for p, s in worlds("today")[1].squad("KC") if s["position"] == "TE"))["B2"]


def test_a_game_that_has_left_the_list_and_a_game_whose_date_has_passed(tabs, worlds):
    data, truth = worlds("today")
    old = check(tabs, worlds, "today", game="HOU at PHI · Thu Dec 24")
    assert old[tab_names.MATCHUP]["B2"] == "HOU at PHI · no longer in the list of coming games\nIt has been played, or it was moved. Choose another game in the yellow box."
    assert old[tab_names.BETS]["E34"] == "No spread"
    u = truth.upcoming[0]
    later = date.fromordinal(u["gameday"].toordinal() + 1)
    tabs.load(data, today=later)
    tabs.loaded = None
    values = tabs.values()
    assert not differences(tabs, values, oracle.World(data, tables.COLUMNS, later).tabs(tabs.shop.picks))
    assert values["Home"][f"I{oracle.NEXT + 2}"] == "date has passed"
    assert bar(values, tab_names.MATCHUP)[1] == bar(values, tab_names.BETS)[1] == "This game's date has passed. The result is not in this copy."


def test_a_score_without_player_statistics(tabs, worlds):
    """HOU at PHI, week 16: the score is known, the fantasy points are not."""
    _, truth = worlds("today")
    waiting = [g for g in truth.team_games if g["points_for"] is not None and g["fp_off"] is None]
    if not waiting:
        pytest.skip("every score has its player statistics")
    g = next(g for g in waiting if g["venue"] != "Home")
    values = check(tabs, worlds, "today", game=OWN, away=f"{g['team']} {oracle.NAMES[g['team']]}", home=f"{g['opponent']} {oracle.NAMES[g['opponent']]}")[tab_names.MATCHUP]
    assert values["E100"] == values["H100"] == "–" and values["D100"] == f"{g['points_for']}–{g['points_against']}"
    assert "a score but no player statistics yet" in values["K41"]


def test_seasons_that_have_just_begun_or_ended(tabs, worlds):
    early = check(tabs, worlds, "week 2")
    last = worlds("week 2")[1].cur - 1
    assert early[tab_names.MATCHUP]["G6"] == f"last season ({last}), unless it says otherwise" and early[tab_names.MATCHUP]["B7"] == "Who scores more last season?"
    assert early[tab_names.MATCHUP]["B17"].endswith(f"({last})") and early[tab_names.MATCHUP]["B18"] == f"This season ({last + 1})"
    summer = check(tabs, worlds, "before week 1")
    assert summer[tab_names.MATCHUP]["B7"] == f"Who scores more in {last}?" and summer[tab_names.BETS]["E36"] == "First game of the season"
    nothing = check(tabs, worlds, "no coming games", bet_game=SAME)
    assert nothing["Home"][f"B{oracle.NEXT}"] == "No coming games in this copy" and nothing[tab_names.PROPS_ONE]["B2"].split("\n")[1].startswith("No coming game of SEA in this copy")
    assert check(tabs, worlds, "playoffs")["Home"][f"B{oracle.NEXT}"] == "Next games: Divisional"


def test_rookies_trades_injuries_and_playoffs(tabs, worlds):
    _, truth = worlds("today")
    regular = {k: v for k, v in truth.seasons.items() if v[0]["position"] in oracle.PLURAL and v[0]["season"] == truth.cur}
    name = lambda s: {"team": f"{s[0]['team']} {oracle.NAMES[s[0]['team']]}", "position": s[0]["position"], "player": s[0]["player"], "season": truth.cur}
    prop = lambda s: {"prop_team": name(s)["team"], "prop_player": f"{s[0]['player']} ({s[0]['position']})", "prop_stat": "Fantasy points", "prop_line": None}
    rookie = next(s for s in regular.values() if len(s) == 1 and s[0]["games"] >= 6)
    seen = check(tabs, worlds, "today", **name(rookie), **prop(rookie))
    assert seen[tab_names.HISTORY]["C8"] == "–" and seen[tab_names.HISTORY]["B25"] == "All seasons"
    traded = next(s for k, s in regular.items() if len({g["team"] for g in truth.of_player[k] if g["season"] == truth.cur}) > 1)
    seen = check(tabs, worlds, "today", **name(traded), **prop(traded))
    old = {g["team"] for g in truth.of_player[traded[0]["player_id"]] if g["season"] == truth.cur} - {traded[0]["team"]}
    assert any(str(seen[tab_names.HISTORY][f"C{r}"]).split()[0] in old for r in range(39, 61) if seen[tab_names.HISTORY][f"C{r}"])
    hurt = next(s for k, s in regular.items() if truth.of_player[k][0]["week"] <= truth.week - 4)
    seen = check(tabs, worlds, "today", **name(hurt), **prop(hurt))
    assert f" since week {truth.of_player[hurt[0]['player_id']][0]['week']}" in seen[tab_names.PROPS_ONE]["B2"]
    few = next(s for k, s in regular.items() if len(truth.of_player[k]) == 3)
    seen = check(tabs, worlds, "today", **name(few), **prop(few))
    chart = [v for ref, v in seen["Lists"].items() if ref.startswith(tabs.sheets[tab_names.PROPS_ONE].chart.series[0].column) and int(re.sub(r"\D", "", ref)) > 2]
    assert len(chart) == 10 and sum(isinstance(v, screens.ExcelError) for v in chart) == 7, "missing games are #N/A and never 0"
    deep = next(s for k, s in truth.seasons.items() if s[0]["position"] == "WR" and any(g["season_type"] == "POST" and g["season"] == s[-1]["season"] for g in truth.of_player[k]))
    seen = check(tabs, worlds, "today", **{**name(deep), "season": deep[-1]["season"]})
    assert str(seen[tab_names.HISTORY]["B39"]).startswith("Playoffs, week ")


def test_the_message_about_the_rules_stands_on_every_tab(tabs, worlds):
    data, _ = worlds("today")
    tabs.load(data, rules={"Rules_State": 3, "Rules_Line1": "Scoring changed, not applied yet", "Rules_Line2": "Click Data > Refresh All."})
    tabs.loaded = None
    values = tabs.values()
    for tab in VIEWS:
        assert bar(values, tab)[1] == "Scoring changed, not applied yet"
        assert ("B2:O2" if tab == tab_names.BETS else "B2:N2", "Rules_State<4") == (tabs.sheets[tab].conditions[0][0], re.search(r"Rules_State<4", tabs.sheets[tab].conditions[0][1])[0])


def test_saved_own_numbers_do_not_disturb_the_other_tabs(tabs, worlds):
    data, truth = worlds("today")
    tabs.load(data, rules={"Rules_State": 5, "Rules_Line1": "The league rules are in use. Your own numbers are saved but not used", "Rules_Line2": ""})
    tabs.loaded = None
    assert not differences(tabs, tabs.values(), truth.tabs(tabs.shop.picks))


def test_before_the_first_refresh(tabs):
    tabs.load({t: [] for t in book.LOADED})
    tabs.loaded = None
    values = tabs.values()
    for tab in VIEWS:
        assert bar(values, tab) == ["There are no numbers in this workbook yet", "Click Data > Refresh All. It takes a minute or two."]
        errors = {ref: v for ref, v in values[tab].items() if isinstance(v, screens.ExcelError)}
        assert not errors, tab
        numbers = [ref for ref, v in values[tab].items() if isinstance(v, (int, float)) and int(re.sub(r"\D", "", ref)) > 5 and ref[0] not in ("QRST" if tab == tab_names.BETS else "PQ")]
        assert not numbers, tab
    tabs.load({t: [] for t in book.LOADED}, rules=screens.UP_TO_DATE)
    assert bar(tabs.values(), tab_names.MATCHUP)[0] == "Some tables are empty: click Data > Refresh All"


# ---------------------------------------------------------------- 3. room, speed and form
def test_every_list_has_room_for_years(worlds):
    """Fails long before a list on the hidden tab is too short."""
    data, truth = worlds("today")
    assert len(truth.of_player) + 32 <= screens.PLAYERS - 300
    assert max(len({(g["season"], g["week"]) for g in v}) for v in truth.of_player.values()) <= screens.CAREER - 20
    team_rows = {t: sum(r[tables.COLUMNS["PlayerSeasons"].index("team")] == t for r in data["PlayerSeasons"]) for t in oracle.NAMES}
    assert max(team_rows.values()) <= screens.TEAM_ROWS - 40
    assert max(len(truth.squad(t)) for t in oracle.NAMES) <= screens.PROP_PLAYERS - 10
    latest = {}
    for s in truth.seasons.values():
        latest[s[0]["team"], s[0]["position"]] = latest.get((s[0]["team"], s[0]["position"]), 0) + 1
    assert max(latest.values()) <= screens.TEAM_PLAYERS - 20
    assert max(sum(g["opponent"] == o for g in truth.of_team[t]) for t in oracle.NAMES for o in oracle.NAMES if o != t) <= screens.MEETINGS - 2
    faced = [sum(g["opponent"] == o for g in v) for v in truth.of_player.values() if v[0]["position"] in oracle.PLURAL for o in {g["opponent"] for g in v}]
    assert max(faced) <= screens.AGAINST - 2
    assert truth.cur - truth.first + 1 <= screens.SEASONS
    assert screens.RECENT >= 2 * 21 and screens.WEEKS >= 22                      # 18 weeks and 4 rounds; the middle game needs last season too
    assert sum(u["week_no"] == 1 for u in truth.upcoming) <= screens.HOME_GAMES and sum(u["week_no"] <= 2 for u in truth.upcoming) < screens.GAMES_LISTED
    assert len(data["TeamGames"]) / 32 < 250


def test_formulas_are_classic_and_do_not_scan_the_big_table(tabs):
    modern = r"\b(FILTER|XLOOKUP|XMATCH|LET|LAMBDA|SORT|SORTBY|UNIQUE|SEQUENCE|TEXTJOIN|CONCAT|IFS|SWITCH|MAXIFS|MINIFS|TAKE|DROP|VSTACK|HSTACK|OFFSET|INDIRECT|NOW|RAND|TEXT|SUMPRODUCT|AGGREGATE)\("
    whole = 0
    for name, sheet in tabs.sheets.items():
        for r, row in sheet.cells.items():
            for c, (v, _) in row.items():
                if not isinstance(v, book.F):
                    continue
                assert not re.search(modern, v.text), (name, r, c)
                assert all(len(x) <= 255 for x in re.findall(r'"((?:[^"]|"")*)"', v.text)), (name, r, c)
                assert len(v.text) <= 8000
                bare = re.sub(r"INDEX\(PlayerGames\[[^()]*?\],", "INDEX(", re.sub(r"INDEX\(PlayerGames\[\[season\]:\[built_utc\]\],", "INDEX(", v.text)).replace("PlayerGames[[#Headers]", "")
                whole += bare.count("PlayerGames[")
    assert whole <= 5, "only the first row of a player and the number of rows are looked up in the whole table"
    for sheet in tabs.sheets.values():
        for _, formula, _ in sheet.conditions:
            assert "[" not in formula, "Excel allows no table names in a conditional format"
            assert "INDEX(" not in formula and "!" not in formula, "only cells of the same sheet, and names of single cells"
        for v in getattr(sheet, "validations", ()):
            assert "[" not in "".join(re.findall(r"<formula1>(.*?)</formula1>", v))
    assert not [n for n, ref in tabs.shop.names.items() if re.fullmatch(r"[A-Za-z]{1,3}\d+|[RrCc]\d*", n)], "no name that looks like a cell"


def test_a_choice_in_every_list_works(tabs, worlds):
    """The entries that the yellow boxes offer are the ones that the formulas know."""
    data, truth = worlds("today")
    tabs.load(data)
    tabs.loaded = "today"
    tabs.values()
    entries = lambda name: [v for v in tabs.calc.compile(name)().list() if v not in (None, "")]
    assert entries("l_games") == [OWN] + [u["game"] for u in truth.upcoming if u["week_no"] <= 2] and entries("l_bets")[0] == SAME
    assert entries("t_label") == [f"{c} {n}" for c, n in sorted(oracle.NAMES.items())] and entries("l_opponents") == [NEXT, *entries("t_label")]
    assert entries("p_list") == [label for label, _ in truth.squad("SEA")]
    assert entries("p_stats") == ["Receiving yards", "Catches", "Targets", "Receiving touchdowns", "Rushing yards", "Fantasy points"]
    assert entries("y_seasons") == [s["season"] for s in next(s for s in truth.seasons.values() if s[0]["player"] == "Josh Allen" and s[0]["position"] == "QB")]
    for name in re.findall(r"<formula1>([a-z]_\w+)</formula1>", "".join(v for s in tabs.sheets.values() for v in s.validations)):
        assert entries(name), name


# ---------------------------------------------------------------- 4. the file
@pytest.fixture(scope="module")
def package(files, tmp_path_factory):
    """The last two seasons of six teams."""
    at = {n: i for i, n in enumerate(files.names)}
    season, some = files.about["data_season"], {"KC", "BUF", "HOU", "PHI", "SEA", "LA"}
    games = [v for v in files.games if v[at["season"]] >= season - 1 and {v[at["team"]], v[at["opponent"]]} & some]
    schedule = [g for g in files.schedule if g["season"] >= season - 1]
    small = files._replace(games=games, schedule=schedule, about={**files.about, "player_rows": len(games), "game_rows": len(schedule)})
    path = tmp_path_factory.mktemp("screens") / "book.xlsx"
    config = load_config(NFL / "02-config")
    book.rw.write_package(path, book.build_parts(config, small, with_nba=False))       # test_nba_matchup.py: these tabs are the same with the new ones
    return path, tables.build(small, book.rules_in_use(book.rule_lines(config)))


def sheets_of(path: Path) -> dict[str, str]:
    """Tab: path of its part, in the order of the workbook."""
    with zipfile.ZipFile(path) as z:
        targets = dict(re.findall(r'Id="(\w+)"[^>]*?Target="([^"]+)"', z.read("xl/_rels/workbook.xml.rels").decode())) or \
            {b: a for a, b in re.findall(r'Target="([^"]+)"[^>]*?Id="(\w+)"', z.read("xl/_rels/workbook.xml.rels").decode())}
        return {n: "xl/" + targets[i] for n, i in re.findall(r'<sheet name="([^"]+)"[^>]*? r:id="(\w+)"', z.read("xl/workbook.xml").decode())}


def test_order_protection_and_yellow_boxes(package):
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.load_workbook(package[0])
    assert wb.sheetnames[:7] == [*VIEWS[:-1], tab_names.SCORING, tab_names.GLOSSARY]
    assert wb.sheetnames[-1] == "Lists" and wb["Lists"].sheet_state == "hidden" and wb.active.title == "Home"
    open_cells = {tab: {c.coordinate for row in wb[tab].iter_rows() for c in row if not c.protection.locked} for tab in VIEWS}
    for tab in VIEWS:
        p = wb[tab].protection
        assert p.sheet and not p.password and not p.hashValue, tab
        boxes = {ref for t, ref in BOXES.values() if t == tab}
        assert boxes <= open_cells[tab]
        merged = {c for m in wb[tab].merged_cells.ranges if m.start_cell.coordinate in boxes for c in (f"{col_letter(x)}{y}" for y, x in m.cells)}
        assert open_cells[tab] <= boxes | merged, f"{tab}: only the yellow boxes can be changed"
        listed = {str(r) for v in wb[tab].data_validations.dataValidation for r in v.sqref.ranges}
        assert {r.split(":")[0] for r in listed} == boxes, tab
        assert all(h.location.split("!")[0].strip("'") in wb.sheetnames for h in wb[tab]._hyperlinks)


def test_charts_are_filled_and_free_of_false_zeros(package):
    with zipfile.ZipFile(package[0]) as z:
        charts = [n for n in z.namelist() if n.startswith("xl/charts/")]
        assert len(charts) == 3
        for n in charts:
            text = z.read(n).decode()
            assert 'dispNaAsBlank val="1"' in text and '<c:dispBlanksAs val="gap"/>' in text and "<c:numCache>" in text and '<c:plotVisOnly val="0"/>' in text
            assert ElementTree.fromstring(text) is not None


def test_number_formats_leave_no_point_behind(package):
    with zipfile.ZipFile(package[0]) as z:
        formats = re.findall(r'formatCode="([^"]*)"', z.read("xl/styles.xml").decode())
    assert formats and not [f for f in formats if re.search(r"\.[#?]", f)], "Excel shows 65 as '65.' with #,##0.##"


@pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice (soffice) is not installed")
def test_libreoffice_shows_no_error_before_the_first_refresh(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    (tmp_path / "in").mkdir()
    book.rw.write_package(tmp_path / "in" / "empty.xlsx", book.build_parts(load_config(NFL / "02-config"), None, with_nba=False))
    subprocess.run([shutil.which("soffice"), f"-env:UserInstallation={(tmp_path / 'profile').as_uri()}", "--headless", "--convert-to", "xlsx", "--outdir", str(tmp_path), str(tmp_path / "in" / "empty.xlsx")],
                   check=True, capture_output=True, timeout=600)
    wb = openpyxl.load_workbook(tmp_path / "empty.xlsx", data_only=True)
    for tab in (*VIEWS, tab_names.SCORING, tab_names.CHECKS):
        assert not [c.coordinate for row in wb[tab].iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("#")], tab
        assert tab in (tab_names.CHECKS, tab_names.SCORING) or wb[tab]["B2"].value.startswith("There are no numbers in this workbook yet")


def test_no_personal_data_and_the_licence_on_every_tab(package):
    with zipfile.ZipFile(package[0]) as z:
        strings = "".join(ElementTree.fromstring(z.read("xl/sharedStrings.xml")).itertext())
    assert strings.count("nflverse (github.com/nflverse), CC BY 4.0, modified") >= 5
    assert not re.search(r"[\w.]+@[\w-]+\.\w|/home/|/Users/|MOCK-UP", strings)


def seen_in(sheet) -> dict[str, object]:
    """Cell: value. For an empty cell with a link openpyxl gives the address of the link."""
    return {c.coordinate: c.value for row in sheet.iter_rows() for c in row if c.value is not None and not (c.hyperlink and c.value == c.hyperlink.location)}


CHOICES = [                                              # for LibreOffice: every state once
    {}, {"game": OWN}, {"game": OWN, "away": "HOU Texans", "home": "PHI Eagles", "show": "Last 5 games", "prop_line": None, "season": 2025},
    {"game": OWN, "where": NEUTRAL, "show": "Home games", "prop_line": 3.5, "prop_stat": "Catches", "prop_opponent": "KC Chiefs", "season": 1999},
    {"game": "HOU at PHI · Thu Dec 24", "bet_game": None, "prop_stat": "Catches", "player": None}, {"game": None, "prop_player": None, "position": None},
    {"game": OWN, "away": "KC Chiefs", "home": "KC Chiefs", "prop_stat": None, "team": None}, {"prop_line": "abc", "prop_opponent": "SEA Seahawks", "season": None},
    {"game": "*", "bet_game": "* at *", "prop_team": "*", "team": "?*", "show": "*"}, {"game": OWN, "away": "*", "where": "?*", "prop_player": "*", "position": "*", "show": None},
    {"prop_stat": "*", "prop_opponent": "PHI*", "player": "*", "season": "*"}, {"prop_team": "PHI Eagles", "prop_player": "Jalen Hurts (QB)", "prop_stat": "Passing yards", "prop_line": 199.5, "prop_opponent": "SEA Seahawks"},
    {"prop_opponent": "ARI Cardinals", "team": "PHI Eagles", "player": "Jalen Hurts", "season": 2026}]


@pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice (soffice) is not installed")
def test_libreoffice_gives_the_same_values(package, tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    path, data = package
    parts = sheets_of(path)
    (tmp_path / "in").mkdir()
    for i, picks in enumerate(CHOICES):
        with zipfile.ZipFile(path) as z:
            new = {n: z.read(n) for n in z.namelist()}
        for tab in (*VIEWS, "Lists"):
            text = re.sub(r'(<c r="[A-Z]+\d+" s="\d+")(?: t="\w+")?>(<f>[^<]*</f>)<v>[^<]*</v>', r"\1>\2", new[parts[tab]].decode())
            for k, v in picks.items():
                if BOXES[k][0] == tab:
                    cell = "/>" if v is None else f"><v>{v}</v></c>" if isinstance(v, (int, float)) else f' t="inlineStr"><is><t>{v}</t></is></c>'
                    text, n = re.subn(rf'<c r="({BOXES[k][1]})" s="(\d+)"[^>]*?(?:/>|>.*?</c>)', lambda m: f'<c r="{m[1]}" s="{m[2]}"{cell}', text)
                    assert n == 1
            new[parts[tab]] = text.encode()
        book.rw.write_package(tmp_path / "in" / f"{i}.xlsx", new)
    subprocess.run([shutil.which("soffice"), f"-env:UserInstallation={(tmp_path / 'profile').as_uri()}", "--headless", "--convert-to", "xlsx", "--outdir", str(tmp_path),
                    *(str(tmp_path / "in" / f"{i}.xlsx") for i in range(len(CHOICES)))], check=True, capture_output=True, timeout=600)
    styles = book.Styles()
    made = screens.Screens(book.rw.Strings(), styles, book.Looks(styles), [*book.FRONT_TABS, tab_names.SCORING, tab_names.GLOSSARY, tab_names.CHECKS], data)
    truth = oracle.World(data, tables.COLUMNS, date.today())
    for i, picks in enumerate(CHOICES):
        wb = openpyxl.load_workbook(tmp_path / f"{i}.xlsx", data_only=True)
        got = {tab: seen_in(wb[tab]) for tab in VIEWS}
        expected = truth.tabs(made.shop.picks._replace(**picks))
        wrong = differences(made, got, expected)
        assert not wrong, f"{picks}: {len(wrong)} cells\n" + "\n".join(wrong[:12])
    stored = openpyxl.load_workbook(path, data_only=True)                       # the values that Protected View and phones show
    truth = oracle.World(data, tables.COLUMNS, date.fromisoformat(data["About"][0][3][:10]))
    got = {tab: seen_in(stored[tab]) for tab in VIEWS}
    assert not differences(made, got, truth.tabs(made.shop.picks))
