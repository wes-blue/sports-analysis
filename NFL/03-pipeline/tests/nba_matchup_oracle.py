"""What ``Team Strengths`` must show, worked out from the tables without its formulas."""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from screens_oracle import NAMES

from nflpipe import tab_names

FEW, EVEN = 5, 3
NO_DATA = "No data yet. Click Data > Refresh All."
# (label, statistic, 1 more is better, -1 less is better, 0 neither)
FIRST = [("Overall", [("Margin", 1)]),
         ("Offense", [("Points", 1), ("Passing yards", 1), ("Yards per pass", 1), ("Rushing yards", 1), ("Yards per carry", 1), ("Turnovers", -1), ("Sacks taken", -1)]),
         ("Defense", [("Points allowed", -1), ("Passing yards allowed", -1), ("Rushing yards allowed", -1), ("Takeaways", 1), ("Sacks", 1)]),
         ("Style", [("Passes", 0), ("Runs", 0)])]
ALL = [("Overall", [("Margin", 1), ("Fantasy points, offense", 1), ("Fantasy points, D/ST", 1)]),
       ("Offense", [("Points", 1), ("Total yards", 1), ("Passing yards", 1), ("Yards per pass", 1), ("Completed passes %", 1), ("Passing touchdowns", 1), ("Interceptions thrown", -1), ("Rushing yards", 1),
                    ("Yards per carry", 1), ("Rushing touchdowns", 1), ("Turnovers", -1), ("Sacks taken", -1)]),
       ("Defense", [("Points allowed", -1), ("Total yards allowed", -1), ("Passing yards allowed", -1), ("Yards per pass allowed", -1), ("Passing touchdowns allowed", -1), ("Rushing yards allowed", -1),
                    ("Yards per carry allowed", -1), ("Rushing touchdowns allowed", -1), ("Interceptions", 1), ("Takeaways", 1), ("Sacks", 1)]),
       ("Style", [("Passes", 0), ("Runs", 0), ("Share of passes", 0)])]
CATCH = [("Fantasy points", "fantasy_points"), ("Catches", "receptions"), ("Targets", "targets"), ("Receiving yards", "receiving_yards"), ("Receiving touchdowns", "receiving_tds")]
BY_POSITION = [("QB", "Quarterbacks", [("Fantasy points", "fantasy_points"), ("Passing yards", "passing_yards"), ("Passing touchdowns", "passing_tds"), ("Interceptions thrown", "passing_interceptions"), ("Rushing yards", "rushing_yards")]),
               ("RB", "Running backs", [("Fantasy points", "fantasy_points"), ("Rushing yards", "rushing_yards"), ("Carries", "carries"), ("Rushing touchdowns", "rushing_tds"), ("Catches", "receptions"), ("Receiving yards", "receiving_yards")]),
               ("WR", "Wide receivers", CATCH), ("TE", "Tight ends", CATCH), ("K", "Kickers", [("Fantasy points", "fantasy_points"), ("Field goals made", "fg_made"), ("Extra points made", "pat_made")])]


def ending(n: int) -> str:
    return f"{n}" + ("th" if n % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


def half_up(x: float) -> float:
    return float(Decimal(repr(x)).quantize(Decimal("0.0001"), ROUND_HALF_UP))


def early(season: int | None, week: int, teams: list[dict]) -> str:
    """Until week 5 is in the data the other tabs use the season before; the new tabs say so."""
    if not season or week >= 5 or all(g["season"] != season - 1 for g in teams):
        return ""
    return f"Until week 5 is in the data, {tab_names.MATCHUP}, {tab_names.PROPS_ONE} and {tab_names.BETS} use the {season - 1} season. This tab uses {season} from week 1 on."


class League:
    def __init__(self, data: dict[str, list[list]], columns: dict[str, list[str]], today: date) -> None:
        rows = {t: [dict(zip(columns[t], r)) for r in data[t]] for t in ("PlayerGames", "TeamGames", "DefenseRanks", "Upcoming", "About")}
        self.today, self.upcoming, self.season = today, rows["Upcoming"], rows["About"][0]["data_season"] if rows["About"] else None
        self.games: dict[str, list[dict]] = {t: [] for t in NAMES}
        for g in rows["TeamGames"]:
            self.games[g["team"]].append(g)
        self.ranks = {r["key"]: r for r in rows["DefenseRanks"]}
        near = [p for p in rows["PlayerGames"] if self.season and p["season"] >= self.season - 1]
        self.own: dict[tuple, list[dict]] = {}
        self.met: dict[tuple, list[dict]] = {}
        for p in near:
            self.own.setdefault((p["team"], p["season"], p["week"]), []).append(p)
            self.met.setdefault((p["opponent"], p["season"], p["week"]), []).append(p)
        self.early = early(self.season, rows["About"][0]["data_week"] if rows["About"] else 0, rows["TeamGames"])
        self.table = {t: self.numbers(t, [g for g in self.games[t] if g["season"] == self.season and g["season_type"] == "REG"], season=True) for t in NAMES}

    def numbers(self, team: str, scored: list[dict], season: bool = False, with_statistics: list[dict] | None = None, fantasy: list[dict] | None = None) -> dict[str, tuple[float, float]]:
        """Statistic: (total, by what to divide)."""
        mean = lambda column, games: (sum(g[column] for g in games if g[column] is not None), sum(g[column] is not None for g in games))
        played = scored if with_statistics is None else with_statistics
        at = [(g["season"], g["week"]) for g in played]
        own = [p for when in at for p in self.own.get((team, *when), ())]
        met = [p for when in at for p in self.met.get((team, *when), ())]
        add = lambda rows, *names: sum(p[n] or 0 for p in rows for n in names)
        unit, theirs = ([p for p in rows if p["position"] == "DST"] for rows in (own, met))
        n = len(unit) if season else sum(g["fp_off"] is not None for g in played)
        out = {"Margin": mean("margin", scored), "Points": mean("points_for", scored), "Points allowed": mean("points_against", scored),
               "Fantasy points, offense": mean("fp_off", scored if fantasy is None else fantasy), "Fantasy points, D/ST": mean("fp_dst", scored if fantasy is None else fantasy),
               "Total yards": (add(theirs, "dst_yards_allowed"), n), "Total yards allowed": (add(unit, "dst_yards_allowed"), n),
               "Turnovers": (add(theirs, "dst_interceptions", "dst_fumble_recoveries"), n), "Takeaways": (add(unit, "dst_interceptions", "dst_fumble_recoveries"), n),
               "Interceptions": (add(unit, "dst_interceptions"), n), "Sacks": (add(unit, "dst_sacks"), n), "Sacks taken": (add(theirs, "dst_sacks"), n)}
        for rows, tail in ((own, ""), (met, " allowed")):
            attempts, carries = add(rows, "attempts"), add(rows, "carries")
            out |= {"Passing yards" + tail: (add(rows, "passing_yards"), n), "Yards per pass" + tail: (add(rows, "passing_yards"), attempts), "Passing touchdowns" + tail: (add(rows, "passing_tds"), n),
                    "Rushing yards" + tail: (add(rows, "rushing_yards"), n), "Yards per carry" + tail: (add(rows, "rushing_yards"), carries), "Rushing touchdowns" + tail: (add(rows, "rushing_tds"), n)}
            if not tail:
                out |= {"Completed passes %": (add(rows, "completions"), attempts), "Interceptions thrown": (add(rows, "passing_interceptions"), n), "Passes": (attempts, n), "Runs": (carries, n),
                        "Share of passes": (attempts, attempts + carries)}
        return out

    def season_value(self, team: str, label: str) -> float | None:
        total, n = self.table[team][label]
        return round(total / n, 9) if n else None

    def rank(self, team: str, label: str, better: int) -> int | None:
        mine = self.season_value(team, label)
        if mine is None:
            return None
        others = [v for t in NAMES if (v := self.season_value(t, label)) is not None]
        return 1 + sum(v < mine if better < 0 else v > mine for v in others)

    def average(self, label: str) -> float | None:
        n = sum(self.table[t][label][1] for t in NAMES)
        return sum(self.table[t][label][0] for t in NAMES) / n if n else None

    def splits(self, team: str, venue: str) -> tuple[dict, dict]:
        games = self.games[team]
        last = [g for g in games if g["games_ago"] <= 5]
        fantasy = [g for g in games if g["fp_games_ago"] is not None and g["fp_games_ago"] <= 5]
        there = [g for g in games if g["season"] == self.season and g["venue"] == venue]
        return self.numbers(team, last, with_statistics=fantasy, fantasy=fantasy), self.numbers(team, there)

    def record(self, games: list[dict]) -> str:
        n = [sum(g["result"] == x for g in games) for x in "WLT"]
        return "" if not sum(n) else f"{n[0]}–{n[1]}" + f"–{n[2]}" * (n[2] > 0)

    def choice(self, game=None, away=None, home=None):
        """(the two teams, the row of Upcoming, the red line)."""
        named = {f"{c} {n}".lower(): c for c, n in NAMES.items()}
        a, h = (named.get(x.lower()) if isinstance(x, str) else None for x in (away, home))
        own = a and h and a != h
        listed = [u for u in self.upcoming if isinstance(game, str) and u["game"].lower() == game.lower()]
        row = None if own else listed[0] if listed else self.upcoming[0] if self.upcoming else None
        teams = (a, h) if own else (row["away"], row["home"]) if row else None
        if self.season is None:
            text = NO_DATA
        elif a and a == h:
            text = "Pick two different teams."
        elif away and not a or home and not h:
            text = "Pick both teams from the list."
        elif not own and (a or h):
            text = "Pick the other team too. Until then you see the game."
        elif not teams:
            text = "No coming games in this copy. Pick two teams."
        elif not own and game and not listed:
            text = "The game you picked is no longer listed. This is the next one."
        else:
            passed = "The date of this game has passed. The result is not in this copy. " if row and row["gameday"] and row["gameday"] < self.today else ""
            n = [self.table[t]["Points"][1] for t in teams]
            text = passed + (f"Few games: {teams[0]} {n[0]}, {teams[1]} {n[1]}. Numbers and ranks say little yet." if min(n) < FEW else "")
        return teams if self.season else None, row, text

    def tab(self, **picks) -> dict[str, object]:
        """Every cell with a formula."""
        teams, row, text = self.choice(**picks)
        per_game = f"Regular season {self.season or 0}, per game"
        out: dict[str, object] = {"B5": text, "H11": per_game}
        codes = teams or ("Away", "Home")
        names = [f"{c} {NAMES[c]}" for c in teams] if teams else ["Away team", "Home team"]
        out |= {"B6": names[0], "I6": names[1], "H6": "at (neutral site)" if row and row["neutral"] == 1 else "at", "B11": f"◄ {codes[0]} better", "K11": f"{codes[1]} better ►"}
        own = teams and not row
        out["H8"] = "Your own pick" if own else (row["kickoff"] + (" ET" if row["gametime"] else "")) if row else ""
        r, gaps = 12, []
        for group, lines in FIRST:
            r += 1
            if group == "Overall" and teams:
                for i, team, venue in ((0, teams[0], "Away"), (1, teams[1], "Home")):
                    letter, games = "GI"[i], self.games[team]
                    now = [g for g in games if g["season"] == self.season]
                    out[f"{letter}{r}"] = self.record([g for g in now if g["season_type"] == "REG"])
                    out[f"{letter}{r + 1}"] = self.record([g for g in games if g["games_ago"] <= 5])
                    out[f"{letter}{r + 2}"] = self.record([g for g in now if g["venue"] == venue])
                    rest = row and row[venue.lower() + "_rest"]
                    out[f"{letter}{r + 3}"] = "" if rest is None else str(rest)
            r += 4 * (group == "Overall")
            for label, better in lines:
                if teams:
                    (va, ra), (vh, rh) = ((self.season_value(t, label), self.rank(t, label, better)) for t in teams)
                    out |= {f"G{r}": va, f"F{r}": ra, f"I{r}": vh, f"J{r}": rh}
                    if better and ra and rh:
                        gap = rh - ra
                        gaps.append((gap, label, ra, rh))
                        out |= {f"R{r}": gap, f"E{r}": "even" if abs(gap) < EVEN else f"◄ {gap}" if gap > 0 else "", f"K{r}": "even" if abs(gap) < EVEN else f"{-gap} ►" if gap < 0 else ""}
                r += 1
        if gaps:
            up, down = [g for g in gaps if g[0] >= EVEN], [g for g in gaps if g[0] <= -EVEN]
            out |= {"B7": len(up), "I7": len(down), "H7": f"edges out of {len(gaps)}  ({len(gaps) - len(up) - len(down)} even)", "B9": "none", "I9": "none"}
            if up:
                best = max(up, key=lambda g: g[0])       # the first of equals
                out["B9"] = f"{best[1]}, {ending(best[2])} against {ending(best[3])}"
            if down:
                best = min(down, key=lambda g: g[0])
                out["I9"] = f"{best[1]}, {ending(best[3])} against {ending(best[2])}"
        out[f"B{r + 1}"] = self.early                    # below the note
        r += 2
        out |= {f"D{r + 1}": names[0], f"I{r + 1}": names[1], f"H{r + 2}": per_game}
        r += 3
        split = [self.splits(t, v) for t, v in zip(teams, ("Away", "Home"))] if teams else []
        for group, lines in ALL:
            r += 1
            for label, better in lines:
                if teams:
                    for i, team in enumerate(teams):
                        value, rank, last, there = ("GFED", "IJKL")[i]
                        part = lambda x: x[label][0] / x[label][1] if x[label][1] else None
                        out |= {f"{value}{r}": self.season_value(team, label), f"{rank}{r}": self.rank(team, label, better), f"{last}{r}": part(split[i][0]), f"{there}{r}": part(split[i][1])}
                    out[f"M{r}"] = self.average(label)
                r += 1
        r += 3                                           # two notes and an empty row
        out |= {f"D{r + 1}": f"{names[0]} allow", f"I{r + 1}": f"{names[1]} allow"}
        r += 3
        for position, _, lines in BY_POSITION:
            r += 1
            for _, measure in lines:
                league = None
                for i, team in enumerate(teams or ()):
                    found = [self.ranks.get(f"{self.season}|{s}|{team}|{position}") for s in ("all", "last 5", ("away", "home")[i])]
                    value, rank, last, there = ("GFED", "IJKL")[i]
                    for ref, x in ((value, found[0]), (last, found[1]), (there, found[2])):
                        out[f"{ref}{r}"] = x and x[measure]
                    out[f"{rank}{r}"] = found[0] and found[0][measure + "_rank"]
                    league = league if found[0] is None else found[0][measure + "_league"]
                out[f"M{r}"] = league
                r += 1
        self.end = r
        return out
