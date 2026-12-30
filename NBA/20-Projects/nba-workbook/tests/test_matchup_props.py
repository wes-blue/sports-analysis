"""Every number, text and mark on the Matchup Props sheet against a separate calculation, for different games, settings and rosters."""

import random
import shutil
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context

import openpyxl
import pytest

import fill
import marks
from cases import ABBR, FANTASY, GREEN, NOW, RED, SCORING, SEASONS, T, TEAM_IDS, clock, same, typed_points
from nbaworkbook.queries import OWN
from nbaworkbook.sheets import data
from nbaworkbook.sheets.style import NO_DATA

NAME = "Matchup Props"
PROPS = {"PTS": ("pts",), "REB": ("reb",), "AST": ("ast",), "3PM": ("fg3m",), "P+R+A": ("pts", "reb", "ast"), "P+R": ("pts", "reb"), "P+A": ("pts", "ast"),
         "R+A": ("reb", "ast"), "STL": ("stl",), "BLK": ("blk",), "S+B": ("stl", "blk"), "TOV": ("tov",), "FPTS": (), "EFF": (), "TS%": ()}
PG = {"EFF": "eff_pg", "3PM": "fg3m_pg", "P+R+A": "pra_pg", "P+R": "pr_pg", "P+A": "pa_pg", "R+A": "ra_pg", "S+B": "sb_pg"}
AVERAGES = ["This season", "Team, same position, everyone", "NBA, same position, 20+ MIN", "Past seasons", "Past seasons, home", "Past seasons, away",
            "Against the opponent, this season", "Against the opponent, past seasons"]
AWAY_TINT, HOME_TINT, NAVY = "E9EFF8", "FBEDE1", "1D2B4F"
TEAMS = {i: n for n, i in TEAM_IDS.items()}
ROWS = 40
PUBLISHED = {r["stat"]: float(r[SCORING] or 0) for r in fill.read(fill.SCORING)}
CASES = ("default", "picked", "typed", "moved", "gap", "crowded", "broken", "season", "nba", "shooting", "efficiency")


def nba_shooting() -> dict[str, float]:
    """TS% of all shots of the players with 20 or more minutes per game together, by position: from this season's single games."""
    groups = {r["player_id"]: r["position"] for r in T["PlayerSeasons"] if (r["season"], r["season_type"], r["is_total"]) == (NOW, "REG", 1) and r["min_pg"] >= 20}
    sums = {}
    for r in fill.read(fill.DATA / "player_games" / f"player_games_{NOW}.csv"):
        if r["season_type"] == "REG" and r["player_id"] in groups:
            total = sums.setdefault(groups[r["player_id"]], [0, 0, 0])
            for i, c in enumerate(("pts", "fga", "fta")):
                total[i] += int(r[c])
    return {position: 100 * pts / (2 * (fga + 0.44 * fta)) for position, (pts, fga, fta) in sums.items()}


NBA_SHOOTING = nba_shooting()


def team_of(player_id):
    return next(p["team_id"] for p in T["FantasyPlayers"] if p["player_id"] == player_id)


def settings() -> dict[str, tuple[dict, dict]]:
    """For each case: the yellow cells, and the tables that differ from the published ones."""
    names, players, coming = list(TEAM_IDS), T["FantasyPlayers"], T["UpcomingGames"]
    history = {(r["player_id"], r["split"]): r for r in T["PlayerHistory"]}
    # Whoever has past games against the team of today has changed teams
    moved = max((p for p in players if p["team"] and p["games"]), key=lambda p: history.get((p["player_id"], p["team"]), {}).get("past5_games", 0))
    met = max((t for t in ABBR.values() if t != moved["team"]), key=lambda t: history.get((moved["player_id"], t), {}).get("now_games", 0))
    rival = next(i for i, t in ABBR.items() if t == met)
    a, h = names[7], names[12]

    def roster(change):
        return [p | change(p) for p in players]
    some = [p["player_id"] for p in players if p["team_id"] not in (TEAM_IDS[a], TEAM_IDS[h])][:9]
    first = coming[0] if coming else {"away_team_id": TEAM_IDS[a], "home_team_id": TEAM_IDS[h]}
    idle = max((p["player_id"] for p in players if p["team_id"] == TEAM_IDS[h] and p["position"] == "F"), key=int)
    any_game = {} if coming else {"MpAwayPick": a, "MpHomePick": h}
    last = {"MpGamePick": coming[-1]["game"]} if coming else any_game
    mates = [p["player"] for p in players if p["team_id"] == moved["team_id"] and p["player_id"] != moved["player_id"]]
    return {
        "default": (any_game, {}),
        "picked": (last | {"MpPastPick": 3, "MpAveragePick": AVERAGES[1], "MpBarPick": "REB", "MpPropPick": "P+R+A"}, {}),
        "typed": ({"MpAwayPick": names[24], "MpHomePick": names[3], "MpPastPick": 9, "MpAveragePick": AVERAGES[4], "MpBarPick": "TOV", "MpPropPick": "TOV"}, {}),
        "moved": ({"MpAwayPick": TEAMS[rival], "MpHomePick": TEAMS[moved["team_id"]], "MpAveragePick": AVERAGES[6], "MpBarPick": "FPTS", "MpPropPick": "S+B", "MpHomePlayer": moved["player"],
                   "MpAwayPlayer": mates[0]}, {}),
        # No center on the away team, where all have the same minutes; at home, players without a position or minutes, and one with 0
        "gap": ({"MpAwayPick": a, "MpHomePick": h, "MpAveragePick": AVERAGES[5], "MpBarPick": "EFF", "MpPropPick": "R+A"},
                {"FantasyPlayers": roster(lambda p: {"position": "F"} if p["team_id"] == TEAM_IDS[a] and p["position"] == "C" else
                                          {"position": None, "mix_min": 0 if p["player_id"] == idle else None} if p["team_id"] == TEAM_IDS[h] and p["position"] == "F" else {"mix_min": 12.5} if p["team_id"] == TEAM_IDS[a] else {})}),
        "crowded": ({"MpAwayPick": a, "MpHomePick": h, "MpAveragePick": AVERAGES[3], "MpBarPick": "S+B", "MpPropPick": "TS%", "MpPastPick": "3"},
                    {"FantasyPlayers": roster(lambda p: {"team_id": TEAM_IDS[a], "team": ABBR[TEAM_IDS[a]]} if p["player_id"] in some else {})}),
        "broken": ({"MpGamePick": "2001-01-01 A at B", "MpAwayPick": a, "MpHomePick": "Nobody", "MpPastPick": 4, "MpAveragePick": "Median", "MpBarPick": "Dunks", "MpPropPick": 7,
                    "MpAwayPlayer": "Nobody Atall", "MpHomePlayer": 12} if coming else {"MpAwayPick": a, "MpHomePick": h}, {}),
        # Everyone of one team is out
        "season": (any_game | ({"MpHomePick": "Nobody"} if coming else {}) | {"MpAveragePick": AVERAGES[0], "MpBarPick": "3PM"}, {"FantasyPlayers": roster(lambda p: {"missed": 9} if p["team_id"] == first["home_team_id"] else {})}),
        "nba": (any_game | ({"MpAwayPick": a} if coming else {}) | {"MpAveragePick": AVERAGES[2], "MpBarPick": "R+A", "MpPropPick": "BLK"}, {}),
        # With the points typed on the Fantasy sheet: as at the refresh, and with others typed since, which do not count yet
        "shooting": ({"MpAwayPick": TEAMS[rival], "MpHomePick": TEAMS[moved["team_id"]], "MpAveragePick": AVERAGES[7], "MpPastPick": 9, "MpBarPick": "TS%", "MpPropPick": "FPTS",
                      "MpHomePlayer": moved["player"], "ScoringPick": OWN} | typed_points(fill.MINE), {}),
        "efficiency": ({"MpAwayPick": names[17], "MpHomePick": names[21], "MpAveragePick": AVERAGES[1], "MpBarPick": "TS%", "MpPropPick": "EFF", "ScoringPick": OWN} | typed_points(fill.MINE | {"reb": 4}), {}),
    }


class Case:
    def __init__(self, name: str, picks: dict, more: dict) -> None:
        self.name, self.picks = name, picks
        self.players = more.get("FantasyPlayers", T["FantasyPlayers"])
        teams, coming, game = {t: TEAM_IDS.get(picks.get(f"Mp{t}Pick")) for t in ("Away", "Home")}, T["UpcomingGames"], None
        if not all(teams.values()) or teams["Away"] == teams["Home"]:
            game = next((g for g in coming if g["game"] == picks.get("MpGamePick")), coming[0])
            teams = {"Away": game["away_team_id"], "Home": game["home_team_id"]}
        self.game, self.teams = game, teams
        self.own = picks.get("ScoringPick") == OWN
        self.points = {"FPTS": fill.counted(fill.MINE if self.own else PUBLISHED), "EFF": fill.EFFICIENCY}
        self.past = {3: "past3", "3": "past3", 9: "past9"}.get(picks.get("MpPastPick"), "past5")
        self.shown = AVERAGES.index(picks["MpAveragePick"]) if picks.get("MpAveragePick") in AVERAGES else 7
        self.bar, self.prop = (picks.get(k) if picks.get(k) in PROPS else "PTS" for k in ("MpBarPick", "MpPropPick"))
        order = {"G": 0, "F": 1, "C": 2}
        both = [p for p in self.players if p["team_id"] in teams.values()]
        self.listed = sorted(both, key=lambda p: (order.get(p["position"], 3), p["team_id"] == teams["Home"], p["mix_min"] is None, -(p["mix_min"] or 0), int(p["player_id"])))
        ids = {p["player_id"] for p in both}
        self.history = [r for i, r in enumerate(T["PlayerHistory"]) if name == "default" or r["player_id"] in ids or i % 40 == 0]
        self.totals = {(r["player_id"], r["split"]): r for r in self.history}
        self.rows = {t: T[t] for t in ("UpcomingGames", "Teams", "Seasons", "Status", "Scoring")} | {
            "PlayerSeasons": [r for r in T["PlayerSeasons"] if r["season"] >= NOW - 1], "FantasyPlayers": self.players, "PlayerHistory": self.history}

    def written(self) -> dict:                  # a person sorted the data sheets in another way
        return {t: random.Random(9).sample(r, len(r)) for t, r in self.rows.items()} if self.name in ("typed", "gap", "crowded") else self.rows

    def average(self, p: dict, which: int, prop: str):
        """The average and the games behind it."""
        parts, side = PROPS[prop], "Home" if p["team_id"] == self.teams["Home"] else "Away"
        if which == 2 and prop == "TS%":
            return NBA_SHOOTING.get(p["position"]), None
        if which == 2:
            key = {"FPTS": f"fp_{OWN}_pg" if self.own else FANTASY}.get(prop) or PG.get(prop, f"{(*parts, '')[0]}_pg")
            group = [r[key] for r in T["PlayerSeasons"] if (r["season"], r["season_type"], r["is_total"], r["position"]) == (NOW, "REG", 1, p["position"])
                     and r["min_pg"] >= 20]
            return (sum(group) / len(group) if group and p["position"] else None), None
        part = "now" if which in (0, 1, 6) else self.past
        if which == 1:
            found = [self.totals.get((q["player_id"], "ALL"), {}) for q in self.listed if (q["team_id"], q["position"]) == (p["team_id"], p["position"])]
        else:
            opponent = ABBR[self.teams["Away" if side == "Home" else "Home"]]
            found = [self.totals.get((p["player_id"], {4: "HOME", 5: "AWAY", 6: opponent, 7: opponent}.get(which, "ALL")), {})]
        games = sum(r.get(f"{part}_games", 0) for r in found)

        def total(c: str) -> int:
            return total("reb") - total("oreb") if c == "dreb" else sum(r.get(f"{part}_{c}", 0) for r in found)
        if prop == "TS%":
            shots = 2 * (total("fga") + 0.44 * total("fta"))
            return (100 * total("pts") / shots if shots else None), games
        points = self.points.get(prop) or dict.fromkeys(parts, 1)
        return (sum(each * total(c) for c, each in points.items()) / games if games else None), games

    def minutes(self, p: dict):
        r = self.totals.get((p["player_id"], "ALL"), {})
        return r["now_min"] / r["now_games"] if r.get("now_games") else None

    def ready(self, team: str) -> list[dict]:
        """Those who are not out, most minutes first."""
        mine = [p for p in self.listed if p["team_id"] == self.teams[team] and self.average(p, 0, "PTS")[1] and (p["missed"] or 0) < 5]
        return sorted(mine, key=lambda p: (p["mix_min"] is None, -(p["mix_min"] or 0), int(p["player_id"])))

    def fill(self, cell):
        return self.marks.get((NAME, cell.coordinate), {}).get("fill")

    def mark(self, p: dict, which: int, prop: str):
        """The arrow and the fill of an average, or none."""
        (value, games), (own, played) = self.average(p, which, prop), self.average(p, 0, prop)
        if which < 3 or games < 5 or played < 5 or None in (value, own):
            return None, None
        up, down = (d >= 0.5 - 1e-7 and 10 * d >= abs(own) - 1e-6 for d in (value - own, own - value))
        better = up != (prop == "TOV")
        return ("▲" if up else "▼", GREEN if better else RED) if up or down else (None, None)

    def check(self, cell, p: dict, which: int, prop: str, tint: str | None) -> None:
        value, games = self.average(p, which, prop)
        same(cell, value, (p["player"], AVERAGES[which], prop))
        arrow, color = self.mark(p, which, prop)
        look = self.marks.get((NAME, cell.coordinate), {})
        assert look.get("fill") == (color or tint), (cell.coordinate, p["player"], AVERAGES[which], prop)
        assert look.get("format") == (f'"{arrow}" 0.0_)' if arrow else None), cell.coordinate
        few = games is not None and games < 5
        assert (cell.coordinate in self.grey) == (few and which != 1), cell.coordinate


def _calculate(name, how, folder, rules):
    data.BLOCKS, data.LEAGUE_ROWS = {}, ()
    case = Case(name, *how)
    fill.write(folder / "book.xlsx", case.written(), case.picks, (marks.sheet(rules),))
    return fill.calculate(folder / "book.xlsx", folder), case


@pytest.fixture(scope="module")
def found(tmp_path_factory):
    if not shutil.which("soffice"):
        pytest.skip("needs LibreOffice")
    empty = tmp_path_factory.mktemp("empty") / "empty.xlsx"
    fill.write(empty, {})
    rules, cases = marks.rules(empty, (NAME,)), {}
    with ProcessPoolExecutor(4, mp_context=get_context("fork")) as pool:
        for name, job in {n: pool.submit(_calculate, n, how, tmp_path_factory.mktemp(n), rules) for n, how in settings().items()}.items():
            path, case = job.result()
            case.book = fill.read_analysis(path)
            case.ws, case.marks = case.book[NAME], marks.shown(case.book, rules)
            true = [(cell, formula) for r, (_, cell, formula, _) in enumerate(rules, start=1) if case.book["Marks"].cell(r, 1).value == 1]
            case.grey, case.lines = {c for c, f in true if f.endswith("<5)")}, {c for c, f in true if f.endswith("=MpCount+1)")}
            case.top1, case.top2, case.top3 = (next(r for r in range(1, 130) if str(case.ws.cell(r, 2).value).startswith(f"View {n}:")) for n in (1, 2, 3))
            cases[name] = case
    return cases


@pytest.fixture(params=CASES)
def case(request, found):
    return found[request.param]


def test_the_game(case):
    ws, game = case.ws, case.game
    assert (ws["D4"].value, ws["N4"].value) == (TEAMS[case.teams["Away"]], TEAMS[case.teams["Home"]])
    assert ws["L4"].value == ("at (neutral)" if game and game["neutral_site"] else "at")
    assert ws["B4"].value == (f"{game['game_date']:%a, %b} {game['game_date'].day}" + (f", {clock(game['tipoff_et'])} ET" if game["tipoff_et"] else "") if game else "Your own pick")
    assert (ws["N3"].value or "") == ("The game you picked is no longer listed. This is the next one." if case.name == "broken" else
                                      "Pick both teams from the list. Until then, the upcoming game is shown." if case.name in ("season", "nba") and game else "")
    notes = [str(ws.cell(r, 2).value) for r in range(1, ws.max_row + 1)]
    first, last = SEASONS[NOW - int(case.past[4:])], SEASONS[NOW - 1]
    assert sum(n.startswith(f"Past seasons: {first} to {last}, ") for n in notes) == 2
    scoring = {"shooting": "FPTS: your own points.", "efficiency": "FPTS: your points at the last refresh. Click Refresh All."}.get(case.name, "FPTS: fantasy points, with the scoring picked on Fantasy.")
    assert sum(n.startswith(f"{scoring}  EFF: points + rebounds + ") for n in notes) == 2


def test_the_players_of_both_views(case):
    ws, listed = case.ws, case.listed
    assert len(listed) > 40 if case.name == "crowded" else 20 < len(listed) <= 40
    order = [p["position"] for p in listed[:ROWS]]
    for top in (case.top1 + 2, case.top2 + 3):
        for i in range(ROWS):
            r, p = top + i, listed[i] if i < len(listed) else None
            missed = p and (p["missed"] or 0) >= 5
            assert (ws.cell(r, 3).value or None) == (p and p["player"] + (f" (missed {p['missed']})" if missed else ""))
            assert (ws.cell(r, 4).value or None) == (p and ABBR[p["team_id"]])
            same(ws.cell(r, 5), p and case.minutes(p), p and p["player"])
            assert case.fill(ws.cell(r, 2)) == (NAVY if p else None)
            assert case.fill(ws.cell(r, 3)) == (None if not p else AWAY_TINT if p["team_id"] == case.teams["Away"] else HOME_TINT)
            starts = i == len(listed) or i > 0 and p is not None and p["position"] != listed[i - 1]["position"]
            assert (ws.cell(r, 3).coordinate in case.lines) == starts, r
        letters = {i: ws.cell(top + i, 2).value for i in range(ROWS) if ws.cell(top + i, 2).value}
        assert letters == {(2 * order.index(q) + order.count(q) - 1) // 2: q or "?" for q in set(order)}
        left_out = f"{len(listed) - ROWS} more players are not shown." if len(listed) > ROWS else ""
        assert (ws.cell(top + ROWS, 3).value or "") == left_out
    # Nothing between the views looks like the headings of the next one: a message, four notes, then space
    for top, following in ((case.top1 + 2 + ROWS, case.top2), (case.top2 + 3 + ROWS, case.top3)):
        between = {(r - top, c): v for r in range(top, following) for c in range(2, 30) if (v := ws.cell(r, c).value) not in (None, "")}
        assert set(between) == {(1, 2), (2, 2), (3, 2), (4, 2)} | ({(0, 3)} if len(listed) > ROWS else set()) and following - top == 8


def test_view_1_has_every_prop(case):
    ws, top = case.ws, case.top1 + 2
    assert [ws.cell(top - 1, c).value for c in range(6, 24)] == ["Games", *PROPS, f"{case.bar} season", f"{case.bar} shown"]
    assert (ws.cell(case.top1, 16).value or "") == ("Average not in the list: the last one is shown." if case.name == "broken" else "")
    for i in range(ROWS):
        if i >= len(case.listed):
            assert not [c for c in range(2, 24) if ws.cell(top + i, c).value not in (None, "")]
            continue
        p = case.listed[i]
        tint = AWAY_TINT if p["team_id"] == case.teams["Away"] else HOME_TINT
        for c, prop in enumerate(PROPS, start=7):
            case.check(ws.cell(top + i, c), p, case.shown, prop, tint)
        same(ws.cell(top + i, 6), None if case.shown == 1 else case.average(p, case.shown, "PTS")[1])
        same(ws.cell(top + i, 22), case.average(p, 0, case.bar)[0])
        same(ws.cell(top + i, 23), case.average(p, case.shown, case.bar)[0])


def test_view_2_has_every_average(case):
    ws, top = case.ws, case.top2 + 3
    assert (ws.cell(case.top2, 8).value or "") == ("Not in the list: PTS is shown." if case.name == "broken" else "")
    for i, p in enumerate(case.listed[:ROWS]):
        tint = AWAY_TINT if p["team_id"] == case.teams["Away"] else HOME_TINT
        for which, c in enumerate((7, 8, 9, 10, 11, 12, 13, 15)):
            case.check(ws.cell(top + i, c), p, which, case.prop, tint)
        for which, c in ((0, 6), (6, 14), (7, 16)):
            same(ws.cell(top + i, c), case.average(p, which, "PTS")[1])


def test_view_3_faces_the_two_players(case):
    ws, top = case.ws, case.top3 + 3
    assert [ws.cell(top + i, 12).value for i in range(16)] == ["Games", *PROPS]
    for side, step, first, name_row in (("Away", -1, 4, case.top3 + 2), ("Home", 1, 13, case.top3 + 9)):
        typed, listed = case.picks.get(f"Mp{side}Player", ""), [p for p in case.listed if p["team_id"] == case.teams[side]]
        ready, wanted = case.ready(side), next((p for p in listed if p["player"] == typed), None)
        by_minutes = sorted(listed, key=lambda p: (p["mix_min"] is None, -(p["mix_min"] or 0), int(p["player_id"])))
        p = wanted or (ready or by_minutes)[0]
        assert column(case, f"Mp{side}Names")[:len(listed)] == [q["player"] for q in by_minutes]
        assert ws.cell(case.top3 + 1, first).value == f"{p['player']} ({ABBR[case.teams[side]]})"
        assert ws.cell(name_row, 2).value == TEAMS[case.teams[side]]
        assert ws.cell(name_row + 2, 2).value == ("Not on this team. Another one is shown." if typed and not wanted else "↑ Click here, then the arrow ▼")
        assert (ws.cell(name_row + 5, 2).value or "") == ("" if typed else "Empty: the one expected to play most.")
        minutes, games = case.minutes(p), case.average(p, 0, "PTS")[1]
        place = {"G": "Guard", "F": "Forward", "C": "Center"}.get(p["position"], "Position unknown")
        text = ws.cell(name_row + 3, 2).value
        assert text.startswith(place) and (abs(float(text.split()[-4]) - minutes) < 0.0501 if minutes is not None else text == place)
        assert ws.cell(name_row + 4, 2).value == (f"{games} game{'s' * (games != 1)}" if games else "No games") + " this season" + (f",  missed the last {p['missed']}" if p["missed"] else "")
        for which in range(8):
            c = 12 + step * (which + 1)
            if which not in (1, 2):
                same(ws.cell(top, c), case.average(p, which, "PTS")[1])
            for r, prop in enumerate(PROPS, start=top + 1):
                case.check(ws.cell(r, c), p, which, prop, None)
        bars = [bar(case.average(p, 0, prop)[0]) * (-1 if side == "Away" else 1) for prop in PROPS if prop != "TS%"]         # it would dwarf the others
        assert column(case, f"MpFace{side}") == pytest.approx(bars)


def bar(value: float | None) -> float:
    """What a chart with labels draws: a real zero as next to nothing, an average below zero not at all."""
    return 0 if value is None or value < 0 else value or 0.001


def column(case, name: str) -> list:
    """The cells of a named column on the Lists sheet."""
    area = case.book.defined_names[name].attr_text.split("!")[1].replace("$", "")
    return [c.value if c.value != "" else None for row in case.book["Lists"][area] for c in row]


def test_the_charts(case):
    shown = (case.listed + [None] * ROWS)[:ROWS]
    for side in ("Away", "Home"):
        assert column(case, f"MpBars{side}") == pytest.approx([(case.average(p, 0, case.bar)[0] or 0) if p and p["team_id"] == case.teams[side] else 0 for p in shown])
    values = [p and case.average(p, case.shown, case.bar)[0] for p in shown]
    assert [v if v != "#N/A" else None for v in column(case, "MpBarsShown")] == [v if v is None else pytest.approx(v) for v in values]

    names, away, home = [], [], []
    for position, count in (("G", 3), ("F", 3), ("C", 2)):
        teams = [[p for p in case.ready(side) if p["position"] == position] for side in ("Away", "Home")]
        for i in range(count):
            for k, team in enumerate(teams):
                p = team[i] if i < len(team) else None
                value = bar(case.average(p, 0, case.prop)[0]) if p else 0
                names.append(p and p["player"])
                away.append(0 if k else value)
                home.append(value if k else 0)
        names, away, home = names + [None], away + [0], home + [0]
    assert column(case, "MpTopNames") == names[:-1]
    assert column(case, "MpTopAway") == pytest.approx(away[:-1]) and column(case, "MpTopHome") == pytest.approx(home[:-1])
    head = case.ws.cell(case.top2 + 1, 18).value
    assert head == f"{case.prop} this season: the players expected to play most"


def test_nothing_shows_an_error(case):
    assert not [c.coordinate for row in case.ws.iter_rows() for c in row if str(c.value).startswith("#")]


def test_the_cases_show_what_they_are_for(found):
    looks = [look.get("format", "")[:3] + look["fill"] for c in found.values() for look in c.marks.values() if look.get("fill") in (GREEN, RED)]
    assert {f'"{a}"{c}'[:9] for a in "▲▼" for c in (GREEN, RED)} == {x[:9] for x in looks}         # both arrows in both colors: turnovers too
    gap, moved = found["gap"], found["moved"]
    assert not [p for p in gap.listed if p["position"] == "C" and p["team_id"] == gap.teams["Away"]] and None in {p["position"] for p in gap.listed}
    player = next(p for p in moved.listed if p["player"] == moved.picks["MpHomePlayer"])
    assert moved.totals[player["player_id"], player["team"]]["past5_games"] > 3                      # games against today's team
    assert not found["season"].ready("Home")
    # Games without a shot have no TS%, and there are averages below zero
    values = {prop: [(c, *c.average(p, which, prop)) for c in found.values() for p in c.listed[:ROWS] for which in (0, 3, 6, 7)] for prop in ("EFF", "TS%")}
    assert any(games and value is None for _, value, games in values["TS%"]) and any(value is not None and value < 0 for _, value, _ in values["EFF"])
    shooting = found["shooting"]
    changed = next(p for p in shooting.listed if p["player"] == shooting.picks["MpHomePlayer"])
    assert shooting.totals[changed["player_id"], ABBR[shooting.teams["Away"]]]["past9_games"] > 0 and fill.counted(fill.MINE)["dd"]        # double-doubles count
    marked = {prop for c in found.values() for p in c.listed[:ROWS] for prop in ("FPTS", "EFF", "TS%") if c.mark(p, c.shown, prop)[0]}
    assert marked == {"FPTS", "EFF", "TS%"}


def test_no_upcoming_games(tmp_path):
    """Only a message, until two teams are typed."""
    rows = {t: T[t] for t in ("Teams", "Seasons", "Status", "FantasyPlayers")} | {"PlayerHistory": T["PlayerHistory"][:500]}
    team = next(iter(TEAM_IDS))
    for name, picks in (("none", {}), ("same", {"MpAwayPick": team, "MpHomePick": team})):
        fill.write(tmp_path / f"{name}.xlsx", rows, picks)
    fill.calculate(tmp_path / "none.xlsx", tmp_path, tmp_path / "same.xlsx")
    for name, message in (("none", "No games in the next 7 days. Pick two teams."), ("same", "Pick two different teams.")):
        ws = fill.read_analysis(tmp_path / "calculated" / f"{name}.xlsx")[NAME]
        assert ws["N3"].value == message
        assert_blank(ws)


def test_without_the_list_of_teams(tmp_path):
    """The home team is then called "Home", which is not the players' games at home."""
    if not T["UpcomingGames"]:
        pytest.skip("needs an upcoming game")
    fill.write(tmp_path / "teamless.xlsx", {t: T[t] for t in ("UpcomingGames", "Seasons", "Status", "FantasyPlayers", "PlayerHistory")})
    ws = fill.read_analysis(fill.calculate(tmp_path / "teamless.xlsx", tmp_path))[NAME]
    rows = [r for r in range(8, 8 + ROWS) if ws.cell(r, 3).value]
    assert len(rows) > 20 and {ws.cell(r, 6).value for r in rows} == {0} and not [r for r in rows if ws.cell(r, 7).value not in (None, "")]


def assert_blank(ws):
    """No player, no number: only the row numbers in the hidden column and the past seasons."""
    cells = [c for row in ws.iter_rows(min_col=2) for c in row if c.value not in (None, "")]
    assert [c.coordinate for c in cells if isinstance(c.value, (int, float))] == ["L3"]
    assert not [c.coordinate for c in cells if str(c.value).startswith("#")]
    assert not [c.coordinate for c in cells if c.column == 3 and c.value != "Player"]


def test_before_the_first_refresh_and_what_can_be_typed(tmp_path):
    fill.write(tmp_path / "empty.xlsx", {})
    book = openpyxl.load_workbook(tmp_path / "empty.xlsx", data_only=True)
    ws = book[NAME]
    assert ws["N3"].value == NO_DATA and ws["L3"].value == 5
    assert_blank(ws)
    listed = {str(rule.sqref): rule.formula1 for rule in ws.data_validations.dataValidation}
    assert sorted(listed.values()) == sorted(["GameList", "TeamList", "TeamList", '"3,5,9"', "MpAverageList", "MpStatList", "MpStatList", "MpAwayList", "MpHomeList"])
    assert ws.freeze_panes == "D5"


def test_the_bars_are_level_with_the_rows(tmp_path):
    """The chart of view 1 covers exactly the 40 rows, that of view 3 all but the games and TS%, whatever the size of the cells on the screen."""
    fill.write(tmp_path / "empty.xlsx", {})
    ws = openpyxl.load_workbook(tmp_path / "empty.xlsx")[NAME]
    tops = [next(r for r in range(1, 130) if str(ws.cell(r, 2).value).startswith(f"View {n}:")) for n in (1, 2, 3)]
    spans = []
    for chart in ws._charts:
        a = chart.anchor
        assert a.editAs == "twoCell" or a.editAs is None
        spans.append((a._from.row + 1, a._from.rowOff, a.to.row + 1, a.to.rowOff))
        assert len({ws.row_dimensions[r].height for r in range(a._from.row + 1, a.to.row + 1)}) == 1
    assert spans[0] == (tops[0] + 2, 0, tops[0] + 2 + ROWS, 0) and spans[2] == (tops[2] + 4, 0, tops[2] + 4 + 14, 0)


def test_the_lists_hold_only_the_players_of_the_team(found):
    """The list ends where the team ends."""
    for side in ("Away", "Home"):
        case = found["default"]
        text = case.book.defined_names[f"Mp{side}List"].attr_text
        assert text.endswith(f"MAX(1,Mp{side}Count))") and [n for n in column(case, f"Mp{side}Names") if n] == column(case, f"Mp{side}Names")[:sum(p["team_id"] == case.teams[side] for p in case.listed)]
