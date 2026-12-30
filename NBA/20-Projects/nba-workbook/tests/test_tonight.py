"""Every number, text and mark on the Tonight sheet against a separate calculation, for both layouts and for different days, filters and data."""

import random
import re
import shutil
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, timedelta
from multiprocessing import get_context

import openpyxl
import pytest

import fill
import marks
from cases import FANTASY, GREEN, NOW, RED, SEASONS, SCORING, T, clock, fantasy, rank_mark, same, typed_points
from nbaworkbook.queries import OWN
from nbaworkbook.sheets import SHEETS, data
from nbaworkbook.sheets.fantasy import POOL
from nbaworkbook.sheets.style import NO_DATA

NAME, ROWS, FIRST = "Tonight", 400, 10
WHITE, NAVY, TINT = "FFFFFF", "1D2B4F", "4A74AC"       # below the list, the heading of a game, the heading of a team
STATS = {"MIN": "min_pg", "PTS": "pts_pg", "REB": "reb_pg", "AST": "ast_pg", "3PM": "fg3m_pg", "P+R+A": "pra_pg", "P+R": "pr_pg", "P+A": "pa_pg", "R+A": "ra_pg",
         "STL": "stl_pg", "BLK": "blk_pg", "S+B": "sb_pg", "TOV": "tov_pg", "FG%": "fg_pct", "3P%": "fg3_pct", "FT%": "ft_pct", "TS%": "ts_pct", "EFF": "eff_pg", "FPTS": FANTASY}
SUMS = {"P+R": ("pts_pg", "reb_pg"), "P+A": ("pts_pg", "ast_pg"), "R+A": ("reb_pg", "ast_pg"), "S+B": ("stl_pg", "blk_pg")}
UNKNOWN = ("MIN", "FT%", "TS%")             # not in the data for what opponents allow
AVERAGES = ("MIN", "PTS", "REB", "AST", "3PM", "STL", "BLK", "TOV", "P+R+A")
TODAY = date.today()
CODES, FULL_NAMES = ({t["team"]: t[k] for t in T["Teams"]} for k in ("team_id", "team_name"))
OPEN = {"TonightMinPick": 0, "TonightLongPick": "Yes"}      # everybody
GAMES = {"TonightShowPick": "Game by game"}
NEEDED = ("Start", "Tonight", "Fantasy", "FantasyCalc")
SEASON_ROWS = {r["player_id"]: r for r in T["PlayerForm"] if r["split"] == "SEASON"}
LAST10_ROWS = {r["player_id"]: r for r in T["PlayerForm"] if r["split"] == "LAST10"}
STARS = sorted((p for p in T["FantasyPlayers"] if p["team"] and p["player_id"] in SEASON_ROWS), key=lambda p: -SEASON_ROWS[p["player_id"]]["min_pg"])


def name_of(day: date) -> str:
    return f"{day:%a, %b} {day.day}"


def schedule(days: dict[int, list[tuple]]) -> list[dict]:
    """UpcomingGames, invented: days from today -> away team, home team, time, neutral site."""
    games = sorted(((TODAY + timedelta(day), time or "", away, home, neutral) for day, played in days.items() for away, home, time, neutral in played), key=lambda g: g[:4])
    return [{"game_id": str(i), "game_date": day, "tipoff_et": time or None, "season_type": "REG", "neutral_site": neutral, "home_team_id": CODES[home], "home_team": home,
             "away_team_id": CODES[away], "away_team": away, "game_order": i, "game": f"{day} {time} {away} at {home}"} for i, (day, time, away, home, neutral) in enumerate(games, start=1)]


def published() -> list[dict]:
    """The published games, moved so that the first are tomorrow: they are never over, whenever the tests run."""
    move = TODAY + timedelta(1) - min((g["game_date"] for g in T["UpcomingGames"]), default=TODAY)
    return [g | {"game_date": g["game_date"] + move} for g in T["UpcomingGames"]]


def pairs(count: int, start: int = 0) -> list[tuple[str, str]]:
    codes = random.Random(start).sample(sorted(CODES), 2 * count)
    return list(zip(codes[::2], codes[1::2]))


FULL = [(a, h, f"{12 + i % 11}:{'30' if i % 2 else '00'}", 0) for i, (a, h) in enumerate(pairs(15))]
SMALL = [(a, h, "19:30", 0) for a, h in pairs(5, 1)]
# Noon, midnight, the morning, no time yet, and three games on a neutral site
TIMES = [(a, h, time, neutral) for (a, h), time, neutral in zip(pairs(6, 2), ("12:00", "00:30", "11:05", None, "12:30", "23:59"), (1, 0, 0, 1, 0, 1))]
_star = STARS[0]
_away, _home, _rival = _star["team"], *[t for t in sorted(CODES) if t != _star["team"]][:2]
_later = f"{SMALL[2][0]} at {SMALL[2][1]}"


def changed(change, table="FantasyPlayers") -> dict:
    return {table: [r | change(r) for r in T[table]]}


def odd_players(p: dict) -> dict:
    """No position, no number of missed games, no team."""
    i = int(p["player_id"]) % 7
    return {"position": None} if i == 1 else {"missed": None} if i == 2 else {"team": None, "team_id": None} if i == 3 else {}


def odd_form(r: dict) -> dict:
    """Averages below zero, many equal ones, and few games."""
    i = int(r["player_id"]) % 5
    better = {"SEASON": 1, "LAST10": 0.8 + 0.1 * (int(r["player_id"]) % 6)}.get(r["split"], 1)
    return {"eff_pg": round((-2.5, -1, 3, 3, 8)[i] * better, 2), "games": min(r["games"], 3 + i)}


def settings() -> dict[str, tuple]:
    """For each case: the yellow cells, the tables that differ from the published ones, and whether a person sorted the data sheets."""
    return {
        "published": ({}, {"UpcomingGames": published()}, False),
        "published, everybody, sorted": (OPEN | {"TonightSortPick": "P+R+A"}, {"UpcomingGames": published()}, True),
        "full day": ({}, {"UpcomingGames": schedule({1: FULL, 2: SMALL})}, True),
        "full day, everybody": (OPEN | {"TonightSortPick": "PTS"}, {"UpcomingGames": schedule({1: FULL})}, False),
        "full day, percentage": ({"TonightMinPick": 0, "TonightSortPick": "3P%"}, {"UpcomingGames": schedule({1: FULL})}, True),
        "guards": ({"TonightPositionPick": "G", "TonightSortPick": "TOV"}, {"UpcomingGames": schedule({1: FULL})}, False),
        "forwards": ({"TonightPositionPick": "F", "TonightSortPick": "S+B", "TonightMinPick": 7.5}, {"UpcomingGames": schedule({1: FULL})}, True),
        "centers": (OPEN | {"TonightPositionPick": "C", "TonightSortPick": "FG%"}, {"UpcomingGames": schedule({1: FULL})}, False),
        "most minutes": ({"TonightSortPick": "MIN", "TonightMinPick": 30}, {"UpcomingGames": schedule({1: FULL})}, False),
        "one game of another day": (OPEN | {"TonightDayPick": name_of(TODAY + timedelta(3)), "TonightGamePick": _later, "TonightSortPick": "FT%"}, {"UpcomingGames": schedule({1: FULL, 3: SMALL, 4: TIMES})}, True),
        "neutral sites": ({"TonightDayPick": name_of(TODAY + timedelta(2)), "TonightSortPick": "P+A"}, {"UpcomingGames": schedule({0: SMALL, 2: TIMES})}, False),
        "own points": ({"ScoringPick": OWN, "TonightMinPick": ""} | typed_points(fill.MINE), {"UpcomingGames": schedule({1: FULL})}, True),
        "own points, others typed since": ({"ScoringPick": OWN, "TonightPositionPick": "C"} | typed_points(fill.MINE | {"reb": 1.3}), {"UpcomingGames": schedule({1: SMALL})}, False),
        "a player changed teams": ({"TonightGamePick": f"{_home} at {_rival}", "TonightSortPick": "MIN"} | OPEN, {"UpcomingGames": schedule({1: [(_home, _rival, "19:00", 0)]})}
                                   | changed(lambda p: {"team": _home, "team_id": CODES[_home]} if p["player_id"] == _star["player_id"] else {}), False),
        "odd data": (OPEN | {"TonightSortPick": "EFF"}, {"UpcomingGames": schedule({1: FULL})} | changed(odd_players) | changed(odd_form, "PlayerForm"), True),
        "games, published": (GAMES, {"UpcomingGames": published()}, True),
        "games, full day": (GAMES | {"TonightSortPick": "PTS"}, {"UpcomingGames": schedule({1: FULL, 2: SMALL})}, False),
        "games, full day, everybody": (GAMES | OPEN | {"TonightTeamPick": 20}, {"UpcomingGames": schedule({1: FULL})}, True),
        "games, percentage": (GAMES | OPEN | {"TonightTeamPick": 11, "TonightSortPick": "3P%"}, {"UpcomingGames": schedule({1: FULL})}, False),
        "games, few centers": (GAMES | {"TonightPositionPick": "C", "TonightMinPick": 26, "TonightSortPick": "TOV", "TonightTeamPick": 1}, {"UpcomingGames": schedule({1: FULL})}, True),
        "games, one of another day": (GAMES | {"TonightDayPick": name_of(TODAY + timedelta(3)), "TonightGamePick": _later, "TonightSortPick": "R+A", "TonightTeamPick": 3.7},
                                      {"UpcomingGames": schedule({1: FULL, 3: SMALL})}, False),
        "games, neutral sites": (GAMES | {"TonightSortPick": "FT%", "TonightTeamPick": ""}, {"UpcomingGames": schedule({1: TIMES})}, False),
        "games, own points": (GAMES | {"ScoringPick": OWN, "TonightTeamPick": 4} | typed_points(fill.MINE), {"UpcomingGames": schedule({1: SMALL})}, True),
        "games, odd data": (GAMES | OPEN | {"TonightSortPick": "EFF", "TonightTeamPick": 12}, {"UpcomingGames": schedule({1: FULL})} | changed(odd_players) | changed(odd_form, "PlayerForm"), True),
        "games, wrong number": (GAMES | {"TonightTeamPick": 21}, {"UpcomingGames": schedule({1: SMALL})}, False),
        "games, nobody": (GAMES | {"TonightMinPick": 48.5}, {"UpcomingGames": schedule({1: SMALL})}, False),
        "games, none": (GAMES, {"UpcomingGames": []}, False),
        "wrong picks": ({"TonightShowPick": "Pictures", "TonightTeamPick": "x", "TonightDayPick": "Mon, Jan 35", "TonightGamePick": _later, "TonightPositionPick": "PG", "TonightSortPick": "Dunks", "TonightMinPick": "a lot", "TonightLongPick": "Maybe"},
                        {"UpcomingGames": schedule({1: FULL, 3: SMALL})}, False),
        "nothing picked": (dict.fromkeys(("TonightShowPick", "TonightTeamPick", "TonightDayPick", "TonightGamePick", "TonightPositionPick", "TonightSortPick", "TonightMinPick", "TonightLongPick"), ""), {"UpcomingGames": schedule({1: SMALL})}, False),
        "games of yesterday": ({"TonightDayPick": name_of(TODAY - timedelta(1)), "TonightSortPick": "REB"}, {"UpcomingGames": schedule({-1: SMALL, 1: FULL})}, False),
        "nobody": ({"TonightMinPick": 48.5, "TonightSortPick": "R+A"}, {"UpcomingGames": schedule({1: SMALL[:1]})}, False),
        "no games": ({"TonightDayPick": name_of(TODAY)}, {"UpcomingGames": []}, False),
        # The first days of a season: a third of the teams, and no marks for ranks
        "few teams have played": (OPEN | {"TonightSortPick": "AST"}, {"UpcomingGames": schedule({1: FULL})} | {t: [r for r in T[t] if r["team"] == "LEAGUE" or int(r["team_id"]) % 3 == 0] for t in ("DefenseByPosition", "TeamSeasons")}, False),
    }


CASES = tuple(settings())


class Case:
    def __init__(self, name: str, picks: dict, more: dict, mixed: bool) -> None:
        self.name, self.picks, self.mixed = name, picks, mixed
        self.rows = {t: T[t] for t in ("PlayerForm", "FantasyPlayers", "Teams", "Seasons", "Status", "Scoring")} | {t: [r for r in T[t] if r["season"] == NOW] for t in ("TeamSeasons", "DefenseByPosition")} | more
        self.stats = STATS | {"FPTS": fantasy(picks)}

        def pick(name, default, known):
            return picks.get(name, default) if picks.get(name, default) in known else default
        coming = sorted(self.rows["UpcomingGames"], key=lambda g: g["game_order"])
        self.days = {name_of(g["game_date"]): g["game_date"] for g in coming}
        self.day = self.days.get(picks.get("TonightDayPick"), coming[0]["game_date"] if coming else None)
        self.games = [g for g in coming if g["game_date"] == self.day]
        self.game = next((g for g in self.games if f"{g['away_team']} at {g['home_team']}" == picks.get("TonightGamePick")), None)
        self.stat, self.position = pick("TonightSortPick", "FPTS", STATS), pick("TonightPositionPick", None, ("G", "F", "C"))
        least = picks.get("TonightMinPick", 15)
        self.least = least if isinstance(least, (int, float)) else 0 if least == "" else 15
        self.key, self.share, self.less = self.stats[self.stat], self.stat.endswith("%"), self.stat == "TOV"
        self.form = {(r["player_id"], r["split"]): r for r in self.rows["PlayerForm"]}
        self.everyone = [p | {"game": g, "home": p["team_id"] == g["home_team_id"]} for p in self.rows["FantasyPlayers"] for g in ([self.game] if self.game else self.games)
                         if p["team_id"] in (g["home_team_id"], g["away_team_id"]) and (p["player_id"], "SEASON") in self.form]
        found = [p for p in self.everyone if (not self.position or p["position"] == self.position) and self.season(p)["min_pg"] >= self.least
                 and (picks.get("TonightLongPick") == "Yes" or (p["missed"] or 0) < 5)]
        self.players = sorted(found, key=lambda p: (self.season(p)[self.key] is None, -(self.season(p)[self.key] or 0), int(p["player_id"])))
        self.by_game, per_team = picks.get("TonightShowPick") == "Game by game", picks.get("TonightTeamPick", 8)
        self.per_team = int(per_team) if isinstance(per_team, (int, float)) and 1 <= per_team <= 20 else 8
        self.plan = self.rows_by_game() if self.by_game else list(enumerate(self.players, start=1))
        self.shown = sum(isinstance(row, tuple) for row in self.plan)

    def rows_by_game(self) -> list:
        """What stands in each row: the text of a heading, or a place and a player."""
        plan = []
        for g in ([self.game] if self.game else self.games) if self.players else []:
            plan.append(title(g))
            for team in ("away_team", "home_team"):
                own = [p for p in self.players if p["game"] is g and p["team_id"] == g[f"{team}_id"]]
                plan += [FULL_NAMES[g[team]] if own else g[team] + ": no player fits", *enumerate(own[:self.per_team], start=1)]
        return plan

    def written(self) -> dict:
        return {t: random.Random(11).sample(r, len(r)) for t, r in self.rows.items()} if self.mixed else self.rows

    def season(self, p: dict, split: str = "SEASON") -> dict:
        return self.form[p["player_id"], split]

    def allowed(self, team: str, position: str):
        """What a team allows to a position, or the league on average."""
        r = next((r for r in self.rows["DefenseByPosition"] if (r["season"], r["season_type"], r["team"], r["position"]) == (NOW, "REG", team, position)), None)
        return None if r is None or self.stat in UNKNOWN else sum(r[k] for k in SUMS[self.stat]) if self.stat in SUMS else r[self.key]

    def defense(self, team: str, position: str) -> tuple:
        """Against the NBA average in whole percents, and the rank."""
        mine = self.allowed(team, position)
        if mine is None:
            return None, None
        digits = 4 if self.share else 2
        others = [v for t in CODES if (v := self.allowed(t, position)) is not None]
        return 100 * mine / self.allowed("LEAGUE", position) - 100, 1 + sum(round(v, digits) > round(mine, digits) for v in others)

    def look(self, r: int, c: int) -> dict:
        return self.marks.get((NAME, self.ws.cell(r, c).coordinate), {})


def title(g: dict) -> str:
    return f"{g['away_team']} at {g['home_team']}, " + (f"{clock(g['tipoff_et'])} ET" if g["tipoff_et"] else "time not set")


def _calculate(names, folder, rules):
    """Several cases in one run of LibreOffice. The first case has the whole workbook, the others only the sheets that Tonight
    needs, which takes less time."""
    data.BLOCKS, data.LEAGUE_ROWS = {}, ()
    paths = [folder / f"{CASES.index(name)}.xlsx" for name in names]
    for name, path in zip(names, paths):
        case = Case(name, *settings()[name])
        fill.SHEETS = SHEETS if name == CASES[0] else [s for s in SHEETS if s.name in NEEDED]      # in this process only
        fill.write(path, case.written(), case.picks, (marks.sheet(rules),))
    fill.calculate(paths[0], folder, *paths[1:])
    return dict(zip(names, (folder / "calculated" / path.name for path in paths)))


@pytest.fixture(scope="module")
def empty(tmp_path_factory):
    """The workbook before the first refresh."""
    path = tmp_path_factory.mktemp("empty") / "empty.xlsx"
    fill.write(path, {})
    return path


@pytest.fixture(scope="module")
def formulas(empty):
    return openpyxl.load_workbook(empty)


@pytest.fixture(scope="module")
def found(empty, tmp_path_factory):
    if not shutil.which("soffice"):
        pytest.skip("needs LibreOffice")
    rules, cases = marks.rules(empty, (NAME,)), {}
    with ProcessPoolExecutor(4, mp_context=get_context("fork")) as pool:
        # In eight portions for four processes: the first are read here while the last are calculated
        jobs = [pool.submit(_calculate, CASES[i::8], tmp_path_factory.mktemp(f"part{i}"), rules) for i in range(8)]
        for name, path in ((n, p) for job in jobs for n, p in job.result().items()):
            case = cases[name] = Case(name, *settings()[name])
            case.book = fill.read_analysis(path)
            case.ws, case.marks = case.book[NAME], marks.shown(case.book, rules)
    return cases


@pytest.fixture(params=CASES)
def case(request, found):
    return found[request.param]


def test_every_row_in_order(case):
    ws = case.ws
    for i in range(ROWS):
        r, row = FIRST + i, case.plan[i] if i < len(case.plan) else None
        if not isinstance(row, tuple):              # a heading, or nothing
            assert [ws.cell(r, c).value or None for c in range(2, 22)] == [None, row, *[None] * 18], r
            assert {ws.cell(r, c).value or None for c in range(22, 29)} == {None} and bool(ws.cell(r, 1).value) == bool(row), r
            assert {case.look(r, c).get("fill") for c in range(2, 22)} == {None if r > 200 else NAVY if " at " in (row or "") else TINT if row else WHITE}, r
            continue
        place, p = row
        g, form, last10 = p["game"], case.season(p), case.season(p, "LAST10")
        opponent = g["away_team" if p["home"] else "home_team"]
        at = "neutral, " if g["neutral_site"] else "vs " if p["home"] else "@ "
        assert [ws.cell(r, c).value or None for c in (2, 3, 4, 5, 6, 7)] == [place, p["player"], p["position"], p["team"], at + opponent, clock(g["tipoff_et"])], r
        same(ws.cell(r, 8), p["missed"] or 0, p["player"])
        for c, stat in enumerate(AVERAGES, start=9):
            same(ws.cell(r, c), form[STATS[stat]], (p["player"], stat))
        same(ws.cell(r, 18), form[case.key], p["player"])
        same(ws.cell(r, 19), last10[case.key], p["player"])
        versus, rank = case.defense(opponent, p["position"])
        if versus is None:
            assert ws.cell(r, 20).value in (None, "")
        else:
            got = 100 * ws.cell(r, 20).value
            assert got == pytest.approx(round(got)) and abs(got - versus) < 0.5 + 1e-7, (p["player"], versus)
        same(ws.cell(r, 21), rank, p["player"])


def test_marks_and_grey(case):
    played = sum((r["season"], r["season_type"]) == (NOW, "REG") and r["team"] != "LEAGUE" for r in case.rows["TeamSeasons"])
    for r, (_, p) in ((r, row) for r, row in enumerate(case.plan[:200 - FIRST + 1], start=FIRST) if isinstance(row, tuple)):
        season, last10 = case.season(p)[case.key], case.season(p, "LAST10")[case.key]
        few = case.season(p)["games"] < 5
        arrow = None
        if not few and None not in (season, last10) and last10 != season and abs(last10 - season) >= 0.1 * abs(season) - 1e-9:
            arrow = "▲" if last10 > season else "▼"
        look, form = case.look(r, 19), "0.0%" if case.share else "0.0"
        assert look.get("fill") == ({None: None, "▲": RED if case.less else GREEN, "▼": GREEN if case.less else RED}[arrow]), (p["player"], season, last10)
        assert look.get("format") == (f'"{arrow}" {form}' if arrow else form if case.share else None), p["player"]
        assert case.look(r, 18).get("format") == (form if case.share else None)
        assert {bool(case.look(r, c).get("slanted")) for c in range(9, 20)} == {few} and not case.look(r, 8).get("slanted")
        assert case.look(r, 21).get("fill") == (rank_mark(case.ws.cell(r, 21).value or None, swapped=case.less) if played == 30 else None), p["player"]
        assert not [c for c in (*range(2, 19), 20) if case.look(r, c).get("fill")]


def test_the_lines_above_the_list(case):
    ws, n, games, last = case.ws, case.shown, len(case.games), case.rows["Status"][0]["data_through"]
    assert ws["B1"].value == NAME and ws["D1"].value == f"Games through {last:%b} {last.day}, {last.year}"
    message = {"wrong picks": "Show: pick One list or Game by game. One list is used.  The day you picked is over or not in the list. This is the next one.  The game you picked is not on this day. All games are shown.  "
                              "Position not in the list. All are shown.  Statistic not in the list. FPTS is shown.  Smallest MIN is not a number. 15 is used.  "
                              "Include 5+ missed: pick Yes or No. No is used.",
               "games of yesterday": "If these games are over, click Data > Refresh All.", "no games": "No games in the next 7 days.",
               "games, wrong number": "Players per team: type a number from 1 to 20. 8 is used."}
    assert (ws["B2"].value or "").strip() == (message.get(case.name, "") if case.games else message["no games"])
    assert ws["S3"].value == "Players per team" + ("" if case.by_game else " (not used)")
    assert {case.look(r, 19).get("fill") for r in (3, 4)} == {None if case.by_game else WHITE}
    if not case.games:
        assert not ws["C5"].value and not case.players
        return
    what = title(case.game) if case.game else f"{games} game{'s' * (games != 1)}"
    most = f", up to {case.per_team} per team" if case.by_game else ""
    text = f"{name_of(case.day)}:  {what}.  " + (f"{n} player{'s' * (n != 1)}{most}, the highest {case.stat} first." if n else "No player fits the yellow cells.")
    if len(case.plan) > ROWS:
        text += f"  Only the first {ROWS} " + ("rows are shown: pick a game, a position or fewer players per team." if case.by_game else "are shown: pick a game, a position or more minutes.")
    if left := len(case.everyone) - n:
        text += f"  {left} more are left out by the yellow cells."
    assert ws["C5"].value == text
    assert ("Green: fewer turnovers.  Red: more." in ws["C6"].value) == case.less and "Grey: under 5 games." in ws["C6"].value
    own = {"own points": "FPTS: your own points.", "games, own points": "FPTS: your own points.", "own points, others typed since": "FPTS: your points at the last refresh. Click Refresh All."}
    assert ws["C6"].value.split("  ")[-1] == own.get(case.name, "" if case.stat == "FPTS" else "Missed in a row: games of the team without the player.")
    assert ws["C7"].value == (f"The data does not have what opponents allow in {case.stat}." if case.stat in UNKNOWN else
                              "Opponent allows: regular season, per game to the position, against the NBA average.  Rank 1 allows the most.  "
                              + ("Red: the first 5, who force the most turnovers.  Green: the last 5." if case.less else "Green: the first 5.  Red: the last 5."))


def test_the_headings_and_what_can_be_picked(case):
    ws = case.ws
    assert [ws.cell(8, c).value for c in (2, 9, 18, 20)] == ["Who plays", f"Averages, {SEASONS[NOW]}", f"{case.stat} average", f"Opponent allows, {case.stat}"]
    assert [ws.cell(9, c).value for c in range(2, 22)] == ["Place", "Player", "Pos", "Team", "Opponent", "Time ET", "Missed\nin a row", *AVERAGES, "Season", "Last 10", "vs average", "Rank"]
    assert listed(case, "TonightDayNames") == ["Next game day", *case.days]
    assert listed(case, "TonightGameNames") == ["All", *(f"{g['away_team']} at {g['home_team']}" for g in case.games)]
    assert listed(case, "TonightStatList") == list(STATS)


def listed(case, name: str) -> list:
    """The filled cells of a named column on the Lists sheet."""
    area = case.book.defined_names[name].attr_text.split("!")[1].replace("$", "")
    return [c.value for row in case.book["Lists"][area] for c in row if c.value not in (None, "")]


def test_nothing_shows_an_error(case):
    assert not [c.coordinate for row in case.ws.iter_rows() for c in row if str(c.value).startswith("#")]


def test_the_cases_show_what_they_are_for(found):
    """With invented games, so that this holds at any time of the year."""
    assert len(found["full day"].games) == 15 and {p["position"] for p in found["guards"].players} == {"G"}
    assert {p["position"] for p in found["forwards"].players} == {"F"} and {p["position"] for p in found["centers"].players} == {"C"}
    full, few = found["games, full day"], found["games, few centers"]
    assert [" at " in row for row in full.plan if isinstance(row, str)] == [True, False, False] * 15
    without = [row for row in few.plan if isinstance(row, str) and row.endswith(": no player fits")]
    assert 0 < len(without) < 30 and few.shown == 30 - len(without) and len(few.players) > few.shown
    teams = [(p["team"], found["games, odd data"].season(p)["eff_pg"]) for p in found["games, odd data"].players]
    assert max(map(teams.count, teams)) > 2                 # equal players of one team
    assert found["games, one of another day"].shown == 6 and not found["games, nobody"].plan
    odd = found["odd data"]
    values = [odd.season(p)["eff_pg"] for p in odd.players]
    assert min(values) < 0 and len(set(values)) == 4 and None in {p["position"] for p in odd.players} and None in {p["missed"] for p in odd.players}
    looks = [(odd.look(FIRST + i, 19), values[i]) for i in range(min(len(values), 200 - FIRST + 1))]
    assert {look.get("fill") for look, value in looks} >= {GREEN, RED, None} and any(look.get("slanted") for look, _ in looks)
    moved = next(p for p in found["a player changed teams"].players if p["player_id"] == _star["player_id"])
    assert moved["team"] == _home != _star["team"] and found["a player changed teams"].game
    texts = [found["neutral sites"].ws.cell(r, c).value or "" for r in range(FIRST, FIRST + 200) for c in (6, 7)]
    assert {"12:00 pm", "12:30 am", "11:05 am", "not set", "12:30 pm", "11:59 pm"} <= set(texts) and sum(t.startswith("neutral, ") for t in texts) > 5
    assert found["one game of another day"].game and not found["wrong picks"].game and not found["nobody"].players
    assert found["nothing picked"].least == 0 and not found["nothing picked"].by_game and found["wrong picks"].least == 15


@pytest.fixture(scope="module")
def together(tmp_path_factory):
    """Tonight, Props, Matchup Props and Matchup in one workbook, for the same game and the same statistics."""
    if not shutil.which("soffice"):
        pytest.skip("needs LibreOffice")
    found, paths = {}, []
    away, home = FULL[0][:2]
    names = {p["player"] for p in T["Players"]}
    known = [p for p in STARS if (p["team"] in (away, home)) and p["player"] in names]
    rows = {t: T[t] for t in ("PlayerForm", "FantasyPlayers", "DefenseByPosition", "Players", "Teams", "Seasons", "Status", "Scoring")} | {
        "UpcomingGames": schedule({1: FULL}), "TeamSeasons": [r for r in T["TeamSeasons"] if r["season"] == NOW],
        "PlayerHistory": [r for r in T["PlayerHistory"] if r["split"] == "ALL"], "PlayerSeasons": [r for r in T["PlayerSeasons"] if r["season"] == NOW]}
    with pytest.MonkeyPatch.context() as off:
        off.setattr(data, "BLOCKS", {})
        off.setattr(data, "LEAGUE_ROWS", ())
        off.setattr(fill, "SHEETS", [s for s in SHEETS if s.name in (*NEEDED, "Props", "Matchup Props", "Matchup")])
        for stat in ("PTS", "S+B", "FPTS", "TOV", "FG%"):
            picks = OPEN | {"TonightSortPick": stat, "GamePick": rows["UpcomingGames"][0]["game"], "MpGamePick": rows["UpcomingGames"][0]["game"], "MpAveragePick": "This season", "ScoringPick": OWN}
            picks |= GAMES | {"TonightTeamPick": 20} if stat in ("S+B", "TOV") else {}
            game = rows["UpcomingGames"][0]
            picks |= {"TonightGamePick": f"{game['away_team']} at {game['home_team']}"} | typed_points(fill.MINE)
            known = [p for p in STARS if p["team"] in (game["away_team"], game["home_team"]) and p["player"] in names][:12]
            picks |= {f"PropPlayer{n}": p["player"] for n, p in enumerate(known, start=1)} | {f"PropStat{n}": stat for n in range(1, 13)} | {f"PropNumber{n}": 5 for n in range(1, 13)}
            paths.append(tmp_path_factory.mktemp("together") / "book.xlsx")
            fill.write(paths[-1], rows, picks)
            found[stat] = [p["player"] for p in known]
    with ThreadPoolExecutor(4) as pool:
        done = list(pool.map(lambda path: fill.calculate(path, path.parent), paths))
    return {stat: (fill.read_analysis(path), players) for (stat, players), path in zip(found.items(), done)}


@pytest.mark.parametrize("stat", ("PTS", "S+B", "FPTS", "TOV", "FG%"))
def test_the_other_sheets_say_the_same(together, stat):
    book, known = together[stat]
    ws, props, both, matchup = (book[n] for n in (NAME, "Props", "Matchup Props", "Matchup"))
    mine = {ws.cell(r, 3).value: [ws.cell(r, c).value for c in range(1, 22)] for r in range(FIRST, FIRST + 60) if ws.cell(r, 2).value}
    assert len(mine) >= len(known) and known
    if stat != "FG%":                       # Props has no percentages
        for n, player in enumerate(known, start=6):
            row = mine[player]
            assert props.cell(n, 3).value == player and row[5].split()[-1] == props.cell(n, 8).value.split(",")[1].split()[-1]
            for here, there in ((17, 10), (18, 12), (20, 21)):          # season, last 10, rank
                same(props.cell(n, there), row[here] if row[here] != "" else None, player)
        card = next(r for r in range(20, 60) if str(props.cell(r, 2).value).startswith("All opposing"))
        assert mine[known[0]][19] == pytest.approx(props.cell(card, 6).value, abs=0.005 + 1e-9)
    view = {re.sub(r" \(missed \d+\)$", "", both.cell(r, 3).value): r for r in range(8, 48) if both.cell(r, 3).value}
    assert set(mine) <= set(view)
    column = {"PTS": 7, "S+B": 17, "TOV": 18}.get(stat)
    for player, row in mine.items():
        r = view[player]
        assert both.cell(r, 4).value == row[4] and both.cell(r, 5).value == pytest.approx(row[8], abs=0.0051)
        assert both.cell(r, 6).value and (column is None or both.cell(r, column).value == pytest.approx(row[17], abs=0.0101))      # Tonight: two decimals
    if stat != "S+B":                       # what each team allows, at the end of Matchup
        top = next(r for r in range(60, 200) if str(matchup.cell(r, 2).value).startswith("Detail: what each team allows"))
        r = next(r for r in range(top, top + 20) if matchup.cell(r, 8).value == stat)
        for row in mine.values():
            if row[3]:
                c = (9 if row[5].startswith("@") else 2) + 2 * "GFC".index(row[3])
                assert abs(matchup.cell(r, c + 1).value - row[20]) <= (stat == "FPTS")          # Matchup ranks own points with all their decimals
                assert matchup.cell(r, c).value / matchup.cell(r, 15 + "GFC".index(row[3])).value - 1 == pytest.approx(row[19], abs=0.005 + 1e-9)


def test_before_the_first_refresh_and_what_can_be_typed(empty):
    book = openpyxl.load_workbook(empty, data_only=True)
    ws = book[NAME]
    assert ws["B2"].value == NO_DATA and not ws["C5"].value
    assert not [c.coordinate for row in ws.iter_rows(min_row=FIRST) for c in row if c.value not in (None, "")]
    assert [ws[c].value for c in ("C4", "E4", "H4", "K4", "M4", "O4", "Q4", "S4")] == ["One list", "Next game day", "All", "All", "FPTS", 15, "No", 8]
    rules = {str(rule.sqref): (rule.type, rule.formula1) for rule in ws.data_validations.dataValidation}
    assert rules == {"C4": ("list", '"One list,Game by game"'), "E4": ("list", "TonightDayList"), "H4": ("list", "TonightGameList"), "K4": ("list", '"All,G,F,C"'),
                     "M4": ("list", "TonightStatList"), "O4": ("decimal", "0"), "Q4": ("list", '"No,Yes"'), "S4": ("decimal", "1")}
    for name, count in (("TonightDayList", "COUNT(TonightDays)"), ("TonightGameList", "TonightGameCount")):        # the lists end with the last day or game
        assert re.fullmatch(rf"Lists!\$[A-Z]+\$3:INDEX\(Lists!\$[A-Z]+\$3:\$[A-Z]+\$\d+,1\+{re.escape(count)}\)", book.defined_names[name].attr_text)
    assert ws["O4"].number_format == ws["S4"].number_format == "General" and ws.freeze_panes == f"D{FIRST}" and ws.print_title_rows == "$8:$9"


def test_there_is_room(formulas):
    """For every player of FantasyPlayers, and in both layouts for a day with 15 games, as the yellow cells come."""
    assert 15 * 3 + 30 * 8 <= ROWS
    assert len(T["FantasyPlayers"]) <= POOL
    assert sum(r["min_pg"] >= 15 for r in SEASON_ROWS.values()) <= ROWS
    ws = formulas[NAME]
    assert ws.cell(FIRST + ROWS - 1, 3).value and not ws.cell(FIRST + ROWS, 3).value


def test_only_the_message_reads_the_clock(formulas):
    """Excel calculates everything that depends on TODAY() again after every click, on every sheet."""
    assert [(name, c.coordinate) for name in (NAME, "Lists") for row in formulas[name].iter_rows() for c in row if "TODAY(" in str(getattr(c.value, "text", c.value))] == [(NAME, "B2")]
