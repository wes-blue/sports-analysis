"""Every number, text and mark on the Props sheet against a separate calculation, with lists of real players."""

import random
import re
import shutil
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context

import openpyxl
import pytest

import fill
import games
import marks
from cases import FANTASY, GREEN, NOW, PLAYER_IDS, RED, SEASONS, T, fantasy, one, rank, rank_mark, row_of, same, typed_points
from nbaworkbook.queries import OWN
from nbaworkbook.sheets import data
from nbaworkbook.sheets.style import NO_DATA

STATS = {"MIN": "min_pg", "PTS": "pts_pg", "REB": "reb_pg", "AST": "ast_pg", "3PM": "fg3m_pg", "P+R+A": "pra_pg", "P+R": "pr_pg", "P+A": "pa_pg",
         "R+A": "ra_pg", "STL": "stl_pg", "BLK": "blk_pg", "S+B": "sb_pg", "TOV": "tov_pg", "EFF": "eff_pg", "FPTS": FANTASY}
SUMS = {"P+R": ("pts_pg", "reb_pg"), "P+A": ("pts_pg", "ast_pg"), "R+A": ("reb_pg", "ast_pg"), "S+B": ("stl_pg", "blk_pg")}
TEAMS = {t["team"] for t in T["Teams"]}
LISTED = {p["player"]: p for p in T["FantasyPlayers"]}
FORM = {(r["player_id"], r["split"]): r for r in T["PlayerForm"]}
CASES = ("full", "own", "absent", "broken", "blank")
FIRST, CARD = 6, 21                         # the first row of the list, and the bar of the detail
YELLOW = ("Player", "Stat", "Number", "Opponent", "Place")


def played(name) -> int:
    return FORM.get((LISTED[name]["player_id"], "SEASON"), {}).get("games", 0)


def lists() -> dict[str, tuple[list[tuple], dict]]:
    """For each case: the rows of the list (player, statistic, number, opponent, place), and what else differs."""
    past = [r for s in sorted(SEASONS)[-5:] for r in fill.read(fill.DATA / games.games_file({"season": s}))]
    names = [n for n in sorted(LISTED, key=lambda n: -LISTED[n]["games"]) if n in PLAYER_IDS and LISTED[n]["team"]]
    met, other = Counter((r["player_id"], r["opponent"]) for r in past), Counter()
    for r in past:
        p = LISTED.get(r["player"])
        other[r["player_id"], r["opponent"]] += p is not None and p["team"] != r["team"] and p["team"] not in (None, r["opponent"])
    # The one with the most games against a team, some of them with another team than today's
    moved, rival = next((n, o) for (i, o), _ in met.most_common() for n in names if LISTED[n]["player_id"] == i and 3 <= other[i, o] < met[i, o] and played(n))
    usual = [n for n in names if played(n) >= min(10, played(names[0])) and n != moved][::9]
    few, some = (next((n for n in names if a <= played(n) < b), usual[-1]) for a, b in ((1, 5), (5, 10)))
    absent, team = next((n, o) for (i, o), k in met.most_common() for n in names if LISTED[n]["player_id"] == i and not played(n) and o != LISTED[n]["team"] and k >= 10)
    gone = next(n for n in PLAYER_IDS if n not in LISTED)
    free = next((n for n, p in LISTED.items() if not p["team"] and n in PLAYER_IDS), usual[-2])

    def about(name, stat, factor=1.0):      # a number near the average, as an owner would type
        row = FORM.get((LISTED[name]["player_id"], "SEASON"))
        return round(2 * factor * row[STATS[stat]]) / 2 if row else 10
    far = next(o for o in sorted(TEAMS) if o not in (rival, LISTED[usual[0]]["team"], LISTED[usual[3]]["team"]))
    stats = [s for s in STATS if s not in ("MIN", "EFF", "FPTS")]
    who = [moved, few, some, *usual[:9]]
    return {
        "full": ([(n, s, about(n, s, f), rival if n == moved else "", "") for n, s, f in zip(who, stats, (1, 1, .8, 1, .7, 1.2, 1, 1.3, 2, .5, 1, 1))], {}),
        "own": ([(usual[0], "PTS", 0, far, "Home"), (usual[3], "FPTS", about(usual[3], "FPTS"), far, "Away"), (moved, "MIN", 30.5, "", "Home"), ("", "", "", "", ""),
                 (free, "PTS", 5, "", ""), (free, "BLK", 1, far, ""), (usual[5], "EFF", about(usual[5], "EFF"), "", "")],
                {"PropRow": 2, "HistorySeasons": 3, "ScoringPick": OWN} | typed_points(fill.MINE)),
        "absent": ([(usual[4], "R+A", 7, "", ""), (usual[5], "S+B", 1, "", ""), (absent, "P+R", 12.5, team, ""), (absent, "REB", 4, "", "")], {"PropRow": 3}),
        "broken": ([("Nobody Atall", "PTS", 20, "", ""), (usual[0], "BLK", "0.5", "", ""), (usual[1], "PTS", "", "", ""), (usual[2], "Dunks", 3, "", ""),
                    (usual[3], "PTS", 20, "XYZ", ""), (usual[4], "PTS", 20, far, "Up"), ("", "PTS", "", "", ""), (usual[5], "AST", -4, far, ""),
                    (gone, "PTS", 20, far, ""), (usual[6], "", 20, "", ""), (usual[7], "PTS", 10, LISTED[usual[7]]["team"], ""), (usual[8], "FPTS", 20, "", "")],
                   {"PropRow": 2}),
        "blank": ([], {}),
    }


class Case:
    def __init__(self, name: str, listed: list[tuple], more: dict) -> None:
        self.stats = STATS | {"FPTS": fantasy(more)}
        self.name, self.listed = name, listed + [("",) * 5] * (12 - len(listed))
        self.picks = {f"Prop{kind}{n}": v for n, row in enumerate(listed, start=1) for kind, v in zip(YELLOW, row)} | more
        self.card = more.get("PropRow", 1)
        ids = {PLAYER_IDS[r[0]] for r in listed if r[0] in PLAYER_IDS}
        wanted = ("PlayerForm", "FantasyPlayers", "DefenseByPosition", "UpcomingGames", "Players", "Teams", "Seasons", "Status")
        self.rows = {t: T[t] for t in wanted} | {"PlayerSeasons": [r for r in T["PlayerSeasons"] if r["season"] >= NOW - 1], "TeamSeasons": [r for r in T["TeamSeasons"] if r["season"] == NOW],
                                                 "PlayerGames": games.player_games(more.get("HistorySeasons", 5), ids=ids or {max(FORM.values(), key=lambda r: r["games"] * (r["split"] == "SEASON"))["player_id"]})}
        if name == "broken":
            self.rows["UpcomingGames"] = []
        if name == "own":                   # few games of the player at home, and of the teams at the start of the alphabet
            at_home = LISTED[listed[0][0]]["player_id"], "HOME"
            self.rows["PlayerForm"] = [r | ({"games": 4} if (r["player_id"], r["split"]) == at_home else {}) for r in T["PlayerForm"]]
            self.rows["DefenseByPosition"] = [r | ({"box_games": 4 if r["team"] < "LAL" else 5}) for r in T["DefenseByPosition"]]
        if name == "absent":                # every coming game on a neutral court
            self.rows["UpcomingGames"] = [g | {"neutral_site": 1} for g in T["UpcomingGames"]]
        if name in ("own", "broken"):       # a person sorted the data sheets in another way
            self.shuffled = {t: random.Random(7).sample(r, len(r)) for t, r in self.rows.items()}

    def written(self) -> dict:
        return getattr(self, "shuffled", self.rows)

    # What must be shown, calculated from the published files
    def player(self, n: int) -> dict:
        """What is known of row n: `who`, `team`, `opponent`, `place`, `game`, `column`, `number`, `games` this season, `met`."""
        name, stat, number, typed, place = self.listed[n - 1]
        p = LISTED.get(name, {})
        w = {"name": name, "id": p.get("player_id") or PLAYER_IDS.get(name), "team": p.get("team"), "position": p.get("position"), "stat": stat if stat in STATS else None}
        w["key"], w["missed"] = self.stats.get(stat), p["missed"] if (p.get("missed") or 0) >= 5 else None
        w["column"] = w["key"] and w["key"].removesuffix("_pg")
        w["number"] = number if isinstance(number, (int, float)) and number >= 0 else None
        playing = [g for g in self.rows["UpcomingGames"] if w["team"] in (g["home_team"], g["away_team"]) and typed in ("", g["home_team"], g["away_team"])] if w["team"] and typed != w["team"] else []
        g = w["game"] = playing[0] if playing else None
        at_home = g and g["home_team"] == w["team"]
        w["scheduled"] = g and ("NEUTRAL" if g["neutral_site"] else "HOME" if at_home else "AWAY")
        w["opponent"] = (typed if typed in TEAMS else None) if typed and p else g and g["away_team" if at_home else "home_team"]
        w["place"] = {"Home": "HOME", "Away": "AWAY", "": w["scheduled"]}.get(place) if p else None
        mine = sorted((r for r in self.rows["PlayerGames"] if r["player_id"] == w["id"]), key=lambda r: -r["game_order"]) if p else []
        w["mine"] = mine
        w["now"] = [r for r in mine if r["season"] == NOW]
        w["met"] = [r for r in mine if r["opponent"] == w["opponent"]]
        return w

    def few(self, w: dict) -> tuple[bool, bool]:
        """Whether the average at home or away, and what the opponent allows, rest on fewer than 5 games."""
        split = [r["games"] for r in self.rows["PlayerForm"] if (r["player_id"], r["split"]) == (w["id"], w["place"])]
        theirs = [r["box_games"] for r in self.rows["DefenseByPosition"] if (r["season"], r["season_type"], r["position"], r["team"]) == (NOW, "REG", w["position"], w["opponent"])]
        return w["name"] in LISTED and any(g < 5 for g in split), any(g < 5 for g in theirs)

    def problem(self, n: int) -> str:
        name, stat, number, opponent, place = self.listed[n - 1]
        w = self.player(n)
        for wrong, text in ((not name and (stat, number, opponent, place) != ("",) * 4, "Pick a player."), (name and not w["id"], "Name not in the list."),
                            (name and name not in LISTED, "On no team this season."), (name and not w["stat"], "Pick a statistic."), (name and number == "", "Type a number."),
                            (name and w["number"] is None, "Type the number again."), (name and opponent and opponent not in TEAMS, "Team not in the list."),
                            (name and opponent and opponent == w["team"], "Same team as the player."), (name and place not in ("", "Home", "Away"), "Pick Home or Away.")):
            if wrong:
                return text
        return ""


def percent(part: int, whole: int) -> str:
    return f"{(200 * part + whole) // (2 * whole)}%"


def hits(rows, w):
    return None if w["column"] is None or w["number"] is None else sum(r[w["column"]] >= w["number"] for r in rows)


def mean(rows, w):
    return sum(r[w["column"]] for r in rows) / len(rows) if rows and w["column"] else None


def same_difference(cell, average, w):
    """To the number, rounded to one decimal, whichever way a 5 goes."""
    if average is None or w["number"] is None:
        assert cell.value in (None, ""), cell.coordinate
    else:
        assert round(cell.value, 1) == pytest.approx(cell.value) and abs(cell.value - (average - w["number"])) < 0.05 + 1e-7, cell.coordinate


def reached(rows, w) -> str | None:
    """14 of 23  61%, with an arrow."""
    n, k = len(rows), hits(rows, w)
    if n == 0:
        return "no games" if w["id"] in {p["player_id"] for p in LISTED.values()} else None
    if k is None:
        return None
    return f"{k} of {n}" if n < 5 else f"{k} of {n}  few games" if n < 10 else f"{'▲ ' if 10 * k >= 6 * n else '▼ ' if 10 * k <= 4 * n else ''}{k} of {n}  {percent(k, n)}"


def arrow(average, number, n):
    """The fill of a difference to the number."""
    if average is None or number is None or n < 10 or average == number:
        return None
    return GREEN if average >= 1.1 * number and average > number else RED if average <= 0.9 * number else None


def allowed(w, team):
    row = one("DefenseByPosition", season=NOW, season_type="REG", position=w["position"], team=team) if team and w["stat"] else {}
    if w["stat"] in SUMS:
        return sum(row[k] for k in SUMS[w["stat"]]) if row else None
    return row.get(w["key"])


def allowed_rank(w):
    teams = [r for r in T["DefenseByPosition"] if (r["season"], r["season_type"], r["position"]) == (NOW, "REG", w["position"]) and r["team"] != "LEAGUE"]
    return 1 + sum(round(allowed(w, r["team"]), 2) > round(allowed(w, w["opponent"]), 2) for r in teams)


def _calculate(name, listed, more, folder, rules):
    data.BLOCKS, data.LEAGUE_ROWS = {}, ()
    case = Case(name, listed, more)
    fill.write(folder / "book.xlsx", case.written(), case.picks, (marks.sheet(rules),))
    return fill.calculate(folder / "book.xlsx", folder), case


@pytest.fixture(scope="module")
def props(tmp_path_factory):
    if not shutil.which("soffice"):
        pytest.skip("needs LibreOffice")
    empty = tmp_path_factory.mktemp("empty") / "empty.xlsx"
    fill.write(empty, {})
    rules, found = marks.rules(empty, ("Props",)), {}
    with ProcessPoolExecutor(4, mp_context=get_context("fork")) as pool:
        for name, job in {n: pool.submit(_calculate, n, *how, tmp_path_factory.mktemp(n), rules) for n, how in lists().items()}.items():
            path, case = job.result()
            case.book = fill.read_analysis(path)
            case.ws, case.marks = case.book["Props"], marks.shown(case.book, rules)
            case.grey = {cell for r, (_, cell, formula, _) in enumerate(rules, start=1) if formula.endswith("<5)") and case.book["Marks"].cell(r, 1).value == 1}
            found[name] = case
    return found


@pytest.fixture(params=CASES)
def case(request, props):
    return props[request.param]


def mark(case, cell) -> dict:
    return case.marks.get(("Props", cell.coordinate), {})


def test_the_list(case):
    ws = case.ws
    for n in range(1, 13):
        w, r = case.player(n), FIRST + n - 1
        form = {split: FORM.get((w["id"], split), {}) for split in ("SEASON", "LAST10", "LAST5", w["place"])} if w["name"] in LISTED else {}
        season, played_now = form.get("SEASON", {}).get(w["key"]), len(w["now"])
        same(ws.cell(r, 10), season, n)
        same_difference(ws.cell(r, 11), season, w)
        same(ws.cell(r, 12), form.get("LAST10", {}).get(w["key"]), n)
        same(ws.cell(r, 13), form.get(w["place"], {}).get(w["key"]), n)
        same(ws.cell(r, 14), form.get("LAST5", {}).get("min_pg"), n)
        if w["name"] in LISTED:
            assert played_now == form["SEASON"].get("games", 0)
        same(ws.cell(r, 15), reached(w["now"], w), n)
        same(ws.cell(r, 16), reached(w["now"][:10], w), n)
        same(ws.cell(r, 17), len(w["met"]) if w["opponent"] else None, n)
        same(ws.cell(r, 18), mean(w["met"], w), n)
        same(ws.cell(r, 19), reached(w["met"], w) if w["opponent"] else None, n)
        gives = allowed(w, w["opponent"])
        same(ws.cell(r, 20), gives, n)
        same(ws.cell(r, 21), allowed_rank(w) if gives is not None else None, n)

        assert mark(case, ws.cell(r, 11)).get("fill") == arrow(season, w["number"], played_now)
        for c in (15, 16, 19):
            assert mark(case, ws.cell(r, c)).get("fill") == {"▲": GREEN, "▼": RED}.get((ws.cell(r, c).value or " ")[0]), (n, c)
        few_there, few_theirs = case.few(w)
        assert mark(case, ws.cell(r, 21)).get("fill") == (None if few_theirs else rank_mark(ws.cell(r, 21).value or None))
        assert (f"M{r}" in case.grey) == few_there and (f"T{r}" in case.grey) == (f"U{r}" in case.grey) == few_theirs, n
        words = {"HOME": '"home" 0.0', "AWAY": '"away" 0.0'}
        assert mark(case, ws.cell(r, 13)).get("format") == words.get(w["place"])
        assert (f"J{r}" in case.grey) == (f"L{r}" in case.grey) == (f"N{r}" in case.grey) == (f"K{r}" in case.grey) == (w["name"] in LISTED and played_now < 5) and (f"R{r}" in case.grey) == (w["opponent"] is not None and len(w["met"]) < 5), n
        assert mark(case, ws.cell(r, 2)).get("fill") == ("1D2B4F" if n == case.card else None)


def test_the_next_game_or_what_is_wrong(case):
    for n in range(1, 13):
        w, game = case.player(n), case.player(n)["game"]
        at = {"HOME": "vs ", "AWAY": "at ", "NEUTRAL": "neutral, ", None: "against "}[w["place"]] + str(w["opponent"])
        want = case.problem(n) or ("" if not w["name"] else ("No game in 7 days." if w["team"] else "On no roster now.") if not w["opponent"] else
                                   (f"{game['game_date']:%a, %b} {game['game_date'].day} {at}" if game and w["place"] == w["scheduled"] else f"{at}, your pick")
                                   + (f", missed {w['missed']}" if w["missed"] else ""))
        assert (case.ws.cell(FIRST + n - 1, 8).value or "") == (want or ("◄ Start with a player" if case.name == "blank" and n == 1 else "")), n
    if case.name == "broken":
        assert len({case.problem(n) for n in range(1, 13)}) >= 9
    assert not case.ws["B2"].value


def test_the_detail(case):
    ws, w = case.ws, case.player(case.card)
    top = row_of(ws, f"{SEASONS[NOW]}, all games")
    now, met = w["now"], w["met"]
    where = {"HOME": [r for r in now if r["home_away"] == "HOME"], "AWAY": [r for r in now if r["home_away"] == "AWAY"]}
    rival = w["opponent"] or "the opponent"
    known, opposed = w["name"] in LISTED, w["opponent"] is not None
    lines = [(f"{SEASONS[NOW]}, all games", now), ("Last 20", now[:20]), ("Last 10", now[:10]), ("Last 5", now[:5]), ("At home", where["HOME"]), ("Away", where["AWAY"]),
             (f"Against {rival}, all games", met), (SEASONS[NOW], [r for r in met if r["season"] == NOW]), ("Earlier seasons", [r for r in met if r["season"] < NOW]),
             ("At home", [r for r in met if r["home_away"] == "HOME"]), ("Away", [r for r in met if r["home_away"] == "AWAY"]),
             (f"{SEASONS[NOW - 1]}, all games", [r for r in w["mine"] if r["season"] == NOW - 1]), (f"{SEASONS[NOW - 2]}, all games", [r for r in w["mine"] if r["season"] == NOW - 2])]
    for i, (label, rows) in enumerate(lines):
        r, n, k = top + i, len(rows), hits(rows, w) if rows else None
        average = mean(rows, w) if i > 5 or not rows or not w["key"] else FORM[w["id"], ("SEASON", "LAST20", "LAST10", "LAST5", "HOME", "AWAY")[i]][w["key"]]
        if rows and average is not None:
            assert average == pytest.approx(mean(rows, w), abs=0.0051), label              # the published average is of the same games
        assert ws.cell(r, 2).value == ("► " if i in (4, 5, 9, 10) and w["place"] == ("HOME" if label == "At home" else "AWAY") else "") + label
        same(ws.cell(r, 4), n if known and (opposed if 6 <= i <= 10 else i > 10 or n) else None, label)
        same(ws.cell(r, 5), average, label)
        same_difference(ws.cell(r, 6), average, w)
        same(ws.cell(r, 7), f"{k} of {n}" if k is not None else None, label)
        same(ws.cell(r, 8), None if k is None or n < 5 else "few games" if n < 10 else k / n, label)
        assert mark(case, ws.cell(r, 6)).get("fill") == arrow(average, w["number"], n), label
        assert mark(case, ws.cell(r, 8)).get("fill") == (None if k is None or n < 10 else GREEN if 10 * k >= 6 * n else RED if 10 * k <= 4 * n else None), label
        assert (f"D{r}" in case.grey) == (ws.cell(r, 4).value not in (None, "") and n < 5), label
    r = top + len(lines)
    group = [p[w["key"]] for p in T["PlayerSeasons"] if (p["season"], p["season_type"], p["is_total"], p["position"]) == (NOW, "REG", 1, w["position"]) and p["min_pg"] >= 20] if w["key"] else []
    average = sum(group) / len(group) if group else None
    plural = {"G": "guards", "F": "forwards", "C": "centers"}.get(w["position"])
    assert ws.cell(r, 2).value == "NBA average" + (f", {plural}" if plural else "")
    same(ws.cell(r, 5), average)
    same_difference(ws.cell(r, 6), average, w)

    r, gives, league = r + 2, allowed(w, w["opponent"]), allowed(w, "LEAGUE") if known else None
    assert ws.cell(r - 1, 2).value == f"What {rival} allows" + (f" to {plural}" if plural else "")
    for c, value in ((4, gives), (5, league if gives is not None else None), (6, gives / league - 1 if gives is not None else None), (7, allowed_rank(w) if gives is not None else None)):
        same(ws.cell(r, c), value)
    few = case.few(w)[1]
    assert mark(case, ws.cell(r, 7)).get("fill") == (None if few else rank_mark(ws.cell(r, 7).value or None)) and (f"D{r}" in case.grey) == (f"G{r}" in case.grey) == few
    oldest = min((g["season"] for g in case.rows["PlayerGames"]))
    assert ws.cell(r + 1, 2).value.endswith(f"loaded from {SEASONS[oldest]} to {SEASONS[NOW]} (see the Start sheet).")


def test_the_bar_names_the_row(case):
    w, bar = case.player(case.card), case.ws.cell(CARD, 5).value or ""
    if case.name == "blank":
        assert bar == ""
        return
    problem, number = case.problem(case.card), "" if w["number"] is None else f" {w['number']:g} or more"
    assert bar == (f"{w['name']}" + (f" ({w['team']})" if w["team"] else "") + (f",  {w['stat']}{number}" if w["stat"] else "")
                   + {"HOME": f",  at home against {w['opponent']}", "AWAY": f",  at {w['opponent']}"}.get(w["place"], f",  against {w['opponent']}") * bool(w["opponent"])
                   + (f".  {problem}" if problem else f".  Missed the last {w['missed']} games of the team" if w["missed"] else ""))


def test_the_latest_meetings(case):
    ws, w = case.ws, case.player(case.card)
    head = next(r for r in range(CARD, CARD + 5) if ws.cell(r, 16).value == "Date")
    assert ws.cell(head - 1, 16).value == f"Latest games against {w['opponent'] or 'the opponent'}" and ws.cell(head, 20).value == (w["stat"] or "Stat")
    for i in range(10):
        g = w["met"][i] if i < len(w["met"]) else None
        date, *cells = (ws.cell(head + 1 + i, c) for c in range(16, 22))
        value = g and w["column"] and g[w["column"]]
        yes = None if value is None or w["number"] is None else "yes" if value >= w["number"] else "no"
        assert (date.value.date() if date.value else None) == (g and g["game_date"])
        for cell, wanted in zip(cells, (g and g["home_away"].lower(), g and g["team"], g and g["min"], value, yes)):
            same(cell, wanted, i)
        assert mark(case, cells[-1]).get("fill") == {"yes": GREEN, "no": RED}.get(yes)
    others, n = sum(g["team"] != w["team"] for g in w["met"]), len(w["met"])
    text = f"With another team than {w['team']}: {others} of {n}."
    assert (ws.cell(head + 11, 16).value or "") == (text if n and w["team"] else "")
    if case.name == "full":
        assert others and n >= 10


def column(case, name: str) -> list:
    """The cells of a named column on the Lists sheet."""
    area = case.book.defined_names[name].attr_text.split("!")[1].replace("$", "")
    cells = case.book["Lists"][area]
    return [c.value if c.value != "" else None for row in (cells if isinstance(cells, tuple) else [[cells]]) for c in row]


def test_the_chart(case):
    w = case.player(case.card)
    shown = [None] * (20 - len(w["now"][:20])) + w["now"][:20][::-1]
    values = [g and w["column"] and g[w["column"]] for g in shown]
    assert column(case, "PropGameLabels") == [g and f"{g['game_date']:%b} {g['game_date'].day} {g['opponent']}" for g in shown]
    assert column(case, "PropGameValues") == values
    up = [v is not None and w["number"] is not None and v >= w["number"] for v in values]
    # A real zero is a little more, so that it gets its label
    assert column(case, "PropGamesReached") == [(v or 0.001) if u else 0 for v, u in zip(values, up)]
    assert column(case, "PropGamesBelow") == [(v or 0.001) if v is not None and not u else 0 for v, u in zip(values, up)]
    assert column(case, "PropGamesNumber") == ([w["number"] if w["number"] is not None else "#N/A"] * 20 if w["now"] else [10 ** 9] + ["#N/A"] * 19)
    if case.name == "broken":
        assert 0 in values and 0.001 in column(case, "PropGamesBelow")
    title = f"{w['name']}, " + (f"latest games of {SEASONS[NOW]}" + (f": {w['stat']}" if w["stat"] else "") if w["now"] else f"no games in {SEASONS[NOW]}")
    assert column(case, "CardChart") == [title if w["name"] else "Latest games"]


def test_nothing_shows_an_error_and_a_blank_list_shows_nothing(case):
    cells = [c for row in case.ws.iter_rows() for c in row if c.value not in (None, "")]
    assert not [c.coordinate for c in cells if str(c.value).startswith("#")]
    if case.name == "blank":
        assert {c.value for c in cells if c.row in range(FIRST, FIRST + 12)} == {*range(1, 13), "◄ Start with a player"}
        assert not [c.coordinate for c in cells if c.row > CARD and isinstance(c.value, (int, float))]


def test_the_cases_show_every_kind_of_row(props):
    texts = [str(c.value) for case in props.values() for row in case.ws.iter_rows(min_row=FIRST, max_row=FIRST + 11, min_col=15, max_col=19) for c in row]
    for kind in (r"▲ \d+ of \d+  \d+%", r"▼ \d+ of \d+  \d+%", r"\d+ of \d+  \d+%", r"\d+ of \d+  few games", r"\d of \d", "no games"):
        assert any(re.fullmatch(kind, t) for t in texts), kind
    assert not props["absent"].player(3)["now"] and props["absent"].player(3)["met"]


def test_before_the_first_refresh_and_what_can_be_typed(tmp_path):
    fill.write(tmp_path / "empty.xlsx", {})
    book = openpyxl.load_workbook(tmp_path / "empty.xlsx", data_only=True)
    ws = book["Props"]
    assert ws["B2"].value == NO_DATA and ws["D21"].value == 1
    assert not [c.coordinate for row in ws.iter_rows(min_row=FIRST, max_row=FIRST + 11, min_col=3) for c in row if c.value not in (None, "")]
    listed = {str(rule.sqref): (rule.type, rule.formula1) for rule in ws.data_validations.dataValidation}
    assert [listed[f"{c}6"] for c in "CDEFG"] == [("list", "PlayerList"), ("list", "GameStatList"), ("decimal", "0"), ("list", "TeamCodeList"), ("list", '"Home,Away"')]
    assert all(ws[f"E{r}"].number_format == "General" for r in range(6, 18))        # in a text cell, Excel would store a typed number as text


def test_another_number_of_seasons_needs_a_refresh(tmp_path):
    """The table holds 5 seasons, the Start sheet now says 3."""
    name = T["FantasyPlayers"][0]
    rows = {t: T[t] for t in ("Seasons", "Status")} | {"PlayerGames": games.player_games(5, ids={name["player_id"]})}
    fill.write(tmp_path / "book.xlsx", rows, {"HistorySeasons": 3})
    assert "another number of seasons" in fill.read_analysis(fill.calculate(tmp_path / "book.xlsx", tmp_path))["Props"]["B2"].value
