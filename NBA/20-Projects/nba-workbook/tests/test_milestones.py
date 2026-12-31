"""Every number, text and mark on the Milestones sheet against a separate calculation, for different games, choices, swaps and data.

What must be shown is worked out from the published games in whole fractions, and the two highlighted steps by trying
every step, not with the rules that the formulas follow."""

from __future__ import annotations

import random
import re
import shutil
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from fractions import Fraction
from functools import cache
from math import floor
from multiprocessing import get_context

import openpyxl
import pytest

import fill
import games
import marks
from cases import ABBR, GREEN, NOW, SCORING, SEASONS, T, TEAM_IDS, clock, same, typed_points
from nbaworkbook.queries import OWN
from nbaworkbook.sheets import SHEETS, data
from nbaworkbook.sheets.milestones import BARS, FEW, GROUPS, HEAD, LONG, MEANS, MEN, OWN as CHOICE, PLAYER, STEPS, SUMMARY, TEAM
from nbaworkbook.sheets.style import NO_DATA

NAME = "Milestones"
NEEDED = ("Start", NAME, "Props", "Fantasy", "FantasyCalc")       # Props knows from which season on the games are loaded
JOBS = 4                                    # LibreOffice at the same time
# Statistic, what is added up, how many steps it shows, and whether it is counted in points: then the size of a step can be picked
STATS = (("Points", ("pts",), 10, True), ("Rebounds", ("reb",), 10, False), ("Assists", ("ast",), 10, False), ("Threes made", ("fg3m",), 10, False),
         ("Points + rebounds + assists", ("pts", "reb", "ast"), 10, True), ("Points + rebounds", ("pts", "reb"), 10, True), ("Points + assists", ("pts", "ast"), 10, True),
         ("Rebounds + assists", ("reb", "ast"), 10, False), ("Steals", ("stl",), 5, False), ("Blocks", ("blk",), 5, False), ("Steals + blocks", ("stl", "blk"), 5, False),
         ("Turnovers", ("tov",), 5, False), ("Fantasy points", (), 10, True))
BY = ("This season", "Last 5 games", "Last 10 games", "Last 20 games", "Against opponent")
BACK = {"This season": 1, "Last 2 seasons": 2, "Last 3 seasons": 3, "Last 5 seasons": 5, "All loaded seasons": 99}
LAST = {"LAST5": 5, "LAST10": 10, "LAST20": 20}
NAMES = {i: n for n, i in TEAM_IDS.items()}
PUBLISHED = {r["stat"]: float(r[SCORING] or 0) for r in fill.read(fill.SCORING)}
NEVER = "6F7886"                             # the text of a step that was never reached
NAVY, STRONG, LIGHT = "1D2B4F", ("C9D9EE", "F6D9BF"), ("E9EFF8", "FBEDE1")         # the tints of the away and the home team
EARLIER = "Highlight by: Against opponent shows earlier games."
NOT_HERE, TAKEN = "not on this team", "already a main player or chosen above"
GONE, BOTH = "The game you picked is no longer listed. This is the next one.", "Pick both teams from the list. Until then, the upcoming game is shown."
SORTED = "The PlayerGames sheet was sorted. There, click Data > Clear (next to Sort), then Data > Refresh All."
ROWS = [(BARS[g] + 2 + s, g, s) for g in range(len(STATS)) for s in range(16)]
TENTHS = {"pts": 0.1, "reb": 0.7, "ast": 1.1, "stl": 0.3, "tov": -0.6, "dd": 0.9}        # points whose sums are not exact in a computer
CASES = ("nothing picked", "this season", "last 5 games", "last 20 games", "fewer seasons loaded", "own points", "against opponent", "swaps", "choices in the rows", "small teams",
         "not played this season", "equal minutes", "early in the season", "changed teams", "all seasons", "invented games", "invented games, automatic steps", "wrong picks", "empty cells", "new season", "one team has not played")


# What must be shown, calculated from the published games

def value(game: dict, parts: tuple, points: dict) -> Fraction:
    """A statistic in one game. Without parts: the fantasy points."""
    if parts:
        return Fraction(sum(game[p] for p in parts))
    tens = sum(game[p] >= 10 for p in ("pts", "reb", "ast", "stl", "blk"))
    counts = game | {"dd": tens >= 2, "td": tens >= 3}
    return sum((Fraction(str(each)) * counts[stat] for stat, each in points.items()), Fraction(0))


def mean(values: list[Fraction]) -> Fraction | None:
    return sum(values) / len(values) if values else None


def steps(values: list[Fraction], averages: list[Fraction | None], average: Fraction | None, size: int, shown: int) -> dict:
    """The steps of one row. `values`: in the games that count, `average`: of these, `averages`: all five of the player."""
    def reached(k: int) -> int:
        return sum(v >= k * size for v in values)
    known, green = [a for a in averages if a is not None], 0
    while average is not None and (green + 1) * size <= average:
        green += 1
    left = range(green - 1, 0, -1) if green else [1]
    safe = next((k for k in left if values and 10 * reached(k) >= 6 * len(values) and not (green and reached(k) <= reached(green))), 0)
    first = max(1, floor((min(known) + max(known)) / 2 / size) - 4) if known and shown == 10 else 1
    if green:
        while first + shown - 1 < green + 1:        # one step above the green one
            first += 1
        while first > green or first > safe > 0 and green + 1 - safe < shown:
            first -= 1
    elif safe:
        first = 1
    return {"size": size, "green": green, "safe": safe, "first": first, "reached": reached}


@cache
def history() -> list[dict]:
    """Every game of today's players in 10 seasons, the games of a player together."""
    return games.player_games(10)


def loaded(ids: set[str], seasons: int, teams: set[str]) -> list[dict]:
    """PlayerGames with few rows: all games of this season and all against the two teams, and some of the others. Three more
    players stand around them, one with games in every season."""
    ranked = sorted((p for p in T["FantasyPlayers"] if p["player_id"] not in ids), key=lambda p: (-(p["games"] or 0), int(p["player_id"])))
    oldest = {r["player_id"] for r in history() if r["season"] == NOW - 9}
    ids = ids | {next(p["player_id"] for p in ranked if p["player_id"] in oldest), ranked[0]["player_id"], ranked[9]["player_id"]}
    return [r for i, r in enumerate(history()) if r["player_id"] in ids and r["season"] > NOW - seasons and (r["season"] == NOW or r["opponent_id"] in teams or i % 9 == 0)]


def ready(p: dict) -> bool:
    return bool(p["games"]) and (p["missed"] or 0) < 5


def minutes_first(p: dict) -> tuple:
    return p["mix_min"] is None, -(p["mix_min"] or 0), int(p["player_id"])


def roster(players: list[dict], team: str) -> list[dict]:
    """The players of a team, those who are ready first, in the order of the minutes they are expected to play."""
    return sorted((p for p in players if p["team_id"] == team), key=lambda p: (not ready(p), *minutes_first(p)))


# The cases

def upcoming() -> list[dict]:
    """The published games, or invented ones when there are none."""
    if T["UpcomingGames"]:
        return T["UpcomingGames"]
    teams, day = list(ABBR), date.today() + timedelta(1)
    return [{"game_id": str(i), "game_date": day, "tipoff_et": "19:30", "season_type": "REG", "neutral_site": 0, "home_team_id": h, "home_team": ABBR[h], "away_team_id": a,
             "away_team": ABBR[a], "game_order": i, "game": f"{day} 19:30 {ABBR[a]} at {ABBR[h]}"} for i, (a, h) in enumerate(zip(teams[::2], teams[1::2]), start=1)]


COMING = upcoming()


def changed(change) -> list[dict]:
    return [p | change(p) for p in T["FantasyPlayers"]]


def absent_players() -> list[dict]:
    """FantasyPlayers with someone on both teams of the first game who has not played this season, but against the other team before."""
    first, out = COMING[0], {}
    for team, other in ((first["away_team_id"], first["home_team_id"]), (first["home_team_id"], first["away_team_id"])):
        met = {r["player_id"] for r in history() if r["opponent_id"] == other and NOW - 3 < r["season"] < NOW}
        out[next(p["player_id"] for p in roster(T["FantasyPlayers"], team) if p["player_id"] in met)] = {"games": 0, "missed": 30}
    return changed(lambda p: out.get(p["player_id"], {}))


def invented_games() -> tuple[list[dict], list[dict]]:
    """FantasyPlayers and PlayerGames with everything that real games may not have today: 1 to 50 games this season, on both
    sides of 5, 10 and 20, the same number in every game, exactly 60%, and a few very good games among many poor ones."""
    teams, rng, rows = (COMING[0]["away_team_id"], COMING[0]["home_team_id"]), random.Random(12), []
    count = dict(zip((p["player_id"] for t in teams for p in roster(T["FantasyPlayers"], t)[:8]), (6, 1, 3, 4, 5, 9, 10, 11, 15, 19, 20, 21, 30, 40, 45, 50)))
    template, others = history()[0], [t for t in ABBR if t not in teams]
    for i, (player, n) in enumerate(count.items()):
        rival = teams[1 - i // 8]
        for season, played in ((NOW, n), *((NOW - back, 3 + (i + back) % 9) for back in range(1, 5))):
            for g in range(played):
                opponent, five = rival if season < NOW and g % 3 or g % 7 == 3 else rng.choice(others), g % 5
                r = template | {c: rng.randrange(3) for c in ("oreb", "dreb", "pf", "fgm", "fga", "fg3a", "ftm", "fta")} | {
                    "season": season, "game_id": f"{season}{i:02}{g:03}", "game_date": date(season - 1, 11, 1) + timedelta(2 * g), "player_id": player, "team_id": teams[i // 8],
                    "opponent_id": opponent, "opponent": ABBR[opponent], "stl": rng.randrange(4), "tov": rng.randrange(6), "blk": int(five in (0, 2, 3)), "fg3m": rng.choice((0, 1, 1, 2, 7)),
                    "pts": (25 if i < 8 else 15, 60 if five in (1, 4) else 10, 30 if five in (0, 1, 3) else 0, rng.randrange(40))[i % 4], "reb": (rng.randrange(16), 8)[i // 3 % 2], "ast": rng.randrange(1 + i)}
                rows.append(r | {key: sum(r[p] for p in parts) for (_, parts, *_), (_, key, _) in zip(STATS, GROUPS) if key}
                            | {f"fp_{OWN}": float(value(r, (), TENTHS)), f"fp_{SCORING}": float(value(r, (), fill.counted(PUBLISHED)))})
    place = {id(r): order for order, r in enumerate(sorted(rows, key=lambda r: (r["game_date"], r["game_id"])), start=1)}
    rows = [r | {"game_order": place[id(r)]} for r in rows]
    return changed(lambda p: {"games": count[p["player_id"]], "missed": 0} if p["player_id"] in count else {}), sorted(sorted(rows, key=lambda r: -r["game_order"]), key=lambda r: r["player_id"])


@cache
def settings() -> dict[str, dict]:
    """For each case: the yellow cells, the swaps (place, text, whom it means), the seasons loaded, and what differs in the
    data. The choices for "Against opponent" stand beside each number of loaded seasons."""
    names, players, first, last = list(TEAM_IDS), T["FantasyPlayers"], COMING[0], COMING[-1]
    away, home = first["away_team_id"], first["home_team_id"]
    a, h = roster(players, away), roster(players, home)
    absent = absent_players()
    out = [[p for p in roster(absent, t) if not p["games"]] for t in (away, home)]
    # Whoever met the home team in the most seasons moves to a team they never played for
    most = max(filter(ready, a), key=lambda p: len({r["season"] for r in history() if r["player_id"] == p["player_id"] and r["opponent_id"] == home}))
    before = {r["team_id"] for r in history() if r["player_id"] == most["player_id"]}
    few = {p["player_id"] for p in a[:3] + [q for q in a if not ready(q)][:2]} if any(not ready(q) for q in a) else {p["player_id"] for p in a[:5]}
    rested = {p["player_id"] for p in h[6:]}
    elsewhere = [n for n, i in TEAM_IDS.items() if i not in {away, home} | before][-1]
    new = TEAM_IDS[elsewhere]
    fourth, everybody = roster(players, new), invented_games()
    opposite = BY[4]

    def pasted(name: str) -> str:
        return "\u200b" + name.replace(" ", "\u00a0") + "\ue900, DET PG"
    return {
        "nothing picked": {},
        "this season": {"picks": {"MsGamePick": last["game"], "MsByPick": BY[0], "MsVsPick": "This season", "MsStepPick": 1}, "seasons": 3},
        "last 5 games": {"picks": {"MsAwayPick": names[24], "MsHomePick": names[3], "MsByPick": BY[1], "MsVsPick": "Last 2 seasons", "MsStepPick": 2}, "seasons": 3},
        "last 20 games": {"picks": {"MsAwayPick": names[7], "MsHomePick": names[12], "MsByPick": BY[3], "MsVsPick": "Last 3 seasons", "MsStepPick": 5}, "seasons": 3},
        "fewer seasons loaded": {"picks": {"MsAwayPick": names[5], "MsByPick": opposite, "MsVsPick": "Last 5 seasons", "MsStepPick": "Automatic"}, "seasons": 3},
        "own points": {"picks": {"MsAwayPick": names[17], "MsHomePick": names[21], "MsByPick": opposite, "MsVsPick": "All loaded seasons", "ScoringPick": OWN} | typed_points(fill.MINE), "seasons": 3},
        "against opponent": {"picks": {"MsByPick": opposite, "MsVsPick": "This season", "MsGamePick": last["game"]}},
        "swaps": {"picks": {"MsByPick": opposite, "MsVsPick": "Last 2 seasons"},
                  # Right, on the other team, a main player, chosen above, pasted, nobody, a main player whose place is taken
                  "swaps": [(1, a[8]["player"], a[8]), (2, h[8]["player"], h[8]), (3, a[5]["player"], a[5]), (4, a[8]["player"].lower(), a[8]), (5, pasted(a[9]["player"]), a[9]), (6, "Nobody Atall", None),
                            (8, a[0]["player"], a[0]), (9, h[9]["player"].upper(), h[9]), (12, h[3]["player"], h[3]), (16, pasted(h[8]["player"]), h[8])]},
        "choices in the rows": {"picks": {"MsVsPick": "Last 5 seasons", "MsByPick": BY[1]} | {f"MsOwn{n}": (*BY, "", "Median")[n % 7] for n in range(1, 209)}},
        "small teams": {"picks": {"MsVsPick": "All loaded seasons", "MsByPick": BY[0], "MsOwn3": BY[4], "MsOwn200": BY[2], "MsOwn17": BY[3]},
                        "players": changed(lambda p: {"team_id": None, "team": None} if p["team_id"] == away and p["player_id"] not in few else {"missed": 5 if p["player_id"] in rested else 4} if p["team_id"] == home and p["games"] else {})},
        "not played this season": {"picks": {"MsVsPick": "This season", "MsByPick": BY[0], "MsOwn4": BY[4]}, "seasons": 10, "players": absent, "absent": {p["player_id"] for side in out for p in side},
                                   "swaps": [(4, out[0][0]["player"], out[0][0]), (9, out[1][0]["player"], out[1][0]), (10, out[0][0]["player"], out[0][0])]},
        "equal minutes": {"picks": {"MsAwayPick": NAMES[home], "MsHomePick": elsewhere, "MsVsPick": "Last 2 seasons", "MsStepPick": "", "ScoringPick": OWN} | typed_points(fill.MINE | {"reb": 4}), "seasons": 10,
                          "players": changed(lambda p: {"mix_min": 12.5 if int(p["player_id"]) % 5 else None} if p["team_id"] == new else {})},
        "early in the season": {"picks": {"MsAwayPick": NAMES[away], "MsHomePick": NAMES[home], "MsVsPick": "Last 3 seasons"}, "seasons": 10, "days": 7},
        "changed teams": {"picks": {"MsAwayPick": elsewhere, "MsHomePick": NAMES[home], "MsByPick": opposite, "MsVsPick": "Last 5 seasons"}, "seasons": 10,
                          "players": changed(lambda p: {"team_id": new, "team": ABBR[new], "mix_min": 47.5} if p["player_id"] == most["player_id"] else {}),
                          "moved": most["player_id"], "swaps": [(6, fourth[2]["player"], fourth[2]), (13, h[10]["player"], h[10])]},
        "all seasons": {"picks": {"MsByPick": opposite, "MsVsPick": "All loaded seasons"}, "seasons": 10,
                        "swaps": [(8, a[9]["player"], a[9]), (15, pasted(h[9]["player"]), h[9]), (16, h[8]["player"], h[8])]},
        "invented games": {"picks": {"MsVsPick": "Last 3 seasons", "MsStepPick": 1, "ScoringPick": OWN} | {f"MsOwn{n}": (*BY, "", "")[n % 7] for n in range(1, 209)} | typed_points(dict.fromkeys(fill.STATS) | TENTHS),
                           "players": everybody[0], "games": everybody[1], "points": TENTHS},
        "invented games, automatic steps": {"picks": {"MsByPick": BY[0], "ScoringPick": OWN} | typed_points(dict.fromkeys(fill.STATS) | TENTHS), "players": everybody[0], "games": everybody[1], "points": TENTHS},
        "wrong picks": {"picks": {"MsGamePick": "2001-01-01 A at B", "MsAwayPick": NAMES[away], "MsHomePick": "Nobody", "MsByPick": "Median", "MsVsPick": "Ever", "MsStepPick": 3, "ScoringPick": "No such scoring"}},
        # Everybody's games of this season are taken out of the data, or those of the home team
        "new season": {"picks": {"MsOwn2": BY[4], "MsOwn14": BY[4]}, "idle": set(ABBR)},
        "one team has not played": {"picks": {"MsVsPick": "Last 2 seasons"}, "idle": {home}},
        "empty cells": {"picks": dict.fromkeys(("MsGamePick", "MsAwayPick", "MsHomePick", "MsByPick", "MsVsPick", "MsStepPick"), "")},
    }


class Case:
    def __init__(self, name: str, picks: dict = {}, swaps: list = [], seasons: int = 5, players: list[dict] | None = None, days: int | None = None, games: list[dict] | None = None, idle: set[str] = frozenset(), **about) -> None:
        self.name, self.seasons, self.idle, self.about = name, seasons, idle, about
        self.picks = picks | {f"MsSwap{n}": text for n, text, _ in swaps} | {"HistorySeasons": seasons}
        self.players = [p | ({"games": 0, "missed": None} if p["team_id"] in idle else {}) for p in players or T["FantasyPlayers"]]
        chosen, self.game = [TEAM_IDS.get(picks.get(f"Ms{t}Pick")) for t in ("Away", "Home")], None
        if not all(chosen) or chosen[0] == chosen[1]:
            self.game = next((g for g in COMING if g["game"] == picks.get("MsGamePick")), COMING[0])
            chosen = [self.game["away_team_id"], self.game["home_team_id"]]
        self.teams = chosen
        self.by = BY.index(picks.get("MsByPick")) if picks.get("MsByPick") in BY else 2
        self.back = BACK.get(picks.get("MsVsPick"), 3)
        self.points = fill.counted(about.get("points", fill.MINE) if picks.get("ScoringPick") == OWN else PUBLISHED)
        ids = {p["player_id"] for t in chosen for p in roster(self.players, t)[:8]} | {p["player_id"] for _, _, p in swaps if p}
        rows = games or loaded(ids, seasons, set(chosen))
        if days:                                    # the season is young
            start = min(r["game_date"] for r in history() if r["season"] == NOW)
            played = {}
            for r in history():
                if r["season"] == NOW and r["game_date"] < start + timedelta(days):
                    played[r["player_id"]] = played.get(r["player_id"], 0) + 1
            self.players = [p | {"games": played.get(p["player_id"], 0), "missed": 0} for p in self.players]
            ids = {p["player_id"] for t in chosen for p in roster(self.players, t)[:8]}
            rows = [r for r in loaded(ids, seasons, set(chosen)) if r["season"] < NOW or r["game_date"] < start + timedelta(days)]
        rows = [r for r in rows if r["season"] < NOW or r["player_id"] not in about.get("absent", ())]
        resting = {p["player_id"] for p in self.players if p["team_id"] in idle}
        rows = [r for r in rows if r["season"] < NOW or not (r["player_id"] in resting or idle & {r["team_id"], r["opponent_id"]})]
        form = [r | ({"season": NOW - 1} if r["team_id"] in idle else {}) for r in T["TeamForm"]]
        self.rows = {t: T[t] for t in ("Teams", "Seasons", "Status", "Scoring", "Players")} | {"UpcomingGames": COMING, "FantasyPlayers": self.players, "PlayerGames": rows, "TeamForm": form,
            "PlayerForm": [{"season": NOW, "player_id": p["player_id"], "player": p["player"], "split": split, "games": min(p["games"], n)} for p in self.players if p["games"] for split, n in (("SEASON", 99), *LAST.items())]}
        self.games = {}
        for r in rows:
            self.games.setdefault(r["player_id"], []).append(r)
        for mine in self.games.values():
            mine.sort(key=lambda r: (r["game_date"], int(r["game_id"])), reverse=True)
        self.main = [p for t in chosen for p in (roster(self.players, t) + [None] * 8)[:8]]
        self.men, self.wrong = list(self.main), {}          # who counts, and why a swap does not
        for n, _, p in sorted(swaps, key=lambda s: s[0]):
            side = (n - 1) // 8
            taken = [q["player_id"] for q in self.main[8 * side:8 * side + 8] if q] + [q["player_id"] for q in self.men[8 * side:n - 1] if q]
            if p is None or p["team_id"] != chosen[side]:
                self.wrong[n] = NOT_HERE
            elif p["player_id"] in taken:
                self.wrong[n] = TAKEN
            else:
                self.men[n - 1] = p
        self.lines = [self.line(g, s) for _, g, s in ROWS]

    def line(self, g: int, s: int) -> dict | None:
        """All that a row of the tables shows."""
        p, (label, parts, shown, points) = self.men[s], STATS[g]
        if p is None:
            return None
        mine, rival = self.games.get(p["player_id"], []), self.teams[1 - s // 8]
        now = [r for r in mine if r["season"] == NOW]
        sets = [now, now[:5], now[:10], now[:20], [r for r in mine if r["opponent_id"] == rival and r["season"] > NOW - self.back]]
        values = [[value(r, parts, self.points) for r in rows] for rows in sets]
        averages, own = [mean(v) for v in values], self.picks.get(f"MsOwn{16 * g + s + 1}")
        which, size = BY.index(own) if own in BY else self.by, self.picks.get("MsStepPick")
        if not points:
            size = 1
        elif size not in (1, 2, 5):
            size = 5 if max((a for a in averages if a is not None), default=0) >= 15 else 2
        return {"player": p, "team": ABBR[p["team_id"]], "statistic": label, "side": s // 8, "averages": averages, "games": [len(v) for v in values], "which": which, "n": len(values[which]), "shown": shown, "values": values[which],
                **steps(values[which], averages, averages[which], size, shown)}

    def summary(self) -> list[list]:
        found = []
        for x in filter(None, self.lines):
            n, green, safe, reached = (x[k] for k in ("n", "green", "safe", "reached"))

            def words(k: int) -> list[str]:
                return [f"{k * x['size']}+", f"{reached(k)} of {n}"] if k else ["none", "–"]
            safer = words(safe) if safe or not green or 10 * reached(green) < 6 * n else ["same", words(green)[1]]
            found.append([x["player"]["player"], x["team"], x["statistic"], *(words(green) + safer if n else ["–"] * 4)])
        return found

    def swap_message(self) -> str:
        if not self.wrong:
            return ""
        n, more = min(self.wrong), len(self.wrong) - 1
        return (f"Swap for: \"{self.picks[f'MsSwap{n}']}\" is {self.wrong[n]} and does not count."
                + ("" if not more else "  One more does not count." if more == 1 else f"  {more} more do not count."))

    def message(self) -> str:
        """The red line on top. That a team has not played yet stands there only when there is nothing else to say."""
        first = {"wrong picks": f"{GONE}  Highlight by: not in the list. Last 10 games is used.  Against opponent: not in the list. Last 3 seasons is used.  "
                                "Points in steps of: pick Automatic, 1, 2 or 5. Automatic is used.", "fewer seasons loaded": BOTH}.get(self.name, "")
        waiting = [ABBR[t] for t in self.teams if t in self.idle]
        return first or self.swap_message() or ("" if not waiting else f"No games this season yet. {EARLIER}" if len(waiting) == 2 else f"{waiting[0]} has no games this season yet. {EARLIER}")

    # What the sheet shows
    def cell(self, row: int, col: int):
        """Rows and columns from 0, as in the constants of the sheet."""
        return self.ws.cell(row + 1, col + 1)

    def look(self, row: int, col: int) -> dict:
        return self.marks.get((NAME, self.cell(row, col).coordinate), {})


def named(p: dict) -> str:
    return p["player"] + (f" (missed {p['missed']})" if (p["missed"] or 0) >= 5 else "")


def _write(path, rows: dict, picks: dict, more: tuple = ()) -> None:
    data.BLOCKS, data.LEAGUE_ROWS = {}, ()
    fill.SHEETS = [s for s in SHEETS if s.name in NEEDED]            # in this process only
    fill.write(path, rows, picks, more)


def _calculate(names: tuple, folder, rules: list) -> dict:
    """Several cases in one run of LibreOffice."""
    paths = [folder / f"{CASES.index(name)}.xlsx" for name in names]
    for name, path in zip(names, paths):
        case = Case(name, **settings()[name])
        _write(path, case.rows, case.picks, (marks.sheet(rules),))
    fill.calculate(paths[0], folder, *paths[1:])
    return {name: folder / "calculated" / path.name for name, path in zip(names, paths)}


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
def pool():
    if not shutil.which("soffice"):
        pytest.skip("needs LibreOffice")
    settings()                              # once, for all processes
    with ProcessPoolExecutor(JOBS, mp_context=get_context("fork")) as found:
        yield found


@pytest.fixture(scope="module")
def found(empty, pool, tmp_path_factory):
    rules, cases = marks.rules(empty, (NAME,), last_row=BARS[-1] + 18), {}
    jobs = [pool.submit(_calculate, CASES[i::2 * JOBS], tmp_path_factory.mktemp(f"part{i}"), rules) for i in range(2 * JOBS)]
    for name, path in ((n, p) for job in jobs for n, p in job.result().items()):
        case = cases[name] = Case(name, **settings()[name])
        case.book = fill.read_analysis(path)
        case.ws, case.marks = case.book[NAME], marks.shown(case.book, rules)
        case.first, case.never = {}, set()      # LibreOffice applies only the first rule that is true
        for r, (_, cell, _, (color, _, slanted, drawn, text)) in enumerate(rules, start=1):
            if case.book["Marks"].cell(r, 1).value == 1:
                case.first.setdefault(cell, (color, slanted, drawn))
                case.never |= {cell} if text == NEVER else set()
    return cases


@pytest.fixture(params=CASES)
def case(request, found):
    return found[request.param]


# The calculation itself

def test_the_averages_are_those_of_the_published_form():
    """Every average of this season and of the last 5, 10 and 20 games, for every player and statistic, to 2 decimals."""
    mine, checked = {}, 0
    for r in history():
        if r["season"] == NOW:
            mine.setdefault(r["player_id"], []).append(r)
    keys = [f"{key}_pg" if key else f"fp_{SCORING}_pg" for _, key, _ in GROUPS]
    for form in T["PlayerForm"]:
        if form["split"] in ("SEASON", *LAST) and form["player_id"] in mine:
            rows = sorted(mine[form["player_id"]], key=lambda r: (r["game_date"], int(r["game_id"])), reverse=True)[:LAST.get(form["split"], 200)]
            assert len(rows) == form["games"]
            for (_, parts, *_), key in zip(STATS, keys):
                assert abs(mean([value(r, parts, fill.counted(PUBLISHED)) for r in rows]) - Fraction(str(form[key]))) <= Fraction("0.005000001"), (form["player"], form["split"], key)
                checked += 1
    assert checked > 1000


def test_a_short_name_means_one_team():
    """The sheet finds the games against a team by its short name, which must not have changed in the 10 seasons."""
    assert {(r["opponent_id"], r["opponent"]) for r in history()} == set(ABBR.items())


def test_the_steps_by_hand():
    """Three rows that anyone can count."""
    def of(numbers, size=1, shown=10, others=()):
        values = [Fraction(n) for n in numbers]
        return steps(values, [mean(values), *map(Fraction, others)], mean(values), size, shown)
    x = of([30, 22, 22, 22, 4], 5)                                                  # 20 on average, exactly: reached by 4 of 5, and no lower step by more but 5+ is by 4 as well
    assert (x["green"], x["safe"], x["reached"](4), x["first"]) == (4, 0, 4, 1)
    x = of([9, 9, 3, 3, 2, 2, 2, 2, 1, 1])                                          # 3.4: 3+ by 4 of 10, 2+ by 8
    assert (x["green"], x["safe"], x["reached"](3), x["reached"](2)) == (3, 2, 4, 8)
    assert (of([3, 0, 0, 0, 0], shown=5)["green"], of([3, 0, 0, 0, 0], shown=5)["safe"]) == (0, 0)
    assert (of([1, 1, 1, 0, 0], shown=5)["green"], of([1, 1, 1, 0, 0], shown=5)["safe"]) == (0, 1)      # 0.6 on average, and 1+ in 3 of 5
    assert of([25, 25], shown=10)["first"] == 21 and of([25, 25], others=(5,))["first"] == 17 and of([40, 40], others=(0,))["first"] == 32


def test_the_constants_say_what_the_tables_are():
    assert [(label, shown) for label, _, shown in GROUPS] == [(label, shown) for label, _, shown, _ in STATS]
    assert [key for _, key, _ in GROUPS] == ["pts", "reb", "ast", "fg3m", "pra", "pr", "pa", "ra", "stl", "blk", "sb", "tov", ""]
    assert (FEW, LONG, HEAD, CHOICE, PLAYER, TEAM) == (5, 5, 6, 8, 1, 2) and list(BARS) == [17 + 18 * g for g in range(13)]
    assert (tuple(MEN), tuple(MEANS), tuple(STEPS), tuple(SUMMARY)) == (tuple(range(8, 16)), tuple(range(3, 8)), tuple(range(9, 19)), tuple(range(20, 27)))


# The sheet

def test_the_players_and_their_averages(case):
    for (r, g, _), x in zip(ROWS, case.lines):
        got = [case.cell(r, c) for c in (PLAYER, TEAM, *MEANS)]
        if x is None:
            assert not [c.coordinate for c in (*got, *(case.cell(r, c) for c in STEPS)) if c.value not in (None, "")], r
            continue
        assert [c.value for c in got[:2]] == [named(x["player"]), x["team"]], r
        for cell, average, versus in zip(got[2:], x["averages"], (0, 0, 0, 0, 1)):
            same(cell, float(average) if average is not None else "–" if versus else None, (x["player"]["player"], x["statistic"]))
        for i, (c, n) in enumerate(zip(MEANS, x["games"])):
            if n:                                   # grey for few games, and the one that counts for the row
                look = case.look(r, c)
                assert bool(look.get("slanted")) == (n < 5), case.cell(r, c).coordinate
                assert ("underline" in look.get("drawn", ())) == (i == x["which"]), case.cell(r, c).coordinate
                assert case.first.get(case.cell(r, c).coordinate, (None, False, frozenset()))[1:] == (n < 5, frozenset(["underline"] * (i == x["which"])))


def test_the_steps(case):
    for (r, _, _), x in zip(ROWS, case.lines):
        for i, c in enumerate(STEPS):
            cell, look = case.cell(r, c), case.look(r, c)
            k = x["first"] + i if x and i < x["shown"] else None
            assert (cell.value or "") == ("" if k is None else f"{k * x['size']}+" + (f"  {x['reached'](k)}/{x['n']}" if x["n"] else "")), (cell.coordinate, x and x["player"]["player"])
            green, dashed = look.get("fill") == GREEN, any("ashed" in line for line in look.get("drawn", ()))
            assert (green, dashed) == ((k == x["green"], k == x["safe"]) if k else (False, False)), (cell.coordinate, x and x["player"]["player"])
            assert not green or look.get("drawn"), cell.coordinate             # a border too: never color alone
            never = k is not None and x["n"] > 0 and x["reached"](k) == 0           # pale, and neither green nor dashed
            assert (cell.coordinate in case.never) == never and not (never and (green or dashed)), cell.coordinate
            assert case.first.get(cell.coordinate, (None, False, frozenset()))[::2] == (look.get("fill"), look.get("drawn", frozenset())), cell.coordinate


def test_the_steps_keep_the_rules(case):
    """Read from the sheet alone: the safer step is lower, was reached more often and in at least 60%, and the green one has a step above it."""
    for r, _, _ in ROWS:
        texts = [str(case.cell(r, c).value or "") for c in STEPS]
        shown = [re.fullmatch(r"(\d+)\+(?:  (\d+)/(\d+))?", t) for t in texts if t]
        numbers = [int(m[1]) for m in shown]
        assert all(b - a == numbers[1] - numbers[0] and a % (numbers[1] - numbers[0]) == 0 for a, b in zip(numbers, numbers[1:])) and (not numbers or numbers[0] > 0), r
        green = [i for i, c in enumerate(STEPS) if case.look(r, c).get("fill") == GREEN]
        safe = [i for i, c in enumerate(STEPS) if any("ashed" in line for line in case.look(r, c).get("drawn", ()))]
        assert len(green) < 2 and len(safe) < 2 and not set(green) & set(safe), r
        if green:
            assert green[0] + 1 < len(shown), r
        if safe:
            n, often = int(shown[safe[0]][3]), int(shown[safe[0]][2])
            assert 10 * often >= 6 * n > 0, r
            assert safe[0] < green[0] and often > int(shown[green[0]][2]) if green else safe[0] == 0 and numbers[0] == numbers[1] - numbers[0], r


def test_the_summary(case):
    wanted = case.summary()
    top = HEAD + 2
    for i in range(len(ROWS)):
        r, line = top + i, wanted[i] if i < len(wanted) else [None] * 7
        assert [case.cell(r, c).value or None for c in SUMMARY] == line, r
        ends = i < len(wanted) and (i + 1 == len(wanted) or wanted[i + 1][2] != line[2])
        assert {bool(set(case.look(r, c).get("drawn", ())) - {"underline"}) for c in SUMMARY} == {ends}, r
    assert [case.cell(HEAD + 1, c).value for c in SUMMARY] == ["Player", "Team", "Statistic", "By average", "Reached", "Safer", "Reached"]


def test_the_main_players(case):
    for s, p in enumerate(case.main):
        r, (name, place, minutes, swap, counts) = MEN[s % 8], ((1, 2, 3, 4, 7), (9, 11, 12, 13, 16))[s // 8]
        assert [case.cell(r, c).value or None for c in (name, place)] == ([named(p), p["position"]] if p else [None, None]), (r, s)
        same(case.cell(r, minutes), p and p["mix_min"], p and p["player"])
        typed = case.picks.get(f"MsSwap{s + 1}")
        assert (case.cell(r, swap).value or None) == typed
        assert (case.cell(r, counts).value or None) == (None if not typed else "✗ no" if s + 1 in case.wrong else "✓ yes"), s
    listed = [names_listed(case, f"MsSwap{n}") for n in (1, 9)]
    assert listed == [[p["player"] for p in roster(case.players, t)[8:]] for t in case.teams]        # nobody who is a main player


def names_listed(case, cell: str) -> list[str]:
    """What the list of a yellow cell offers. The list is a column on the Lists sheet, up to its last player."""
    at = case.book.defined_names[cell].attr_text.split("!")[1].replace("$", "")
    source = next(rule.formula1.lstrip("=") for rule in case.ws.data_validations.dataValidation if at in rule.sqref)
    first = re.match(r"Lists!\$([A-Z]+)\$(\d+)", case.book.defined_names[source].attr_text)
    column = [case.book["Lists"][f"{first[1]}{int(first[2]) + i}"].value for i in range(40)]
    return [name for name in column if name not in (None, "")]


def test_the_lines_on_top(case):
    ws, last = case.ws, T["Status"][0]["data_through"]
    assert ws["B1"].value == NAME and ws["D1"].value == f"Games through {last:%b} {last.day}, {last.year}"
    assert (case.cell(3, 1).value or "").strip() == case.message()
    top = [str(c.value) for row in ws.iter_rows(max_row=HEAD) for c in row if c.value not in (None, "")]
    own = sum(v in BY for k, v in case.picks.items() if k.startswith("MsOwn"))
    assert [t for t in top if " own choice" in t] == ([f"{own} rows have their own choice" if own > 1 else "1 row has its own choice"] if own else [])
    bars = " ".join(str(c.value) for c in ws[HEAD + 1][:SUMMARY[0]] if c.value)
    away, home = (NAMES[t] for t in case.teams)
    assert re.search(f"{re.escape(away)}.*{re.escape(home)}", bars), bars
    g = case.game
    assert (f"{g['game_date']:%a, %b} {g['game_date'].day}" + (f", {clock(g['tipoff_et'])} ET" if g["tipoff_et"] else "") if g else "Your own pick") in bars, bars


def test_the_note_on_the_seasons(case):
    """Only when fewer seasons are loaded than picked."""
    texts = [str(c.value) for row in case.ws.iter_rows(max_col=SUMMARY[0]) for c in row if isinstance(c.value, str) and re.search(r"\d{4}-\d\d", c.value) and "loaded" in c.value]
    if case.name == "fewer seasons loaded":
        assert texts and all(SEASONS[NOW - 2] in t for t in texts)
    else:
        assert not texts


def test_nothing_shows_an_error(case):
    assert not [c.coordinate for row in case.ws.iter_rows() for c in row if str(c.value).startswith("#")]


def test_the_cases_show_what_they_are_for(found):
    lines = {name: [x for x in case.lines if x] for name, case in found.items()}
    matrix = {(case.seasons, case.back) for case in found.values()}
    assert matrix == {(loaded, back) for loaded in (3, 5, 10) for back in BACK.values()}
    assert {x["which"] for x in lines["choices in the rows"]} == set(range(5)) and {case.by for case in found.values()} == set(range(5))
    assert {x["size"] for x in lines["nothing picked"] if x["shown"] == 10 and x["statistic"].startswith("Points")} == {2, 5}
    assert {(name, x["size"]) for name in ("this season", "last 5 games", "last 20 games") for x in lines[name] if x["statistic"] == "Points"} == {("this season", 1), ("last 5 games", 2), ("last 20 games", 5)}
    # Every season more brings more games against the opponent
    whole = found["all seasons"]
    met = [sum(r["opponent_id"] == whole.teams[1 - s // 8] and r["season"] > NOW - back for s, p in enumerate(whole.men) for r in whole.games.get(p["player_id"], [])) for back in (1, 2, 3, 5, 99)]
    assert met[1:] == sorted(set(met[1:])) and met[0] <= met[1]
    small = found["small teams"]
    assert small.main[4:8] == [small.main[4], None, None, None] and small.main[8:].count(None) == 0 and sum(map(ready, small.main[8:])) == 6
    absent = [x for x in lines["not played this season"] if x["player"]["player_id"] in found["not played this season"].about["absent"]]
    assert {x["games"][0] for x in absent} == {0} and {x["n"] for x in absent} >= {0}
    assert {x["n"] < 5 for x in lines["early in the season"]} == {True} and any(x["n"] for x in lines["early in the season"])
    moved = found["changed teams"]
    past = [r for r in moved.games[moved.about["moved"]] if r["opponent_id"] == moved.teams[1]]
    assert moved.men[0]["player_id"] == moved.about["moved"] and past and moved.teams[0] not in {r["team_id"] for r in past}
    new = found["new season"]
    assert not [r for r in new.rows["PlayerGames"] if r["season"] == NOW] and {x["games"][0] for x in lines["new season"]} == {0} and any(x["n"] for x in lines["new season"])
    assert {(x["side"], x["games"][0] > 0) for x in lines["one team has not played"]} >= {(0, True), (1, False)} and (1, True) not in {(x["side"], x["games"][0] > 0) for x in lines["one team has not played"]}
    assert any(x["reached"](x["first"] + i) == 0 for x in lines["nothing picked"] + lines["invented games"] if x["n"] for i in range(x["shown"]))
    swaps = found["swaps"]
    assert sorted(swaps.wrong) == [2, 3, 4, 6, 8, 12] and set(swaps.wrong.values()) == {NOT_HERE, TAKEN} and len(found["not played this season"].wrong) == 1
    assert set(found) == set(settings()) == set(CASES)
    everything = lines["invented games"]            # these hold on every day of the year
    assert {x["n"] for x in everything} >= {1, 3, 4, 5, 6, 9, 10, 11, 19, 20, 21, 50}
    assert any(average and average % x["size"] == 0 and floor(sum(float(v) for v in x["values"]) / x["n"] / x["size"]) < x["green"] for x in everything for average in [x["averages"][x["which"]]])
    fifteen = [x for x in lines["invented games, automatic steps"] if x["statistic"] == "Points" and max(a for a in x["averages"] if a is not None) == 15]
    assert fifteen and {x["size"] for x in fifteen} == {5}
    kinds = {(bool(x["green"]), bool(x["safe"])) for x in everything if x["n"]}
    assert kinds == {(g, s) for g in (True, False) for s in (True, False)} and {"same", "none"} < {row[5] for row in found["invented games"].summary()}
    assert any(x["safe"] and x["safe"] < x["first"] for x in everything)                 # a safer step that only the summary shows
    assert any(10 * x["reached"](x["safe"]) == 6 * x["n"] for x in everything if x["safe"])       # 60% exactly


# Other data

def sorted_tables(rows: list[dict]) -> dict[str, list[dict]]:
    """PlayerGames as a person may sort it. "one player": only the games of the last of the 16 stand the wrong way round."""
    last = Case("sorted", seasons=3).men[-1]["player_id"]
    turned = iter([r for r in rows if r["player_id"] == last][::-1])
    return {"one player": [next(turned) if r["player_id"] == last else r for r in rows], "shuffled": random.Random(5).sample(rows, len(rows)), "by date": sorted(rows, key=lambda r: -r["game_order"]), "oldest first": rows[::-1],
            "by points": sorted(rows, key=lambda r: (r["player_id"], -r["pts"], -r["game_order"]))}


def _messages(names: tuple, folder) -> dict:
    """The message line of workbooks whose data is not as it should be, and the cells below it."""
    first, last = COMING[0], COMING[-1]
    base, waiting = Case("sorted", seasons=3), Case("waiting", seasons=3, idle=set(ABBR), swaps=[(2, "Nobody Atall", None)])
    rows = base.rows["PlayerGames"]
    books = {
        "new season, wrong swap": (waiting.rows["PlayerGames"], waiting.picks, waiting.rows),
        **{how: (table, {}, {}) for how, table in sorted_tables(rows).items()},
        "no games": (rows, {}, {"UpcomingGames": []}),
        "one team, no games": (rows, {"MsAwayPick": NAMES[first["home_team_id"]]}, {"UpcomingGames": []}),
        "same teams": (rows, {f"Ms{t}Pick": NAMES[first["home_team_id"]] for t in ("Away", "Home")}, {}),
        "same teams, no games": (rows, {f"Ms{t}Pick": NAMES[last["home_team_id"]] for t in ("Away", "Home")}, {"UpcomingGames": []}),
    }
    paths = {name: folder / f"{name.replace(' ', '-').replace(',', '')}.xlsx" for name in names}
    for name, path in paths.items():
        mixed, picks, more = books[name]
        _write(path, base.rows | {"PlayerGames": mixed} | more, picks | {"HistorySeasons": 3})
    fill.calculate(*list(paths.values())[:1], folder, *list(paths.values())[1:])
    return {name: folder / "calculated" / path.name for name, path in paths.items()}


@pytest.fixture(scope="module")
def others(pool, tmp_path_factory):
    names = ("shuffled", "by date", "oldest first", "by points", "one player", "no games", "same teams", "same teams, no games", "one team, no games", "new season, wrong swap")
    jobs = [pool.submit(_messages, names[i::JOBS], tmp_path_factory.mktemp(f"other{i}")) for i in range(JOBS)]
    return {name: fill.read_analysis(path)[NAME] for job in jobs for name, path in job.result().items()}


@pytest.mark.parametrize("name", ("shuffled", "by date", "oldest first", "by points", "one player"))
def test_a_sorted_table_is_noticed(others, name):
    """The message says so, and nobody has numbers: with a sort inside each player, the first and the last row of one player can be right by chance."""
    ws, case, table = others[name], Case("sorted", seasons=3), sorted_tables(Case("sorted", seasons=3).rows["PlayerGames"])[name]
    assert ws.cell(4, 2).value == SORTED
    for (r, _, _), x in zip(ROWS, case.lines):
        assert [ws.cell(r + 1, c + 1).value for c in (PLAYER, TEAM)] == [named(x["player"]), x["team"]], r
        assert [ws.cell(r + 1, c + 1).value or None for c in MEANS] == [None] * 4 + ["–"] and not any("/" in str(ws.cell(r + 1, c + 1).value) for c in STEPS), r
    assert {ws.cell(HEAD + 3 + i, c + 1).value for i in range(len(ROWS)) for c in SUMMARY[3:]} == {"–"}
    if name == "one player":                    # the others are as they should be
        assert sum(orders != sorted(orders, reverse=True) for p in case.men for orders in [[g["game_order"] for g in table if g["player_id"] == p["player_id"]]]) == 1


@pytest.mark.parametrize("name, message", (("no games", "No games in the next 7 days. Pick two teams."), ("one team, no games", "No games in the next 7 days. Pick two teams."),
                                           ("same teams, no games", "Pick two different teams.")))
def test_without_a_game(others, name, message):
    ws = others[name]
    assert ws.cell(4, 2).value == message
    assert_blank(ws)


def test_a_new_season_is_mentioned_only_when_nothing_else_is(others):
    assert others["new season, wrong swap"].cell(4, 2).value == 'Swap for: "Nobody Atall" is not on this team and does not count.'


def test_two_equal_teams(others):
    """The upcoming game is shown until two different teams are picked."""
    ws = others["same teams"]
    assert ws.cell(4, 2).value == "Pick two different teams."
    assert ws.cell(BARS[0] + 3, TEAM + 1).value == COMING[0]["away_team"]


def assert_blank(ws) -> None:
    """No player, no number, no error."""
    cells = [ws.cell(r + 1, c + 1) for r, _, _ in ROWS for c in (PLAYER, TEAM, *MEANS, *STEPS)] + [ws.cell(HEAD + 3 + i, c + 1) for i in range(len(ROWS)) for c in SUMMARY]
    cells += [ws.cell(r + 1, c + 1) for r in MEN for c in (1, 2, 3, 7, 9, 11, 12, 16)]
    assert not [c.coordinate for c in cells if c.value not in (None, "")]
    assert not [c.coordinate for row in ws.iter_rows() for c in row if str(c.value).startswith("#")]


# The file as it is published

def test_before_the_first_refresh_the_stored_texts_are_right(empty, tmp_path):
    if not shutil.which("soffice"):
        pytest.skip("needs LibreOffice")
    stored, calculated = (fill.read_analysis(path)[NAME] for path in (empty, fill.calculate(empty, tmp_path)))
    assert stored.cell(4, 2).value == NO_DATA
    assert_blank(stored)
    for row in stored.iter_rows():
        for cell in row:
            assert (cell.value or None) == (calculated[cell.coordinate].value or None), cell.coordinate


def test_what_can_be_picked(formulas):
    ws, rules = formulas[NAME], {}
    for rule in ws.data_validations.dataValidation:
        for area in rule.sqref.ranges:
            for row in ws[str(area)] if ":" in str(area) else ((ws[str(area)],),):
                rules |= {cell.coordinate: rule for cell in row}
    where = {n: d.attr_text.split("!")[1].replace("$", "") for n, d in formulas.defined_names.items() if re.fullmatch(r"Ms(\w+Pick|Swap\d+|Own\d+)", n) and d.attr_text.startswith(NAME)}

    def offered(name: str) -> list[str]:
        source = rules[where[name]].formula1.lstrip("=")
        if source.startswith('"'):
            return source.strip('"').split(",")
        area = formulas.defined_names[source].attr_text.split("!")[1].replace("$", "")
        return [str(c.value) for row in formulas["Lists"][area] for c in row]
    assert offered("MsByPick") == list(BY) and offered("MsVsPick") == list(BACK) and offered("MsStepPick") == ["Automatic", "1", "2", "5"]
    assert [rules[where[f"Ms{n}Pick"]].formula1.lstrip("=") for n in ("Game", "Away", "Home")] == ["GameList", "TeamList", "TeamList"]
    assert {(n.startswith("MsSwap"), n.startswith("MsOwn")) for n in where} == {(True, False), (False, True), (False, False)} and len(where) == 6 + 16 + 208
    assert [ws[where[f"Ms{n}Pick"]].value for n in ("By", "Vs", "Step")] == [BY[2], "Last 3 seasons", "Automatic"]
    for r, g, s in ROWS:
        assert where[f"MsOwn{16 * g + s + 1}"] == ws.cell(r + 1, CHOICE + 1).coordinate and offered(f"MsOwn{16 * g + s + 1}") == list(BY)
    for s in range(16):
        assert where[f"MsSwap{s + 1}"] == ws.cell(MEN[s % 8] + 1, (5, 14)[s // 8]).coordinate and not rules[where[f"MsSwap{s + 1}"]].showErrorMessage     # any spelling of a name


def test_the_tables_are_easy_to_tell_apart(formulas):
    """Two tints for the teams, a dark line between them, a bar for every table, and a link to each."""
    ws = formulas[NAME]
    assert ws.freeze_panes and ws.freeze_panes.endswith(str(HEAD + 1)) and ws.column_dimensions["A"].hidden
    links = [(c.value, c.hyperlink.location) for c in ws[HEAD] if c.hyperlink]
    assert len(links) >= len(STATS)
    for (label, *_), bar, (_, link) in zip(STATS, BARS, links):
        assert str(ws.cell(bar + 1, 2).value).startswith(label) and ws.cell(bar + 1, 2).fill.fgColor.rgb[2:] == NAVY
        assert bar < int(re.search(r"!\$?[A-Z]+\$?(\d+)", link)[1]) <= bar + 3, link
    for r, _, s in ROWS:
        assert {ws.cell(r + 1, c + 1).fill.fgColor.rgb[2:] for c in (PLAYER, TEAM)} == {STRONG[s // 8]}, r
        assert {ws.cell(r + 1, c + 1).fill.fgColor.rgb[2:] for c in (*MEANS, *STEPS)} == {LIGHT[s // 8] if s % 2 else "FFFFFF"}, r
        assert {ws.cell(r + 1, c + 1).border.bottom.color.rgb[2:] == NAVY for c in (PLAYER, TEAM, *MEANS, *STEPS)} == {s in (7, 15)}, r


def written(formulas) -> list[tuple[str, str]]:
    """The formulas of this sheet, and all on the Lists sheet but the keys of the names in its first row."""
    lists = formulas["Lists"]
    width = max(cell.column for cell in lists[2] if cell.value) + 3         # the single values stand after the columns
    cells = [c for row in formulas[NAME].iter_rows() for c in row] + [c for row in lists.iter_rows(min_row=2, max_col=width) for c in row]
    return [(f"{c.parent.title}!{c.coordinate}", text) for c in cells if (text := str(getattr(c.value, "text", c.value))).startswith("=")]


def test_it_stays_quick(formulas):
    """PlayerGames has more than 70,000 rows: for each player only two formulas, MATCH and COUNTIF, may look through a whole column of it."""
    whole = [(at, text) for at, text in written(formulas) if re.search(r"(?<!INDEX\()(?<!ROWS\()PlayerGames\[(?!#)", text) and re.search(r"\bMs", text)]
    assert len(whole) == 2 * 16 and all(len(re.findall(r"(?<!INDEX\()(?<!ROWS\()PlayerGames\[(?!#)", text)) == 1 for _, text in whole), whole[:3]


def test_an_average_just_below_a_step_reaches_it(formulas):
    """An average of 25 can be 24.9999999999 in a computer. INT of LibreOffice forgives that, INT of Excel does not: so no
    calculation here can show a missing ROUND, only the formulas can."""
    averages = re.compile(rf"{NAME}!\$D\$\d+:\$H\$\d+")
    cut = [text for _, text in written(formulas) if averages.search(text) and "INT(" in text]
    assert len(cut) >= len(ROWS) and not [text for text in cut if re.search(r"INT\((?!ROUND\()", text)]


def test_the_words(formulas):
    texts = " ".join(c.value for row in formulas[NAME].iter_rows() for c in row if isinstance(c.value, str) and not c.value.startswith("="))
    assert not re.search(r"\b(he|she|his|her)\b", texts, re.I)
    legend = " ".join(str(c.value) for c in formulas[NAME][5] if c.value)
    assert all(words in legend for words in ("the average that counts", "the step that the average reaches", "safer: reached more often than green, in at least 60% of the games"))
