"""What ``Trend Charts`` must show, worked out from the tables without its formulas."""

from __future__ import annotations

import math
from datetime import date

from screens_oracle import NAMES

FEW, SHOWN, NO_DATA = 5, 50, "No data yet. Click Data > Refresh All."
COLUMNS = "DEFGHIJKLM"
ORDER = ["QB", "RB", "WR", "TE", "K", "DST"]
GROUPS = {"QB": "quarterbacks", "RB": "running backs", "WR": "wide receivers", "TE": "tight ends", "K": "kickers", "DST": "D/STs"}
plain = lambda *c, w=1: (lambda g: w * g[c[0]] + sum(g[x] for x in c[1:]), None)
share = lambda a, *d, by=1: (lambda g: by * g[a], lambda g: sum(g[x] for x in d))
PLAYER = {
    "Fantasy points": plain("fantasy_points"), "Passing yards": plain("passing_yards"), "Passing touchdowns": plain("passing_tds"), "Interceptions thrown": plain("passing_interceptions"),
    "Completions": plain("completions"), "Pass attempts": plain("attempts"), "Completed passes %": share("completions", "attempts", by=100), "Yards per pass": share("passing_yards", "attempts"),
    "Rushing yards": plain("rushing_yards"), "Rushing touchdowns": plain("rushing_tds"), "Carries": plain("carries"), "Yards per carry": share("rushing_yards", "carries"),
    "Receiving yards": plain("receiving_yards"), "Receiving touchdowns": plain("receiving_tds"), "Catches": plain("receptions"), "Targets": plain("targets"), "Catch %": share("receptions", "targets", by=100),
    "Yards per catch": share("receiving_yards", "receptions"), "Yards per target": share("receiving_yards", "targets"), "Passing + rushing yards": plain("passing_yards", "rushing_yards"),
    "Passing + rushing TDs": plain("passing_tds", "rushing_tds"), "Rushing + receiving yards": plain("rushing_yards", "receiving_yards"), "Rushing + receiving TDs": plain("rushing_tds", "receiving_tds"),
    "Touches": plain("carries", "receptions"), "Fumbles lost": plain("fumbles_lost_total"), "Field goals made": plain("fg_made"), "Field goals missed": plain("fg_missed"),
    "Field goal %": share("fg_made", "fg_made", "fg_missed", by=100), "Extra points made": plain("pat_made"), "Extra points missed": plain("pat_missed"), "Points kicked": plain("fg_made", "pat_made", w=3),
    "Sacks": plain("dst_sacks"), "Interceptions": plain("dst_interceptions"), "Fumbles recovered": plain("dst_fumble_recoveries"), "Takeaways": plain("dst_interceptions", "dst_fumble_recoveries"),
    "Yards allowed": plain("dst_yards_allowed"), "Points allowed": plain("dst_points_allowed")}
SCORE = {"Points": "points_for", "Points allowed": "points_against", "Margin": "margin", "Total points of both": "total_points", "Fantasy points": "fp_off", "Fantasy points, QB": "fp_qb", "Fantasy points, RB": "fp_rb",
         "Fantasy points, WR": "fp_wr", "Fantasy points, TE": "fp_te", "Fantasy points, K": "fp_k", "Fantasy points, D/ST": "fp_dst"}
UNIT = ("Sacks", "Interceptions", "Fumbles recovered", "Takeaways", "Yards allowed")
OTHER_UNIT = {"Total yards": "Yards allowed", "Turnovers": "Takeaways", "Sacks taken": "Sacks"}
TOGETHER = ("Passing yards", "Passing touchdowns", "Interceptions thrown", "Completions", "Pass attempts", "Completed passes %", "Yards per pass", "Rushing yards", "Rushing touchdowns", "Carries", "Yards per carry")
AGAINST = ("Passing yards", "Passing touchdowns", "Yards per pass", "Rushing yards", "Rushing touchdowns", "Yards per carry")
COUNTS = ("Games played", "Wins", "Losses")
TEAM = [*SCORE, "Wins", "Losses", *UNIT, *OTHER_UNIT, *TOGETHER, *(x + " allowed" for x in AGAINST), "Games played"]


class Trends:
    def __init__(self, data: dict[str, list[list]], columns: dict[str, list[str]], today: date) -> None:
        rows = {t: [dict(zip(columns[t], r)) for r in data[t]] for t in ("PlayerGames", "TeamGames", "PlayerSeasons", "About")}
        self.season = rows["About"][0]["data_season"] if rows["About"] else 0
        self.score = {(g["team"], g["season"], g["week"]): g for g in rows["TeamGames"]}
        self.first = min((g["season"] for g in rows["TeamGames"]), default=0)
        self.regulars = rows["PlayerSeasons"]
        self.unit, self.together, self.by_type = {}, {}, {}
        by_id: dict[str, list[dict]] = {}
        for p in rows["PlayerGames"]:
            by_id.setdefault(p["player_id"], []).append(p)
            for side in ("team", "opponent"):
                self.together.setdefault((side, p[side], p["season"], p["season_type"]), []).append(p)
            self.by_type.setdefault((p["season"], p["season_type"]), []).append(p)
            if p["position"] == "DST":
                self.unit[p["team"], p["season"], p["week"]] = p
        names: dict[str, list[list[dict]]] = {}
        for games in by_id.values():
            names.setdefault(games[0]["player"], []).append(games)
        self.players = {n + (f" ({g[0]['position']})" if len(all_) > 1 else ""): g for n, all_ in names.items() for g in all_}
        self.teams = {f"{t} {n}": t for t, n in NAMES.items()}

    # -- one game as (what to add up, what to divide by); None: not known or never
    def in_game(self, stat: str, teams: bool, key: tuple, g: dict) -> tuple[float, float] | None:
        """``key``: team, season, week. ``g``: the row of the player, for a team that of its score."""
        if stat == "Games played":
            return 1, 1
        if not teams:
            top, bottom = PLAYER[stat]
            return top(g), bottom(g) if bottom else 1
        if stat in ("Wins", "Losses"):
            return int(g["result"] == stat[0]), 1
        if stat in SCORE:
            return None if g[SCORE[stat]] is None else (g[SCORE[stat]], 1)
        if stat in UNIT or stat in OTHER_UNIT:
            row = self.unit.get(key if stat in UNIT else (g["opponent"], *key[1:]))
            return None if row is None else (PLAYER[OTHER_UNIT.get(stat, stat)][0](row), 1)
        return None                                      # what the players of a team did is known only for a whole season

    @staticmethod
    def percent(stat: str) -> bool:
        return stat.endswith("%")

    @staticmethod
    def ratio(stat: str) -> bool:
        return stat.removesuffix(" allowed") in PLAYER and PLAYER[stat.removesuffix(" allowed")][1] is not None

    def together_value(self, stat: str, team: str, season: int, kind: str, total: bool, games: int) -> float | None:
        side, name = ("opponent", stat.removesuffix(" allowed")) if stat.endswith(" allowed") else ("team", stat)
        rows = [p for p in self.together.get((side, team, season, kind), ()) if p["position"] != "DST"]
        top, bottom = PLAYER[name]
        if not games:
            return None
        if bottom:
            below = sum(map(bottom, rows))
            return sum(map(top, rows)) / below if below else None
        return sum(map(top, rows)) / (1 if total else games)

    def reference(self, stat: str, teams: bool, season: int, kind: str, position: str | None, total: bool) -> float | None:
        """``position`` None: all of them."""
        try:
            if teams:
                rows = [g for g in self.score.values() if g["season"] == season and g["season_type"] == kind]
                playing = len({g["team"] for g in rows})
                if stat == "Games played":
                    return len(rows) / playing
                if stat in SCORE:
                    known = [g[SCORE[stat]] for g in rows if g[SCORE[stat]] is not None]
                    return sum(known) / (playing if total else len(known))
                units = [u for (t, s, w), u in self.unit.items() if s == season and u["season_type"] == kind]
                if stat in UNIT or stat in OTHER_UNIT:
                    return sum(PLAYER[OTHER_UNIT.get(stat, stat)][0](u) for u in units) / (playing if total else len(units))
                top, bottom = PLAYER[stat.removesuffix(" allowed")]
                everyone = [p for p in self.by_type.get((season, kind), ()) if p["position"] != "DST"]
                return sum(map(top, everyone)) / (sum(map(bottom, everyone)) if bottom else playing if total else len(units))
            fits = lambda p: position in (None, p["position"])
            if kind == "REG" and stat not in ("Yards allowed", "Points allowed"):
                best = [s for s in self.regulars if s["season"] == season and s["rank_at_position"] <= 32 and fits(s)]
                games = sum(s["games"] for s in best)
                if stat == "Games played":
                    return games / len(best)
                top, bottom = PLAYER[stat]
                return sum(map(top, best)) / (sum(map(bottom, best)) if bottom else len(best) if total else games)
            if total or stat == "Games played":
                return None
            top, bottom = PLAYER[stat]
            rows = [p for p in self.by_type.get((season, kind), ()) if fits(p)]
            number = lambda f: sum(f(_filled(p)) for p in rows)
            return number(top) / (number(bottom) if bottom else len(rows))
        except ZeroDivisionError:
            return None

    def tab(self, kind="Players", stat="Fantasy points", stat2=None, per="Game", pick1="Josh Allen", pick2="Patrick Mahomes", pick3="Lamar Jackson", reference="None", games="Regular season",
            where="All", against="All", result="All", rolling=5, number=None, **limits) -> dict[str, object]:
        """Cell: value of every formula cell."""
        data, teams = bool(self.season), kind == "Teams"
        out: dict[str, object] = {}
        people = self.teams if teams else self.players
        found = [next((n for n in people if isinstance(p, str) and n.lower() == p.lower()), None) if data else None for p in (pick1, pick2, pick3)]
        known = TEAM if teams else [*PLAYER, "Games played"]
        one, two = (s if s in known else None for s in (stat, stat2))
        start, end = limits.get("from"), limits.get("to")
        season = lambda x: x if isinstance(x, int) and data and self.first <= x <= self.season else None
        low, high = season(start), season(end)
        ends = [x for x in (low, high) if x]
        latest = max(ends) if low and high else high or self.season
        earliest = min(ends) if low and high else low or 0
        years = list(range(max(latest - 9, self.first, earliest), latest + 1)) if data else []
        years += [None] * (10 - len(years))
        season_type = "POST" if games == "Playoffs" else "REG"
        spot = {"Home": "Home", "Away": "Away"}.get(where) if where in ("Home", "Away") else None if where in (None, "All") else "-"
        foe = None if against in (None, "All") else self.teams.get(against, "-")
        ending = {"Won": "W", "Lost": "L"}.get(result) if result in ("Won", "Lost") else None if result in (None, "All") else "-"
        filtered = any((spot, foe, ending))
        single = lambda s: s is not None and not (teams and (s in TOGETHER or s.endswith(" allowed") and s.removesuffix(" allowed") in AGAINST and s not in SCORE))
        total = lambda s: s in COUNTS or per == "Season" and not self.ratio(s)

        def fitting(name: str | None) -> list[tuple[tuple, dict, dict]]:
            """The games that count, newest first: (team, season, week), the score, the player's row or the score."""
            if name is None:
                return []
            if teams:
                rows = [(k, g, g) for k, g in self.score.items() if k[0] == people[name] and g["result"]]
            else:
                rows = [((p["team"], p["season"], p["week"]), self.score[p["team"], p["season"], p["week"]], _filled(p)) for p in people[name]]
            rows.sort(key=lambda x: (-x[0][1], -x[0][2]))
            return [x for x in rows if x[1]["season_type"] == season_type and spot in (None, x[1]["venue"]) and foe in (None, x[1]["opponent"]) and ending in (None, x[1]["result"])]
        mine = [fitting(n) for n in found]

        def value(s: str | None, rows: list, whole: bool) -> float | None:
            parts = [x for x in (self.in_game(s, teams, *(r[0], r[2])) for r in rows) if x is not None] if s else []
            if not parts:
                return None
            if whole:
                return sum(a for a, _ in parts)
            below = sum(b for _, b in parts)
            return sum(a for a, _ in parts) / below if below else None

        def in_season(k: int, s: str | None, year: int | None) -> float | None:
            rows = [r for r in mine[k] if r[0][1] == year]
            if not rows or s is None:
                return None
            if single(s):
                return value(s, rows, total(s))
            return None if filtered else self.together_value(s, people[found[k]], year, season_type, total(s), sum(r[0] in self.unit for r in rows))
        # The table
        position = people[found[0]][0]["position"] if found[0] and not teams else None
        no_line = reference in (None, "None")
        mean = [None] * 10
        by_position = reference == "Position average" and not teams
        average_works = not no_line and one and one not in ("Wins", "Losses") and not (by_position and not position)
        seasons_only = season_type == "REG" and one not in ("Yards allowed", "Points allowed") or teams
        if average_works and not seasons_only and total(one):
            average_works = False
        if average_works:
            mean = [self.reference(one, teams, y, season_type, position if by_position else None, total(one)) if y else None for y in years]
        for i, (a, y) in enumerate(zip(COLUMNS, years)):
            out[f"{a}22"] = out[f"{a}24"] = out[f"{a}25"] = out[f"{a}56"] = y or ""
            for k in range(3):
                out[f"{a}{26 + k}"] = in_season(k, one, y)
                out[f"{a}{31 + k}"] = sum(r[0][1] == y for r in mine[k]) if found[k] and y else ""
            out[f"{a}29"], out[f"{a}30"] = in_season(0, two, y), mean[i]
        for r, sign, name in [(26 + k, "●■▲"[k], p) for k, p in enumerate((pick1, pick2, pick3))]:
            out[f"B{r}"], out[f"C{r}"] = (sign, name) if found[r - 26] else ("", "")
            out[f"B{r + 5}"], out[f"C{r + 5}"] = (sign, "Games") if found[r - 26] else ("", "")
        out["B29"], out["C29"] = ("– –", stat2) if two else ("", "no second statistic")
        line = "" if not average_works else "NFL average" if not by_position else f"Average of {GROUPS[position]}"
        out["B30"], out["C30"] = ("· · ·", line) if line else ("", "no reference line")
        unit = lambda s: "" if s in COUNTS or self.ratio(s) else ", total of the season" if total(s) else " per game"
        out["B34"] = "Grey and slanted: fewer than 5 games.  " + ("" if latest < self.season else "The newest season counts the games played so far.  ") + (
            f"Dashed line, right-hand axis: {stat2}{unit(two)}, {pick1}." if two and found[0] else "")
        who = GROUPS.get(position) if by_position else None
        out["B35"] = ("" if no_line or not one else "There is no NFL average of wins and losses." if one in ("Wins", "Losses") else
                      "Dotted line: all teams together, from all their games." + (" Teams have no position." if reference == "Position average" else "") if teams else
                      ("There is no average of a total for these games." if total(one) else "The position of the first player is not known.") if not average_works else
                      f"Dotted line: the 32 {who or 'players at each position'} with the most fantasy points that season, together, from all their games." if seasons_only else
                      f"Dotted line: every game of all {who or 'players'}, with the same weight.")
        # The games
        words = [x for x in (where.lower() if spot not in (None, "-") else "", f"against {foe}" if foe not in (None, "-") else "", result.lower() if ending not in (None, "-") else "") if x]
        tail = ": " + ", ".join(words) if filtered else ""
        chosen = [r for r in mine[0] if r[0][1] in years] if one and single(one) and one not in COUNTS else []
        chosen = [r for r in chosen if self.in_game(one, teams, r[0], r[2]) is not None]
        shown = chosen[:SHOWN]
        n = len(shown)
        text = "Game by game"
        if data:
            text = ("Game by game: pick a first name." if not found[0] else f"{pick1}, game by game: " + (
                "pick a statistic." if not one else f"{stat} has no value for a single game. Pick another statistic." if one in COUNTS else
                f"single games of a team do not have {stat.lower()}. Pick another statistic." if not single(one) else "no game fits." if not n else
                f"{stat.lower()}, latest {'' if n == 1 else n}{' playoff' if season_type == 'POST' else ' regular-season'} game{'' if n == 1 else 's'}{tail}"))
        out["B37"] = text
        dots = [value(one, [r], False) for r in shown]
        roll = rolling if rolling in (3, 5, 10) else 0
        limit = number * (100 if one and self.percent(one) and abs(number) <= 1 else 1) if isinstance(number, (int, float)) else None
        out["G38"] = "●  One game" if n else ""
        out["H38"] = ("" if rolling is None else "Pick 3, 5 or 10 games." if not roll else "" if not n else f"Fewer than {roll} games fit." if roll > len(chosen) else f"▬  Average of {roll} games")
        out["J38"] = "· · ·  Average of the season" if n else ""
        real = [d for d in dots if d is not None]
        text = f"{limit:.10g}" if limit is not None else ""
        out["L38"] = (("– –  Type a number to compare" if n else "") if number is None else "Type your number as a number." if limit is None else
                      f"– –  {text} reached in {sum(round(d, 9) >= limit for d in real)} of {len(real)} games" if real else "")
        for c, a in enumerate(COLUMNS):
            from_left = max(0, math.ceil(round(c * n / 10 - 0.5, 9)))            # games whose middle stands before the line
            there = from_left < n and (from_left + 0.5) / n < (c + 1) / 10 - 1e-9
            out[f"{a}53"] = (shown[n - 1 - from_left][1]["gameday"] - date(1899, 12, 30)).days if there else ""
        out["B54"] = ("The newest game is on the right. A date is that of the first game after its line.  " + (
            f"The rolling average is that of a game and the {roll - 1} before it that fit.  " if roll and roll <= len(chosen) else "") + ("A game without an attempt has no dot." if self.ratio(one) else "") if n else "")
        # The months
        out["B56"] = f"{pick1} by month" if found[0] else "Month by month"
        for m, month in enumerate((9, 10, 11, 12, 1, 2)):
            for a, y in zip(COLUMNS, years):
                rows = [r for r in mine[0] if r[0][1] == y and r[1]["gameday"].month == month]
                out[f"{a}{57 + m}"] = value(one, rows, total(one)) if one and single(one) else None
        out["B63"] = ("Single games of a team do not have this statistic, so there are no months." if one and not single(one) else
                      "Darker is higher.  A month has only 3 to 5 games, so one big game moves it a lot.  Totals count that month only.")
        # What is wrong
        wrong = ""
        if kind not in ("Players", "Teams"):
            wrong += "Compare players or teams: pick one of the two. "
        kinds = str(kind or "").lower()
        wrong += "" if one else f"Pick a statistic for {kinds}. "
        wrong += f"Pick a second statistic for {kinds}. " if stat2 and not two else ""
        wrong += "Pick a name. " if not any((pick1, pick2, pick3)) else ""
        missing = [str(p) for p, f in zip((pick1, pick2, pick3), found) if p and not f]
        wrong += f"Not in the list of {kinds}: {', '.join(missing)}. Pick again. " if missing else ""
        wrong += "".join(f"The season {x} is not in the list. " for x in (start, end) if x is not None and not season(x))
        bad = [n for n, f in (("Where", spot), ("Against", foe), ("Result", ending)) if f == "-"]
        wrong += f"Pick from the list: {', '.join(bad)}. " if bad else ""
        useless = [s for s in (one, two) if s and filtered and not single(s)]
        wrong += f"The filters do not work for {', '.join(useless)} of teams. " if useless else ""
        out["B8"] = NO_DATA if not data else wrong or ("No game fits." if found[0] and not any(r[0][1] in years for r in mine[0]) else "")
        # The lines of the second chart, for the test of its cells
        rolled = [value(one, chosen[i:i + roll], False) if roll and i + roll <= len(chosen) else None for i in range(n)]
        steps = {y: value(one, [r for r in mine[0] if r[0][1] == y], False) for y in {r[0][1] for r in shown}}
        self.chart = {"dots": dots, "rolling": rolled, "steps": steps, "limit": limit if n else None, "years": [r[0][1] for r in shown]}
        return out


def _filled(p: dict) -> dict:
    """An empty number of a player counts as 0."""
    return {k: 0 if v is None else v for k, v in p.items()}
