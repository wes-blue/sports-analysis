"""What ``Player Milestones`` must show, worked out from the games without its formulas: whole fractions instead of rounded averages, and the
safer step by trying every step from the top down. The main players of a team come from ``nba_props_team_oracle``."""

from __future__ import annotations

import math
from fractions import Fraction

from nba_props_team_oracle import COUNTED, TeamTruth
from nflpipe.export_xlsx import col_letter
from screens_oracle import NAMES

MAIN = {"QB": 1, "RB": 2, "WR": 4, "TE": 2, "K": 1}
PLACES = [(p, n) for p, count in MAIN.items() for n in range(count)]
BY = ["This season", "Last 3 games", "Last 5 games", "Last 7 games", "Against opponent"]
BACK = {"This season only": 1, "Last 2 seasons": 2, "Last 3 seasons": 3, "Last 5 seasons": 5, "All seasons": 99}
# name, what is counted, positions, steps ("5 or 10": by his averages), how many steps
GROUPS = [
    ("Passing yards", lambda g: g["passing_yards"], ["QB"], "10", 10), ("Passing touchdowns", lambda g: g["passing_tds"], ["QB"], "1", 5), ("Completions", lambda g: g["completions"], ["QB"], "1", 10),
    ("Passing attempts", lambda g: g["attempts"], ["QB"], "1", 10), ("Interceptions thrown", lambda g: g["passing_interceptions"], ["QB"], "1", 5),
    ("Passing + rushing yards", lambda g: g["passing_yards"] + g["rushing_yards"], ["QB"], "10", 10), ("Rushing yards", lambda g: g["rushing_yards"], ["QB", "RB"], "5 or 10", 10),
    ("Rushing attempts", lambda g: g["carries"], ["QB", "RB"], "1", 10), ("Rushing + receiving yards", lambda g: g["rushing_yards"] + g["receiving_yards"], ["RB"], "5 or 10", 10),
    ("Receiving yards", lambda g: g["receiving_yards"], ["RB", "WR", "TE"], "5 or 10", 10), ("Receptions", lambda g: g["receptions"], ["RB", "WR", "TE"], "1", 10),
    ("Touchdowns scored", lambda g: g["rushing_tds"] + g["receiving_tds"], ["QB", "RB", "WR", "TE"], "1", 5), ("Field goals made", lambda g: g["fg_made"], ["K"], "1", 5),
    ("Kicking points", lambda g: 3 * g["fg_made"] + g["pat_made"], ["K"], "1", 10)]
TOP = 10                                                 # the first row of the players and of the pick list
ROWS = []                                                # (row on the tab, group, place among the 20)
_r = 21
for _g, (_, _, _positions, _, _) in enumerate(GROUPS):
    _own = [s for s in range(20) if PLACES[s % 10][0] in _positions]
    ROWS += [(_r + 2 + i, _g, s) for i, s in enumerate(_own)]
    _r += 2 + len(_own)


def numbers(values: list[int], averages: list[Fraction], average: Fraction | None, steps: str, shown: int) -> dict:
    """The steps of one row. ``values``: the games that count; ``average``: theirs; ``averages``: all that he has."""
    step = int(steps) if " " not in steps else 5 if max(averages) < 40 else 10
    reached = lambda k: sum(v >= k * step for v in values)
    green = next((k for k in range(1000, 0, -1) if values and k * step <= average), 0)
    safe = next((k for k in range(max(green, 1), 0, -1) if values and Fraction(reached(k), len(values)) >= Fraction(6, 10) and not (green and reached(k) <= reached(green))), 0)
    first = 1 if shown < 10 else max(1, math.floor((min(averages) + max(averages)) / 2 / step) - 4)
    if green:
        while first + shown - 1 < green + 1:             # green, and one step above it
            first += 1
        first = min(first, green)
        if safe and green + 1 - safe < shown:
            first = min(first, safe)
    elif safe:
        first = 1
    return {"step": step, "green": green, "safe": safe, "first": first, "reached": reached}


class Milestones(TeamTruth):
    def order(self, team: str | None, position: str) -> list[str]:
        """All players of the team that the rule knows at the position, the one with the most chances first."""
        if team is None:
            return []
        weeks = self.played(team)
        since = weeks[3] if len(weeks) > 3 else 0
        chances = lambda name: sum(g[c] for g in self.players[name] for c in COUNTED[position] if g["season"] == self.season and g["team"] == team and g["week"] >= since)
        return sorted((n for n in self.may(team) if self.players[n][0]["position"] == position), key=lambda n: (-chances(n), self.places[n]))

    def listed(self) -> list[dict]:
        return [u for u in self.coming if u["week_no"] <= 2]

    def men(self, teams, swaps: dict[int, str]):
        """The 20 main players, the 20 that count, and for each swap why it does not count (0: it does)."""
        main, now, why = [], [], {}
        for s in range(20):
            (position, n), team = PLACES[s % 10], teams[s // 10]
            may = self.order(team, position)
            main.append(may[n] if n < len(may) else None)
            now.append(main[-1])
            typed = swaps.get(s + 1)
            if typed in (None, ""):
                continue
            wish = next((m for m in may if m.lower() == str(typed).lower()), None)
            others = may[:MAIN[position]] + [now[x] for x in range(s - n, s) if why.get(x) == 0]
            why[s] = 1 if wish is None else 2 if wish in others else 0
            if not why[s]:
                now[s] = wish
        return main, now, why

    def averages(self, name: str, count, rival: str | None, back: int):
        """The five averages, and the games of each. Every statistic here is a whole number."""
        def whole(g) -> int:
            assert count(g) == int(count(g)), g
            return int(count(g))
        games = self.players[name]
        chosen = [[g for g in games if g["season"] == self.season], games[:3], games[:5], games[:7], [g for g in games if g["opponent"] == rival and g["season"] > self.season - back]]
        return [Fraction(sum(map(whole, c)), len(c)) if c else None for c in chosen], [[whole(g) for g in c] for c in chosen]

    def tab(self, game=None, by="Last 5 games", vs="Last 5 seasons", swaps: dict[int, str] = {}, own: dict[int, str] = {}) -> dict[str, object]:
        """Every cell with a formula. ``swaps``: 1 to 20; ``own``: 1 to 82, the box "Highlight by" of a row."""
        out: dict[str, object] = {}
        listed = self.listed()
        u = (listed[0] if game in (None, "") else next((x for x in listed if x["game"].lower() == str(game).lower()), None)) if listed else None
        teams = (u["away"], u["home"]) if u else (None, None)
        by = by if by in BY else "Last 5 games"
        back = BACK.get(vs, 5)
        main, now, why = self.men(teams, swaps)
        mine = {r: x for r, x in own.items() if x in BY}
        out["P3"] = "" if not mine else "1 row has its own choice" if len(mine) == 1 else f"{len(mine)} rows have their own choice"
        out["B4"] = self.says(u, listed, teams, swaps, why)
        neutral = bool(u and u["neutral"])
        out["B7"] = "" if not u else (f"{u['away']} {'v' if neutral else 'at'} {u['home']}, {u['kickoff']}" + (" ET" if u["gametime"] else "") + (", neutral site" if neutral else "")
                                      + ("  (the next game)" if game in (None, "") else ""))
        for b, columns in enumerate((("B", "C", "H"), ("I", "K", "O"))):
            t = teams[b]
            out[f"{columns[0]}8"] = f"{t} {NAMES[t]}  ({('away', 'home')[b]})" if t else ("Away team", "Home team")[b]
            for i in range(10):
                s, r = 10 * b + i, TOP + i
                out[f"{columns[0]}{r}"] = "" if t is None else main[s] or "none in the last 3 games"
                out[f"{columns[2]}{r}"] = "" if t is None or s not in why else "✗ no" if why[s] else "✓ yes"
        picks = []
        for n, (r, g, s) in enumerate(ROWS, 1):
            title, count, _, steps, shown = GROUPS[g]
            name, team, rival = now[s], teams[s // 10], teams[1 - s // 10]
            which = BY.index(mine.get(n, by))
            step_cells = [f"{col_letter(10 + j)}{r}" for j in range(shown)]
            if name is None:
                out |= {f"{c}{r}": "" for c in "BCDEFGH"} | dict.fromkeys(step_cells, "") | {f"AB{r}": 0, f"AC{r}": which + 1, f"AD{r}": 0, f"AE{r}": 0} | {f"A{c}{r}": 0 for c in "FGHIJ"}
                continue
            average, values = self.averages(name, count, rival, back)
            v = values[which]
            x = numbers(v, [a for a in average if a is not None], average[which], steps, shown)
            out |= {f"B{r}": name, f"C{r}": team} | {f"{c}{r}": float(a) if a is not None else "–" if c == "H" else "" for c, a in zip("DEFGH", average)}
            for j, ref in enumerate(step_cells):
                k = x["first"] + j
                out[ref] = f"{k * x['step']}+" + (f"  {x['reached'](k)}/{len(v)}" if v else "")
            place = lambda k: k - x["first"] + 1 if k >= x["first"] and k else 0
            out |= {f"AB{r}": 1, f"AC{r}": which + 1, f"AD{r}": place(x["green"]), f"AE{r}": place(x["safe"])} | {f"A{c}{r}": len(w) for c, w in zip("FGHIJ", values)}
            words = lambda k: ("–", "–") if not v else ("none", "–") if not k else (f"{k * x['step']}+", f"{x['reached'](k)} of {len(v)}")
            same = x["green"] and not x["safe"] and Fraction(x["reached"](x["green"]), len(v)) >= Fraction(6, 10)
            picks.append((name, team, title, *words(x["green"]), *(("same", words(x["green"])[1]) if same else words(x["safe"])), s))
        for k in range(82):
            r, line = TOP + k, picks[k] if k < len(picks) else ("",) * 7 + (99,)
            out |= {f"{c}{r}": v for c, v in zip(("U", "V", "W", "X", "Y", "Z", "AA"), line)}
            out[f"AK{r}"] = 1 + k % 2 if line[7] < 10 else 0
            out[f"AL{r}"] = int(k < len(picks) and (k + 1 == len(picks) or picks[k + 1][2] != line[2]))
        return out

    def says(self, u, listed, teams, swaps, why) -> str:
        if not self.season:
            return "No data yet. Click Data > Refresh All."
        if not listed:
            return "No coming games in this copy."
        if u is None:
            return "This game is not in the list any more. Pick another one, or clear the box for the next game."
        text = "The date of this game has passed. The result is not in this copy.  " if u["gameday"] and u["gameday"] < self.today else ""
        if self.coming[0]["season"] > self.season:
            text += f"Before week 1 of {self.coming[0]['season']}: players and numbers are those of {self.season}.  "
        elif min(len(self.played(t)) for t in teams) < 7:
            text += f"Early in the season: Last 3, 5 and 7 can also count games of {self.season - 1}.  "
        bad = [s for s in sorted(why) if why[s]]
        if bad:
            s = bad[0]
            reason = "a main player already, or chosen above" if why[s] == 2 else f"not a {PLACES[s % 10][0]} of {teams[s // 10]} who played lately"
            more = len(bad) - 1
            text += f"Swap for {swaps[s + 1]} does not count: {reason}." + ("" if not more else "  One more does not count." if more == 1 else f"  {more} more do not count.")
        return text
