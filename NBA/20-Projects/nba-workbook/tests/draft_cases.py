"""The drafts that test_draft.py and test_draft_views.py look at: tables of different times of the year, made from the real
ones, and lists of names as people type them. All players are picked by rule, because the data changes every day."""

from __future__ import annotations

import random
import shutil
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import cache
from multiprocessing import get_context

import openpyxl
import pytest

import fill
import marks
from cases import T as REAL
from cases import typed_points
from draft import BELOW, EXPECTED, GONE, LAST, LAST_ALL, LETTERS_ELSEWHERE, MINE, SUFFIXES, THIS_ALL, Draft, seats
from league import STATS
from nbaworkbook.queries import OWN
from nbaworkbook.sheets import SHEETS, data
from nbaworkbook.sheets.style import Sheet

VIEWS = ("Draft Teams", "Draft Positions", "Draft History", "Draft Nights")
FIVE = ("Draft", *VIEWS)
NEEDED = ("Start", "Fantasy", "FantasyCalc", *FIVE, "DraftCalc")
TABLES = ("FantasyPlayers", "PlayerSeasons", "TeamSeasons", "Schedule", "Teams", "Seasons", "Status", "Scoring")
TODAY = date.today()


def number(r: dict) -> int:
    return int(r["player_id"])


# The tables

def as_of(season: int, coming: bool = False) -> dict[str, list[dict]]:
    """The tables as if this season were the newest one with games. `coming`: it is over, and the schedule and the rosters are the
    next season's, as between September and the first game. Nobody has missed a game then (see TABLES.md 2.10)."""
    year = {(r["player_id"], r["season"]): r for r in REAL["PlayerSeasons"] if r["season_type"] == "REG" and r["is_total"] == 1}
    teams, players = REAL["Teams"], []
    for i, p in enumerate(REAL["FantasyPlayers"]):
        now, before = (year.get((p["player_id"], s), {}) for s in (season, season - 1))
        average = now or before
        mix = {f"mix_{k}": None if not average else round(average[k] / average["games"], 3) if k in ("dd", "td") else average[f"{k}_pg"] for k in ("min", *STATS)}
        moved = {"team_id": teams[i % 30]["team_id"], "team": teams[i % 30]["team"]} if coming and p["team_id"] and i % 6 == 0 else {}
        players.append(p | mix | moved | {"season": season, "games": now.get("games", 0), "last_season_games": before.get("games", 0), "last_game_date": None,
                                          "missed": None if coming else 0 if i % 9 else i % 23})
    move = season + coming - REAL["Schedule"][0]["season"]
    schedule = [g | {"season": g["season"] + move, "game_date": g["game_date"] + timedelta(days=364 * move), "final": int(not coming)} for g in REAL["Schedule"]]
    seasons = [s | {"is_current": int(s["season"] == season)} for s in REAL["Seasons"] if s["season"] <= season]
    return REAL | {t: [r for r in REAL[t] if r["season"] <= season] for t in ("PlayerSeasons", "TeamSeasons")} | {"FantasyPlayers": players, "Schedule": schedule, "Seasons": seasons}


def _regulars(season: int) -> int:
    return sum(r["season"] == season and r["games"] >= 10 and r["season_type"] == "REG" and r["is_total"] == 1 for r in REAL["PlayerSeasons"])


_games = {s["season"]: max((r["games"] for r in REAL["TeamSeasons"] if r["season"] == s["season"] and r["season_type"] == "REG" and r["team"] != "LEAGUE"), default=0) for s in REAL["Seasons"]}
FINISHED = max(s for s, n in _games.items() if n >= 70)
_newest = max(r["season"] for r in REAL["FantasyPlayers"])
# A season with enough games, whenever the tests run: the one of today, or the finished one
T = REAL if _regulars(_newest) >= 200 and REAL["Schedule"][0]["season"] == _newest else as_of(FINISHED)
NOW = max(r["season"] for r in T["FantasyPlayers"])


def changed(tables: dict, **changes) -> dict:
    """`changes`: a table and what changes in each of its rows."""
    return tables | {t: [r | change(r) for r in tables[t]] for t, change in changes.items()}


def early(regulars: int):
    """The first weeks of a season: teams have 12 games, and so many players have 10 of them."""
    def change(tables: dict) -> dict:
        games = {}
        for r in sorted((r for r in tables["PlayerSeasons"] if (r["season"], r["season_type"], r["is_total"]) == (NOW, "REG", 1)), key=number):
            games[r["player_id"]] = 10 + number(r) % 3 if len(games) < regulars else 1 + number(r) % 9
        def few(r: dict) -> dict:
            return {"games": games[r["player_id"]] if r["is_total"] == 1 else 1, "dd": 0, "td": 0} if r["season"] == NOW and r["season_type"] == "REG" else {}
        return changed(tables, PlayerSeasons=few, FantasyPlayers=lambda p: {"games": games.get(p["player_id"], 0)},
                       TeamSeasons=lambda r: {"games": 12 + int(r["team_id"]) % 2} if r["season"] == NOW else {})
    return change


def short_last_season(tables: dict) -> dict:
    """Last season ended early, and not all teams have played the same number of games."""
    return changed(tables, TeamSeasons=lambda r: {"games": 60 + int(r["team_id"]) % 14} if r["season"] == NOW - 1 and r["season_type"] == "REG" and r["team"] != "LEAGUE" else {},
                   PlayerSeasons=lambda r: {"games": min(r["games"], 50 + number(r) % 24)} if r["season"] == NOW - 1 and r["season_type"] == "REG" else {})


def odd(tables: dict) -> dict:
    """No position, no number of missed games, no team; players with more games than their team, because they changed it."""
    kind = {p["player_id"]: number(p) % 11 for p in tables["FantasyPlayers"]}
    more = {r["player_id"] for r in tables["PlayerSeasons"] if kind.get(r["player_id"]) == 4 and r["season"] == NOW and r["games"] > 20}
    return changed(tables, FantasyPlayers=lambda p: {1: {"position": None}, 2: {"missed": None}, 3: {"team": None, "team_id": None}}.get(kind[p["player_id"]], {}),
                   PlayerSeasons=lambda r: {"games": 40 + _games[NOW] - 35} if r["player_id"] in more and (r["season"], r["season_type"], r["is_total"]) == (NOW, "REG", 1) else {})


def twins(tables: dict) -> dict:
    """Every fifth player has the figures of the one before, so that many are equal."""
    listed = sorted(tables["FantasyPlayers"], key=number)
    of = {b["player_id"]: a["player_id"] for a, b in zip(listed[::5], listed[1::5])}
    year = {(r["player_id"], r["season"], r["season_type"], r["is_total"], r["team_id"]): r for r in tables["PlayerSeasons"]}
    mix = {p["player_id"]: {k: v for k, v in p.items() if k.startswith("mix_")} for p in listed}
    def same(r: dict) -> dict:
        other = year.get((of.get(r["player_id"]), r["season"], r["season_type"], r["is_total"], r["team_id"]))
        return {k: v for k, v in other.items() if k.startswith("fp_") or k == "games"} if other else {}
    return changed(tables, FantasyPlayers=lambda p: mix[of[p["player_id"]]] if p["player_id"] in of else {}, PlayerSeasons=same)


def renamed(names: dict[int, str]):
    """Other names for the players in these places of the expected ranking. Everybody has a team, so that the 200 best are the same however one counts."""
    def change(tables: dict) -> dict:
        tables = changed(tables, FantasyPlayers=lambda p: {} if p["team_id"] else {"team_id": "1", "team": tables["Teams"][0]["team"]})
        x = Draft({}, tables)
        place = {p["player_id"]: n for n, p in enumerate(sorted((p for p in x.pool if x.expected[p["player_id"]] is not None), key=lambda p: (-x.expected[p["player_id"]], x.row[p["player_id"]])), start=1)}
        def new(r: dict) -> dict:
            return {"player": names[place[r["player_id"]]]} if place.get(r["player_id"]) in names else {}
        tables = changed(tables, **{t: new for t in ("FantasyPlayers", "PlayerSeasons", "Players")})
        return tables | {"FantasyPlayers": sorted(tables["FantasyPlayers"], key=lambda r: r["player"])}
    return change


def moved(days: int, last: bool = False):
    """The dates moved so that the season began so many days ago, or ended."""
    def change(tables: dict) -> dict:
        dates = [g["game_date"] for g in tables["Schedule"] if g["season_type"] == "REG"]
        by = TODAY - timedelta(days=days) - (max(dates) if last else min(dates))
        return changed(tables, Schedule=lambda g: {"game_date": g["game_date"] + by})
    return change


def other_games(tables: dict) -> dict:
    """Games around today that are not of the regular season, such as playoffs. They must not count anywhere."""
    more = [g | {"game_id": f"9{i:03d}", "season_type": "POST", "final": 0, "game_date": TODAY + timedelta(days=i % 14 - 3)} for i, g in enumerate(tables["Schedule"][:60])]
    return tables | {"Schedule": tables["Schedule"] + more}


def ended(tables: dict) -> dict:
    """The regular season is over since 20 days, and every team has played 82 games. The playoffs are on."""
    return both(moved(20, last=True), other_games)(changed(tables, Schedule=lambda g: {"final": 1}, TeamSeasons=lambda r: {"games": 82} if r["season"] == NOW and r["season_type"] == "REG" and r["team"] != "LEAGUE" else {}))


def fewer(tables: dict) -> dict:
    """Only 165 players with 10 games, and a few others, centers as far as there are any."""
    many = [p for p in tables["FantasyPlayers"] if p["games"] >= 10]
    few = sorted((p for p in tables["FantasyPlayers"] if 0 < p["games"] < 10), key=lambda p: p["position"] != "C")
    ids = {p["player_id"] for p in many[:165] + few[:10]}
    return tables | {t: [r for r in tables[t] if r["player_id"] in ids] for t in ("FantasyPlayers", "PlayerSeasons")}


# The names

def texts(p: dict) -> list[str]:
    """How people write a player: the name of the data, parts of it, and more than it."""
    name = p["player"]
    first, *rest = name.split()
    while rest[-1].rstrip(".").lower() in SUFFIXES:
        rest.pop()
    last = " ".join(rest)
    start = first[:3 if first[:2].lower() in SUFFIXES else 2]           # "Iv" for Ivica: a case of its own
    return [name, last, rest[-1].upper(), f"{first[0]} {last}", f"{first[0]}. {last}".lower(), f"{start} {last}", f"{first} {last}", first,
            f"{name}, {p['team']} {p['position']}", f"{name}\n{p['team']} - {p['position']}", f"\u200b{name}\u00a0", name.replace("a", "\u00e1").replace("o", "\u00f6"),
            last.replace("e", "\u00e9").replace("'", "\u2019")]


def play(x: Draft, entered: int, seed: int, mine: int | None = None, how: str = "mixed") -> dict:
    """The yellow cells after so many picks of an invented draft: I take the best one of a new team, the others roughly by
    rank. `mine`: how many of my players are entered, when that is not the number of my turns."""
    rng, own, others, left = random.Random(seed), [], [], [p for p in x.ranked if p["player_id"] not in x.hidden]
    order = seats(x.teams, x.rounds) + (0,) * 200
    for seat in order[:entered]:
        if seat == x.place:
            teams = {p["team_id"] for p in own}
            p = next((p for p in left if p["team_id"] not in teams), left[0])
            own.append(p)
        else:
            p = rng.choice(left[:5])
            others.append(p)
        left.remove(p)
    if mine is not None:
        others, own = others + own[mine:], own[:mine]
    return {a: write(x, p, rng, how) for a, p in [*zip(MINE, own), *zip(GONE, others)]}


def write(x: Draft, p: dict, rng: random.Random, how: str) -> str:
    """One of the ways to write a player that means this player."""
    clear = [t for t in texts(p) if x.names.meaning(t) == ("found", p)]
    return p["player"] if how == "full" else clear[1 if len(clear) > 1 else 0] if how == "short" else rng.choice(clear)


# Names that people could mix up, by their place in the expected ranking
INVENTED = {5: "Ann Qlone", 6: "Abe Qlone", 200: "Cy Qwain", 201: "Bo Qwain", 198: "Qal Qedge", 199: "Qed Qedge", 202: "Qal Qouter", 203: "Qed Qouter", 40: "Li Qwei Qen", 41: "Sid O'Qara-St. Claire",
            10: "Quant Qillock", 90: "Jerem Quant", 60: "Mary Jo Qayne", 61: "John Qayne", 70: "Lee Qvan Qdyke Moss", 71: "Qvan Morrowe", 80: "Tom Qikes Jr.", 220: "Zed Qikes II",
            100: "\u0141uqa Don\u010dev", 101: "Qarl-Heinz Riedl", 110: "Bee Qane", 111: "Beau Qane", 112: "Beatrice Qane", 120: "Jo Qolo", 121: "Jose Qolo", 250: "Una Qerity", 251: "Uqma Qerity"}
# Text -> the place of the player it means, None: it fits several, 0: nobody
SHORT = {"Qlone": None, "An Qlone": 5, "a qlone": None, "Ab. Qlone": 6, "Qwain": 200, "B Qwain": 201, "Qedge": None, "Qe Qedge": 199, "Qal": 198, "Qed": 199, "Qouter": None, "Qa Qouter": 202, "qwei qen": 40, "Qen": 40, "L Qen": 40,
         "OQara-St. Claire": 41, "S O\u2019Qara-St Claire": 41, "Quant": 90, "Qillock": 10, "Jo Qayne": 60, "Joh Qayne": 61, "J Qayne": 61, "Qayne": None, "Mary Jo": 60, "Qvan Qdyke": 70, "Qdyke Moss": 70, "Qvan Qdyke Moss": 70, "Qdyke": 70,
         "Qvan": None, "Qikes": 80, "Z Qikes": 220, "T. QIKES": 80, "Doncev": 100, "don\u010dev": 100, "Luqa": 100, "Qarl-Heinz": 101, "Q Riedl": 101, "Qarl-H Riedl": 101, "Qarl": 0, "Heinz Riedl": 0,
         "Be Qane": None, "Bea Qane": None, "Beat Qane": 112, "Bee": 110, "Qane": None, "Jo Qolo": 120, "J Qolo": None, "Jos Qolo": 121, "Qerity": None, "Un Qerity": 250, "Uqma": 251, "Qlon": 0, "Qlone Ann": 0, "Ann Q": 0, "A. Qlone, X": 0}


def short_names(x: Draft) -> dict:
    """Every short text of SHORT, and the short ones of real players. Each player once."""
    cells, seen, rng = [], set(), random.Random(8)
    for text in SHORT:
        how, p = x.names.meaning(text)
        if how != "found" or p["player_id"] not in seen:
            cells.append(text)
            seen |= {p["player_id"]} if how == "found" else set()
    for p in rng.sample(x.pool, len(x.pool)):
        clear = [t for t in texts(p)[1:] if x.names.meaning(t) == ("found", p)]
        if clear and p["player_id"] not in seen:
            cells.append(rng.choice(clear))
            seen.add(p["player_id"])
    return dict(zip([*GONE[:140], *MINE[:8]], cells))


def repeated(x: Draft) -> dict:
    """The texts of SHORT that mean a player who is there already, each beside the first one: everything is red."""
    again = [t for t in SHORT if x.names.meaning(t)[0] == "found"]
    return dict(zip([*MINE[:6], *GONE[:120:2]], again))


def mistakes(x: Draft) -> dict:
    """Unknown, unclear, two in one cell, twice in one area, in both areas, not in FantasyPlayers, without a team, without a score."""
    shared: dict[str, list] = {}
    for p in x.pool:
        shared.setdefault(texts(p)[1], []).append(p)
    unclear = [last for last, players in sorted(shared.items()) if len(players) > 1 and x.names.meaning(last)[0] == "unclear"]
    one = [last for last, players in sorted(shared.items()) if len(players) > 1 and x.names.meaning(last)[0] == "found"]
    active = {p["player_id"] for p in x.pool}
    gone = next(p["player"] for p in x.tables["Players"] if p["player_id"] not in active and x.names.meaning(p["player"])[1] == p)
    no_team = next(p["player"] for p in x.pool if not p["team_id"])
    rookie = next((p["player"] for p in x.pool if p["team_id"] and x.expected[p["player_id"]] is None), no_team)
    a, b, c, d, e, f = (p["player"] for p in x.ranked[:6])
    mine = [a, "", b, "Nobody Atall", no_team, x.ranked[20]["player"], "", rookie, b.upper(), c, unclear[0]]
    others = [d, "Smithh", *unclear[1:4], *one[:3], f"{e} {f}", c, d, "", gone, "?", " ", 23, "", e]
    return {a: t for a, t in [*zip(MINE, mine), *zip(GONE, others)] if t != ""} | {GONE[60]: x.ranked[30]["player"], GONE[149]: f}


def names_below(x: Draft) -> dict:
    """A long list pasted into the first column."""
    rows = play(x, 48, 4, how="full")
    found = [v for a, v in rows.items() if a in GONE]
    return {a: v for a, v in rows.items() if a in MINE} | dict(zip(GONE, found[:30])) | {f"Draft!H{40 + i}": n for i, n in enumerate(found[30:])}


def pasted(x: Draft) -> dict:
    """A table from a web page over all five columns: number, player, team, position, points. And some of it among my picks."""
    rows = play(x, 32, 29, how="full")
    mine, others = ([v for a, v in rows.items() if a in area] for area in (MINE, GONE))
    letters, places = [t["team"] for t in x.tables["Teams"]], ("G", "F", "C", "PG", "SG", "SF", "PF", "UTIL", "PG/SG", "SG, SF", "SF,PF", "PF/C", "G/F", "PG/SG/SF")
    table = [(i + 1 if i % 2 else str(i + 1), name, letters[i], places[i % len(places)], round(61.5 - i / 3, 1)) for i, name in enumerate((others + mine[2:])[:30])]
    return {f"Draft!{column}{10 + i}": v for i, row in enumerate(table) for column, v in zip("HIJKL", row)} \
        | dict(zip(MINE, [mine[0], *LETTERS_ELSEWHERE.values(), mine[1], 7, "12.5", "UTIL", "SF/PF"]))


@dataclass
class Setting:
    picks: dict
    names: object = None                    # Draft -> the names in the yellow cells
    change: object = None                   # tables -> tables
    mixed: bool | str = False               # a person sorted the data sheets: in any order, or PlayerSeasons by team within each season
    more: dict = field(default_factory=dict)


def places(teams: int, place, rounds: int) -> dict:
    return {"DraftTeamsPick": teams, "DraftPlacePick": place, "DraftRoundsPick": rounds}


def after(entered: int, seed: int = 1, **more):
    return lambda x: play(x, entered, seed, **more)


def slots(*numbers) -> dict:
    return {f"Fantasy!C{29 + i}": n for i, n in enumerate(numbers)}


def both(*changes):
    def change(tables: dict) -> dict:
        for one in changes:
            tables = one(tables)
        return tables
    return change


ALL_PICKS = ("DraftRankPick", "DraftPositionPick", "DraftTeamsPick", "DraftPlacePick", "DraftRoundsPick", "DraftMinPick", "DraftLongPick", "DraftMostPick", "DraftDayPick")
CASES = {
    "nothing typed": Setting({}),
    "my turn": Setting({"DraftPlacePick": 4}, after(56), both(moved(70), other_games)),
    "not my turn": Setting({"DraftPlacePick": 4, "DraftRankPick": LAST, "DraftPositionPick": "F", "DraftMostPick": 2} | places(12, 7, 14), after(66, 2), moved(3), True),
    "first pick, nothing typed": Setting(places(8, 1, 13)),
    "one name, one other": Setting(places(8, 3, 13) | {"DraftRankPick": EXPECTED, "DraftPositionPick": "G"}, after(1, 3)),
    "twice in a row": Setting(places(10, 10, 13) | {"DraftRankPick": EXPECTED, "DraftPositionPick": "C", "DraftLongPick": "No"}, after(29, 4), None, True),
    "my last pick": Setting(places(10, 10, 13), after(129, 5, how="short")),
    "no more picks": Setting(places(10, 1, 13) | {"DraftRankPick": THIS_ALL}, after(125, 6)),
    "the draft is over": Setting(places(10, 6, 13) | {"DraftRankPick": LAST_ALL}, after(130, 7), moved(20), True),
    "more names than picks": Setting(places(2, 1, 3), after(9, 8)),
    "no place": Setting({"DraftRankPick": THIS_ALL, "DraftMinPick": 0}, after(40, 9), odd, True),
    "one of mine is missing": Setting(places(10, 4, 13), after(56, 10, mine=4), None, "by team"),
    "one ahead": Setting(places(10, 5, 13), lambda x: play(x, 14, 11) | {MINE[1]: next(p["player"] for p in x.ranked[60:])}),
    "wrong values": Setting({"DraftRankPick": "Dunks", "DraftPositionPick": "PG", "DraftTeamsPick": 21, "DraftPlacePick": 11, "DraftRoundsPick": 0, "DraftMinPick": -1, "DraftLongPick": "Maybe", "DraftMostPick": 17, "DraftDayPick": "soon"}, after(20, 12)),
    "words for numbers": Setting({"DraftTeamsPick": "ten", "DraftPlacePick": "x", "DraftRoundsPick": "all", "DraftMinPick": "a few", "DraftMostPick": "one", "DraftDayPick": -5}, after(3, 13)),
    "blank cells": Setting(dict.fromkeys(ALL_PICKS, ""), after(30, 14)),
    "own points": Setting({"DraftPlacePick": 2, "DraftMostPick": 2, "ScoringPick": OWN} | typed_points(fill.MINE), after(33, 15)),
    "own points, typed since": Setting({"DraftPlacePick": 2, "DraftRankPick": EXPECTED, "ScoringPick": OWN} | typed_points(fill.MINE | {"reb": 2, "ast": -1, "pf": -3}), after(33, 16), None, True),
    "missed games, short season": Setting({"DraftPlacePick": 9, "DraftRankPick": LAST_ALL, "DraftPositionPick": "C", "DraftMostPick": 3, "DraftLongPick": "No"}, after(77, 17), short_last_season),
    "October": Setting({"DraftPlacePick": 8}, after(22, 18), lambda t: moved(-30)(as_of(FINISHED, coming=True))),
    "October, last season": Setting({"DraftPlacePick": 8, "DraftRankPick": LAST}, after(34, 19), lambda t: moved(-12)(as_of(FINISHED, coming=True)), True),
    "October, expected": Setting({"DraftPlacePick": 1, "DraftRankPick": EXPECTED, "DraftMostPick": 2}, after(61, 20), lambda t: moved(-1)(as_of(FINISHED, coming=True))),
    "first weeks, 149": Setting({"DraftPlacePick": 3, "DraftRankPick": THIS_ALL}, after(43, 21), both(early(149), moved(25))),
    "first weeks, 149, expected": Setting({"DraftPlacePick": 3, "DraftRankPick": EXPECTED}, after(24, 21), both(early(149), moved(25))),
    "first weeks, 150": Setting({"DraftPlacePick": 3, "DraftMinPick": 5}, after(43, 22), both(early(150), moved(25))),
    "short names": Setting({"DraftMinPick": 0, "DraftLongPick": "No"} | places(20, 20, 16), short_names, renamed(INVENTED)),
    "short names, repeated": Setting({"DraftMinPick": 0, "DraftLongPick": "No"}, repeated, renamed(INVENTED), True),
    "a start like IV": Setting({"DraftMinPick": 0, "DraftLongPick": "No"}, lambda x: {MINE[0]: "Iv Qubaro", GONE[0]: "Ann Qlone"}, renamed(INVENTED | {60: "Iva Qubaro"})),
    "mistakes": Setting({"DraftPlacePick": 4, "DraftRankPick": THIS_ALL}, mistakes),
    "a pasted table": Setting({"DraftPlacePick": 4}, pasted),
    "names below": Setting({"DraftPlacePick": 4}, names_below),
    "a full sheet": Setting(places(20, 11, 16) | {"DraftMinPick": 0, "DraftMostPick": 16}, after(158, 23, mine=8)),
    "other places": Setting({"DraftPlacePick": 5} | slots(1, 2, 0, 1, 5), after(70, 24), ended),
    "one place of each": Setting({"DraftPlacePick": 5, "DraftMostPick": 2, "DraftDayPick": min(g["game_date"] for g in T["Schedule"]) + timedelta(days=40)} | slots(1, "x", "", 2.7, -1), after(87, 25)),
    "equal scores": Setting({"DraftPlacePick": 6, "DraftRankPick": EXPECTED}, after(12, 26), twins, True),
    "few left": Setting({"DraftPlacePick": 2, "DraftMinPick": 0, "DraftPositionPick": "C", "DraftDayPick": TODAY}, after(140, 27), fewer),
    "nobody has so many games": Setting({"DraftPlacePick": 2, "DraftMinPick": 1000}, lambda x: play(Draft({"DraftPlacePick": 2}, x.tables), 14, 28)),
}


def tables_of(name: str) -> dict:
    change = CASES[name].change
    return change(T) if change else T


@cache
def answers(name: str) -> Draft:
    """The separate calculation for a case, with the names in the yellow cells."""
    case, tables = CASES[name], tables_of(name)
    if case.mixed == "by team":
        tables = tables | {"PlayerSeasons": sorted(tables["PlayerSeasons"], key=lambda r: (-r["season"], r["season_type"], r["team"]))}
    elif case.mixed:
        tables = tables | {t: random.Random(5).sample(tables[t], len(tables[t])) for t in TABLES if t != "Teams"}
    names = case.names(Draft(case.picks, tables, TODAY)) if case.names else {}
    return Draft(case.picks | names, tables, TODAY)


def written(x: Draft) -> dict:
    """What the sheets need of the tables, for a small file: of every fourth player all rows of PlayerSeasons, of the others the seasons."""
    ids = {p["player_id"] for p in x.pool}
    def whole(r: dict) -> bool:
        return r["season_type"] == "REG" and r["is_total"] == 1
    seasons = [r for r in x.tables["PlayerSeasons"] if whole(r) and r["season"] == x.now or r["player_id"] in ids and (number(r) % 4 == 0 or whole(r))]
    return {t: x.tables[t] for t in (*TABLES, "Players")} | {"PlayerSeasons": seasons}


def _below(picks: dict) -> Sheet:
    """Names in cells below the yellow ones, which the Draft sheet itself never writes."""
    def write(page) -> None:
        draft = page.book.wb.get_worksheet_by_name("Draft")
        for cell in set(picks) & set(BELOW):
            draft.write(cell.split("!")[1], picks[cell])
    return Sheet("Below", "", write)


def _calculate(names, folder, rules):
    """Several cases in one run of LibreOffice, with the sheets that Draft needs."""
    data.BLOCKS, data.LEAGUE_ROWS = {}, ()
    fill.SHEETS = [s for s in SHEETS if s.name in NEEDED]                   # in this process only
    paths = [folder / f"{list(CASES).index(name)}.xlsx" for name in names]
    for name, path in zip(names, paths):
        x = answers(name)
        fill.write(path, written(x), x.picks, (marks.sheet(rules), _below(x.picks)))
    fill.calculate(paths[0], folder, *paths[1:])
    return dict(zip(names, (folder / "calculated" / path.name for path in paths)))


@dataclass
class Case:
    name: str
    x: Draft
    book: openpyxl.Workbook
    marks: dict                             # (sheet, cell) -> what the conditional formats that apply do to it, the first ones first

    def named(self, name: str) -> list:
        """The values of a named range, from the top."""
        sheet, area = self.book.defined_names[name].attr_text.replace("$", "").replace("'", "").split("!")
        found = self.book[sheet][area]
        return [c.value for row in found for c in row] if isinstance(found, tuple) else [found.value]

    def fill(self, sheet: str, cell: str) -> str | None:
        return next((look[0] for look in self.marks.get((sheet, cell), []) if look[0]), None)

    def color(self, sheet: str, cell: str) -> str | None:
        """The color of the text."""
        return next((look[4] for look in self.marks.get((sheet, cell), []) if look[4]), None)

    def drawn(self, sheet: str, cell: str) -> set[str]:
        return {line for look in self.marks.get((sheet, cell), []) for line in look[3]}


_done: dict[str, Case] = {}


def calculated(factory) -> dict[str, Case]:
    """All cases, calculated once for both files of tests."""
    if not shutil.which("soffice"):
        pytest.skip("needs LibreOffice")
    if not _done:
        empty = factory.mktemp("empty") / "empty.xlsx"
        fill.write(empty, {})
        rules, names = marks.rules(empty, FIVE, last_row=80), list(CASES)
        with ProcessPoolExecutor(4, mp_context=get_context("fork")) as pool:
            jobs = [pool.submit(_calculate, names[i::8], factory.mktemp(f"part{i}"), rules) for i in range(min(8, len(names)))]
            for name, path in ((n, p) for job in jobs for n, p in job.result().items()):
                book, looks = fill.read_analysis(path), {}
                for r, (sheet, cell, _, look) in enumerate(rules, start=1):
                    if book["Marks"].cell(r, 1).value == 1:
                        looks.setdefault((sheet, cell), []).append(look)
                _done[name] = Case(name, answers(name), book, looks)
    return _done
