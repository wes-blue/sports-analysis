"""What ``Props Team`` must show, worked out from the games without its formulas. The meaning of each count is that of ``Props 12 Players``
(``nba_props_oracle.Truth``); the choice of the players is worked out here from the rows of PlayerGames."""

from __future__ import annotations

import math
from datetime import date

from nba_props_oracle import Truth
from screens_oracle import NAMES

MAIN = {"QB": 1, "RB": 2, "WR": 3, "TE": 1, "K": 1}
ROWS = {"QB": ["Passing yards", "Passing touchdowns", "Rushing yards"], "RB": ["Rushing yards", "Catches"], "WR": ["Receiving yards", "Catches"], "TE": ["Receiving yards", "Catches"], "K": ["Field goals made"]}
COUNTED = {"QB": ["attempts", "carries"], "RB": ["carries", "targets"], "WR": ["carries", "targets"], "TE": ["carries", "targets"], "K": ["fg_made", "fg_missed", "pat_made"]}
FIRST = (9, 34)                                          # the first row of each block
WEIGHTS = (11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71)
OTHER = "Your lines are for another team, week or list of players and do not count. Clear them, type new ones, then pick the new text on the left."


class TeamTruth(Truth):
    def __init__(self, data: dict[str, list[list]], columns: dict[str, list[str]], today: date) -> None:
        super().__init__(data, columns, today)
        self.places = {n: i for i, n in enumerate(sorted(self.players, key=lambda n: (self.players[n][0]["player"].upper(), n)), 1)}

    def played(self, team: str) -> list[int]:
        """The weeks of the season in which it has statistics, the newest first."""
        return sorted((g["week"] for g in self.team_games[team] if g["season"] == self.season and g["fp_off"] is not None), reverse=True)

    def may(self, team: str) -> list[str]:
        """Players whose latest game was for the team, in one of its last three this season."""
        weeks = self.played(team)
        since = weeks[2] if len(weeks) > 2 else 0
        return [n for n, g in self.players.items() if g[0]["team"] == team and g[0]["season"] == self.season and g[0]["week"] >= since and g[0]["position"] in MAIN]

    def chosen(self, team: str | None) -> list[tuple[str, str | None]]:
        if team is None:
            return [(p, None) for p, n in MAIN.items() for _ in range(n)]
        weeks = self.played(team)
        since = weeks[3] if len(weeks) > 3 else 0
        out = []
        for position, n in MAIN.items():
            order = []
            for name in self.may(team):
                games = self.players[name]
                if games[0]["position"] == position:
                    chances = sum(g[c] for g in games for c in COUNTED[position] if g["season"] == self.season and g["team"] == team and g["week"] >= since)
                    order.append((-chances, self.places[name], name))
            names = [x[2] for x in sorted(order)[:n]]
            out += [(position, name) for name in names + [None] * (n - len(names))]
        return out

    def game(self, team: str | None):
        return next((u for u in self.coming if team in (u["home"], u["away"])), None) if team else None

    def tag(self, team: str | None) -> str:
        if team is None:
            return "Choose a team first"
        u = self.game(team)
        rival = None if u is None else u["away"] if u["home"] == team else u["home"]
        number = sum(self.places.get(name, 0) * w for (_, name), w in zip(self.chosen(team) + self.chosen(rival), WEIGHTS, strict=True)) % 8999 + 1000
        return f"{team}, " + ("no next game" if u is None else f"week {u['week']}") + f" (list {number})"

    def tab(self, team="KC Chiefs", show="One team", lines: dict[int, object] = {}, pick=None) -> dict[str, object]:
        """Every cell with a formula. ``lines``: row (1 to 32): what is typed; ``pick``: the box "My lines are for"."""
        out: dict[str, object] = {}
        code = next((c for c, n in NAMES.items() if self.season and isinstance(team, str) and f"{c} {n}".lower() == team.lower()), None)
        both, u = show.lower() == "both teams", self.game(code)
        rival = None if u is None else u["away"] if u["home"] == code else u["home"]
        ok = code is not None and isinstance(pick, str) and pick.lower() == self.tag(code).lower()
        # The lines above the table
        if code and u is None:
            out["E3"] = "No coming game in this copy."
        elif code:
            neutral = u["neutral"] == 1
            off = [g for g in self.coming if g["week_no"] == 1]
            week = off[0]["week"]
            free = u["week_no"] != 1 and off[0]["season_type"] == "REG" and not any(g["season"] == self.coming[0]["season"] and g["week"] == week for g in self.team_games[code])
            out["E3"] = (f"Next game: {u['away']} {'v' if neutral else 'at'} {u['home']}, {u['kickoff']}" + (" ET" if u["gametime"] else "") + (", neutral site" if neutral else "")
                         + (f".  No game in week {week}" if free else "") + ("" if both else f".  Pick Both teams to see {rival} {NAMES[rival]} too."))
        n = len(self.played(code)) if code else 0
        out["E4"] = ("No data yet. Click Data > Refresh All." if not self.season else "Choose a team." if not team else "Team not in the list." if not code
                     else "The date of this game has passed. The result is not in this copy." if u and u["gameday"] and u["gameday"] < self.today
                     else f"Before week 1 of {self.coming[0]['season']}: players and numbers are those of {self.season}." if self.coming and self.coming[0]["season"] > self.season
                     else f"Only {n} game{'' if n == 1 else 's'} this season: averages say little yet. Last 5 also counts games of {self.season - 1}." if n < 5 else "")
        seen = [v for r, v in lines.items() if v not in (None, "") and (both or r <= 16)]
        good = lambda v: isinstance(v, (int, float)) and v >= 0
        out["G5"] = "" if not code or not seen else f'Your lines do not count yet: pick "{self.tag(code)}" on the left.' if not pick else OTHER if not ok else "Your lines count." if all(map(good, seen)) else "A line is not a number from 0 up: type it again."
        for b, (mine, other) in enumerate(((code, rival), (rival, code if rival else None))):
            top = FIRST[b]
            place = None if u is None else "Neutral" if u["neutral"] == 1 else "Home" if u["home"] == mine else "Away"
            out |= {f"B{top - 2}": f"{mine} {NAMES[mine]}" if mine else "", f"M{top - 2}": f"Against {other or 'opponent'}", f"O{top - 2}": f"{other or 'opponent'} allows", f"K{top - 1}": {"Home": "At home", None: "–"}.get(place, place)}
            shown = mine if both or not b else None
            r = top
            for position, name in self.chosen(shown):
                for j, stat in enumerate(ROWS[position]):
                    self._row(out, r, name if j == 0 else "", name, position, stat, shown, other, place, lines.get(r - top + 1 + 16 * b), ok)
                    r += 1
        return out

    def _row(self, out: dict, r: int, title, name, position: str, stat: str, team, rival, place, typed, ok: bool) -> None:
        if title is None and team:
            out[f"C{r}"] = "none in the last 3 games"
        there = typed not in (None, "")
        if there:
            out[f"U{r}"] = 0
        out |= {f"{c}{r}": 0 for c in "QRST"}
        if name is None:
            return
        w = self.line(name, stat, 0)
        now = [g for g in w["games"] if g["season"] == self.season]
        average = self.mean(now, w)
        counts = there and ok and isinstance(typed, (int, float)) and typed >= 0
        w["number"] = typed if counts else max(0, math.floor(round(average, 9))) + 0.5
        five, met = w["games"][:5], [g for g in w["games"] if g["opponent"] == rival] if rival else []
        here = [g for g in now if g["venue"] == place]
        if title:
            out[f"C{r}"] = name + (f"  (missed {w['missed']})" if w["missed"] else "")
        hits = self.hits(now, w)
        sign = "" if not counts or len(now) < 8 else "✓ " if 10 * hits >= 6 * len(now) else "✗ " if 10 * hits <= 4 * len(now) else ""
        out |= {f"E{r}": max(0, math.floor(round(average, 9))) + 0.5, f"G{r}": f"{sign}{hits} of {len(now)}", f"H{r}": f"{self.hits(five, w)} of {len(five)}", f"I{r}": average, f"J{r}": self.mean(five, w),
                f"L{r}": sum(g[c] for g in five for c in COUNTED[position][:2]) / len(five), f"Q{r}": len(now), f"R{r}": len(five), f"S{r}": len(here), f"T{r}": len(met)}
        if there:
            out[f"U{r}"] = int(counts)
        if rival:
            out |= {f"K{r}": self.mean(here, w) if here else "–", f"M{r}": self.mean(met, w) if met else "–", f"N{r}": f"{self.hits(met, w)} of {len(met)}" if met else "never met"}
            gives = self.allows(rival, position, stat)
            if gives:
                out |= {f"O{r}": gives[0], f"P{r}": gives[1]}
