"""What the Fantasy sheet must show, calculated separately from its formulas. The best lineup comes from trying out every
way to fill the slots (dynamic programming over the slots used), not from the rules the formulas follow."""

from __future__ import annotations

import csv
from datetime import date, timedelta
from functools import cached_property
from math import floor

import fill
from nbaworkbook.queries import OWN

STATS = fill.STATS
with (fill.PIPELINE / "config" / "fantasy_scoring.csv").open(encoding="utf-8") as _file:
    ESPN = {r["stat"]: float(r["ESPN_Points"]) for r in csv.DictReader(_file)}
UNIT = 10 ** 6                                  # the lineups are found in whole numbers: a millionth of a point, times UNIT
NAMES = {"G": "guard", "F": "forward", "C": "center"}


def rounded(x: float, digits: int = 0) -> float:
    """As Excel rounds: half away from zero, whatever the last binary digit."""
    return (1 if x >= 0 else -1) * floor(abs(x) * 10 ** digits + 0.5 + 1e-7) / 10 ** digits


def fill_slots(players: list[tuple[int, str]], slots: tuple[int, ...], more: str = "") -> tuple[list[int], int, list[int]]:
    """The highest total for every number of G, F, C and UTIL slots up to `slots`; each player takes one slot or none.
    `more`: room for one more player of that position. Returns the totals, and the last place and the step of each slot."""
    use = [min(slots[p], sum(letter in where for _, where in players) + (letter in more)) for p, letter in enumerate("GFC")]
    use.append(min(slots[3], len(players) + 1))
    steps, size = [], 1
    for n in use:
        steps.append(size)
        size *= n + 1
    totals = [0] * size
    allowed = [[at // steps[p] % (use[p] + 1) > 0 for p in range(4)] for at in range(size)]
    for value, where in players:
        own = [p for p in range(4) if p == 3 or "GFC"[p] in where]
        for at in range(size - 1, -1, -1):
            for p in own:
                if allowed[at][p] and totals[at - steps[p]] + value > totals[at]:
                    totals[at] = totals[at - steps[p]] + value
    return totals, size - 1, [steps[p] if use[p] else 0 for p in range(4)]


def points(total: int) -> float:
    return total // UNIT / 1e6


class League:
    """The answers for one set of yellow cells. `picks`: the address or name of the cell -> what is typed there."""

    def __init__(self, picks: dict, tables: dict[str, list[dict]]) -> None:
        self.picks, self.tables = picks, tables
        self.pool = tables["FantasyPlayers"]
        self.by_name = {r["player"].lower(): r for r in self.pool}
        self.season = max((r["season"] for r in self.pool), default=0)
        games = [g for g in tables["Schedule"] if g["season_type"] == "REG"]
        self.opening, self.closing = min((g["game_date"] for g in games), default=None), max((g["game_date"] for g in games), default=None)
        self.teams_on: dict[date, set[str]] = {}
        for g in games:
            self.teams_on.setdefault(g["game_date"], set()).update((g["home_team_id"], g["away_team_id"]))
        typed = self.cell("C8", "")
        self.start = typed if isinstance(typed, date) else date.today()
        days = self.cell("C9", 7)
        self.days = max(1, min(14, int(days))) if isinstance(days, (int, float)) else 7
        self.dates = [self.start + timedelta(days=d) for d in range(28)]
        self.own = self.cell("ScoringPick") == OWN
        typed = {k: self.number(f"C{36 + i}", ESPN[k]) for i, k in enumerate(STATS)}
        self.points = fill.counted(typed)
        self.values = typed if self.own else ESPN
        self.slots = tuple(max(0, floor(self.number(f"C{29 + i}", n))) for i, n in enumerate((3, 3, 1, 3)))
        self.places = sum(self.slots) + max(0, floor(self.number("C33", 3)))
        self.scores = {r["player_id"]: self.score(r) for r in self.pool}
        self.rows = [self.typed(i) for i in range(16)]
        self.mine = sorted((r for r in self.rows if r["counts"]), key=lambda r: (-r["score"], r["i"]))

    def cell(self, address: str, default=None):
        return self.picks.get(f"Fantasy!{address}", self.picks.get(address, default))

    def number(self, address: str, default: float) -> float:
        value = self.cell(address, default)
        return value if isinstance(value, (int, float)) else 0

    def score(self, r: dict) -> float | None:
        return None if r["mix_min"] is None else round(sum(self.values[k] * r[f"mix_{k}"] for k in STATS), 6)

    def typed(self, i: int) -> dict:
        name, where, out = (str(self.cell(f"{c}{11 + i}", "") or "").replace("\xa0", " ").strip() for c in "BCD")
        found = self.by_name.get(name.lower())
        first = found is not None and all(str(self.cell(f"B{11 + j}", "") or "").strip().lower() != name.lower() for j in range(i))
        own = "/".join(p for p in "GFC" if p in where.upper()) or (found or {}).get("position") or ""
        score = self.scores[found["player_id"]] if found else None
        return {"i": i, "name": name, "typed": where, "out": out, "found": found, "first": first, "where": own, "score": score,
                "counts": first and not out and score is not None}

    @cached_property
    def show(self) -> bool:
        return any(self.teams_on.get(d) for d in self.dates[:self.days])

    @cached_property
    def show_weeks(self) -> bool:
        return any(self.teams_on.get(d) for d in self.dates)

    def plays_on(self, r: dict, d: int) -> bool:
        return r["team_id"] in self.teams_on.get(self.dates[d], ())

    # The lineups. Players with a game and a score of 0 or more can play; of two equal ones the upper row goes first.
    def ready(self, d: int, without: int | None = None) -> list[tuple[int, str, int]]:
        return [(round(r["score"] * 1e6) * UNIT + 100 - r["i"], r["where"], r["i"]) for r in self.mine
                if r["i"] != without and r["score"] >= 0 and self.plays_on(r["found"], d)]

    def best(self, d: int, without: int | None = None) -> int:
        totals, full, _ = fill_slots([p[:2] for p in self.ready(d, without)], self.slots)
        return totals[full]

    @cached_property
    def lineups(self) -> list[dict]:
        """For each of the 28 days: who has a game, who plays, and the points lost without each player."""
        found = []
        for d in range(28):
            games = {r["i"] for r in self.mine if self.plays_on(r["found"], d)}
            whole = self.best(d)
            without = {i: self.best(d, i) for _, _, i in self.ready(d)}
            found.append({"games": games, "plays": {i for i, total in without.items() if total != whole},
                          "lost": {i: points(whole) - points(total) for i, total in without.items()}})
        return found

    def lost(self, i: int) -> float:
        return sum(day["lost"].get(i, 0) for day in self.lineups)

    # Whom to drop
    @cached_property
    def drop(self) -> dict | None:
        name = str(self.cell("DropPick", "") or "").strip().lower()
        return next((r for r in self.rows if r["first"] and r["name"].lower() == name), None)

    def average(self, table: str, **where) -> float | None:
        row = next((r for r in self.tables[table] if all(r[k] == v for k, v in where.items())), None)
        return row and sum(self.values[k] * (row[k] / row["games"] if k in ("dd", "td") else row[f"{k}_pg"]) for k in STATS)

    def efficiency(self, player_id) -> float | None:
        row = next((r for r in self.tables["PlayerForm"] if r["split"] == "SEASON" and int(r["player_id"]) == int(player_id) and r["season"] == self.season), None)
        return row and row["eff_pg"]

    @cached_property
    def drops(self) -> list[dict]:
        regular = [r for r in self.pool if r["mix_min"] is not None and r["mix_min"] >= 20]
        found = []
        for r in self.mine if self.show_weeks else []:
            pid, position = r["found"]["player_id"], r["where"][:1]
            same, everyone = ([self.scores[x["player_id"]] for x in regular if not p or x["position"] == p] for p in (position or "-", ""))
            games, plays = (sum(r["i"] in day[k] for day in self.lineups) for k in ("games", "plays"))
            line = {"name": r["found"]["player"], "i": r["i"], "lost": self.lost(r["i"]), "score": r["score"], "missed": r["found"]["missed"],
                    "season": self.average("PlayerForm", player_id=pid, split="SEASON", season=self.season),
                    "last10": self.average("PlayerForm", player_id=pid, split="LAST10", season=self.season),
                    "before": self.average("PlayerSeasons", player_id=pid, season=self.season - 1, season_type="REG", is_total=1),
                    "position": r["score"] - sum(same) / len(same) if same else None, "league": r["score"] - sum(everyone) / len(everyone) if everyone else None}
            line["eff"] = self.efficiency(pid)
            line["why"] = self.why(line, r, games, games - plays, position)
            found.append(line)
        return sorted(found, key=lambda x: (rounded(x["lost"], 6), x["score"], -x["i"]))

    @staticmethod
    def why(line: dict, r: dict, games: int, sits: int, position: str) -> str:
        reasons = []
        if r["found"]["team_id"] is None:
            reasons.append("On no NBA team")
        if line["missed"] is not None and line["missed"] >= 3:
            reasons.append(f"Missed {line['missed']} in a row")
        if sits >= 2 and sits * 5 >= games:
            reasons.append(f"Sits {sits} of {games} games")
        if None not in (line["season"], line["last10"]) and rounded(line["season"] - line["last10"]) >= 3:
            reasons.append(f"Last 10 down {rounded(line['season'] - line['last10']):.0f}")
        if line["position"] is not None and rounded(line["position"]) <= -3:
            reasons.append(f"{-rounded(line['position']):.0f} below the average {NAMES[position]}")
        return ". ".join(reasons[:2]) or (f"Plays {games - sits} of {games} games" if games else "No games in the 4 weeks")

    # Whom to add
    @cached_property
    def rooms(self) -> list[dict]:
        """Per day and position: the lineup's total, and the best total when one slot that the newcomer may take is given up."""
        found = []
        for d in range(28):
            ready, day = [p[:2] for p in self.ready(d, self.drop and self.drop["i"])], {}
            for where in ("G", "F", "C", ""):
                totals, full, steps = fill_slots(ready, self.slots, where)
                left = [totals[full - steps[p]] for p in range(4) if steps[p] and (p == 3 or "GFC"[p] == where)]
                day[where] = totals[full], max(left, default=None)
            found.append(day)
        return found

    def adds_on(self, r: dict, d: int) -> tuple[str, float]:
        """What a new player does on a day: "+" fills an empty slot, "P" plays instead of another, "S" sits, "" has no game."""
        if not self.plays_on(r, d):
            return "", 0
        whole, left = self.rooms[d][r["position"] or ""]
        if left is None:
            return "S", 0
        given_up = points(whole) - points(left)
        # Nobody makes room when the lineup keeps its points and all its players
        if whole == left:
            return "+", self.scores[r["player_id"]]
        gain = self.scores[r["player_id"]] - given_up
        return ("P", gain) if gain > 1e-9 else ("S", 0)

    def wanted(self, r: dict) -> bool:
        most, score = self.cell("AddMost", ""), self.scores[r["player_id"]]
        gone = {str(self.cell(f"B{57 + i}", "") or "").strip().lower() for i in range(150)} | {x["name"].lower() for x in self.rows}
        return (score is not None and score > 0 and not (isinstance(most, (int, float)) and score > most) and r["player"].lower() not in gone
                and self.cell("AddPosition", "All") in ("All", r["position"]) and (self.cell("AddLong", "No") == "Yes" or (r["missed"] or 0) < 5))

    @cached_property
    def adds(self) -> list[dict]:
        found = []
        for r in self.pool if self.show else []:
            if not self.wanted(r):
                continue
            marks = [self.adds_on(r, d) for d in range(28)]
            added = sum(gain for _, gain in marks[:self.days])
            if rounded(added, 3) > 0:
                found.append({"name": r["player"], "id": int(r["player_id"]), "where": r["position"], "team": r["team"], "added": added, "missed": r["missed"],
                              "gain": sum(gain for _, gain in marks) - (self.lost(self.drop["i"]) if self.drop else 0), "score": self.scores[r["player_id"]],
                              "days": [m for m, _ in marks[:self.days]]})
        return sorted(found, key=lambda x: (-rounded(x["added"], 3) - rounded(x["score"], 3) / 1e6, x["id"]))[:15]
