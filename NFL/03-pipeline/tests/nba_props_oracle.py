"""What ``Props 12 Players`` must show, worked out from the games without its formulas, and without the tables DefenseRanks and PlayerSeasons."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from nba_matchup_oracle import early
from screens_oracle import NAMES

from nflpipe import tab_names

FEW, ENOUGH, LONG = 5, 8, 3
CATCHER = ["Receiving yards", "Catches", "Targets", "Receiving touchdowns", "Rushing yards", "Fantasy points", "Rush + rec yards", "Rush + rec touchdowns"]
OF = {"QB": ["Passing yards", "Passing touchdowns", "Completions", "Pass attempts", "Interceptions", "Rushing yards", "Rushing touchdowns", "Fantasy points", "Pass + rush yards", "Rush + rec touchdowns"],
      "RB": ["Rushing yards", "Carries", "Rushing touchdowns", "Catches", "Targets", "Receiving yards", "Receiving touchdowns", "Fantasy points", "Rush + rec yards", "Rush + rec touchdowns"],
      "WR": CATCHER, "TE": CATCHER, "K": ["Field goals made", "Extra points made", "Fantasy points"], "DST": ["Fantasy points"]}
COLUMN = {"Passing yards": ["passing_yards"], "Passing touchdowns": ["passing_tds"], "Completions": ["completions"], "Pass attempts": ["attempts"], "Interceptions": ["passing_interceptions"],
          "Rushing yards": ["rushing_yards"], "Carries": ["carries"], "Rushing touchdowns": ["rushing_tds"], "Receiving yards": ["receiving_yards"], "Catches": ["receptions"], "Targets": ["targets"],
          "Receiving touchdowns": ["receiving_tds"], "Field goals made": ["fg_made"], "Extra points made": ["pat_made"], "Fantasy points": ["fantasy_points"],
          "Pass + rush yards": ["passing_yards", "rushing_yards"], "Rush + rec yards": ["rushing_yards", "receiving_yards"], "Rush + rec touchdowns": ["rushing_tds", "receiving_tds"]}
CHANCES = {"QB": ["attempts", "carries"], "RB": ["carries", "targets"], "WR": ["carries", "targets"], "TE": ["carries", "targets"], "K": ["fg_made", "fg_missed"], "DST": []}
WHO = {"QB": ("a quarterback", "quarterbacks", 32), "RB": ("a running back", "running backs", 64), "WR": ("a wide receiver", "wide receivers", 64), "TE": ("a tight end", "tight ends", 32),
       "K": ("a kicker", "kickers", 32), "DST": ("a D/ST", "D/STs", 32)}


def half_up(x: float, digits: int) -> float:
    return float(Decimal(f"{x:.15g}").quantize(Decimal(1).scaleb(-digits), ROUND_HALF_UP))


def text(x) -> str:
    return f"{x:.15g}"


class Truth:
    def __init__(self, data: dict[str, list[list]], columns: dict[str, list[str]], today: date) -> None:
        rows = {t: [dict(zip(columns[t], r)) for r in data[t]] for t in ("PlayerGames", "TeamGames", "Upcoming", "About")}
        self.today, self.coming, self.season = today, rows["Upcoming"], rows["About"][0]["data_season"] if rows["About"] else 0
        week = rows["About"][0]["data_week"] if rows["About"] else 0
        self.base = self.season - 1 if week <= 4 and any(g["season"] == self.season - 1 for g in rows["TeamGames"]) else self.season
        self.live = bool(self.coming) and self.coming[0]["season"] == self.season
        self.since = min((g["season"] for g in rows["TeamGames"]), default=0)
        self.early = early(self.season, week, rows["TeamGames"])
        self.team_games = defaultdict(list)
        for g in rows["TeamGames"]:
            self.team_games[g["team"]].append(g)
        by = defaultdict(list)
        for g in rows["PlayerGames"]:
            by[g["player_id"]].append(g)
        for games in by.values():
            games.sort(key=lambda g: (-g["season"], -g["week"]))
        names = defaultdict(int)
        for games in by.values():
            names[games[0]["player"]] += 1
        self.players = {g[0]["player"] + (f" ({g[0]['position']})" if names[g[0]["player"]] > 1 else ""): g for g in by.values()}
        self.lower = {n.lower(): n for n in self.players}
        # What each defense allows, from the single games of the regular season
        now = [g for g in rows["PlayerGames"] if g["season"] == self.season and g["season_type"] == "REG"]
        weeks = {(g["week"], g["team"]) for g in now if g["position"] == "DST"}
        now = [g for g in now if {(g["week"], g["team"]), (g["week"], g["opponent"])} <= weeks]
        self.met = defaultdict(set)
        for g in now:
            self.met[g["opponent"]].add(g["week"])
        self.allowed = defaultdict(float)
        for g in now:
            for c in {c for cs in COLUMN.values() for c in cs}:
                self.allowed[g["opponent"], g["position"], c] += g[c]
        # The best of each position by fantasy points
        self.regular = defaultdict(list)
        for games in by.values():
            mine = [g for g in games if g["season"] == self.season and g["season_type"] == "REG"]
            if mine:
                self.regular[mine[0]["position"]].append((half_up(sum(g["fantasy_points"] for g in mine), 2), mine))

    def allows(self, team: str, position: str, stat: str) -> tuple[float, int, float] | None:
        """Per game, rank, and the average team."""
        if team not in self.met:
            return None
        n = sum(map(len, self.met.values()))
        every = lambda t: sum(self.allowed[t, position, c] for c in COLUMN[stat])
        per = {t: half_up(every(t) / len(w), 4) if len(COLUMN[stat]) == 1 else round(every(t) / len(w), 9) for t, w in self.met.items()}
        return per[team], 1 + sum(v > per[team] for v in per.values()), sum(half_up(sum(self.allowed[t, position, c] for t in self.met) / n, 4) for c in COLUMN[stat])

    def average(self, position: str, stat: str) -> float | None:
        ranked = [(1 + sum(p > points for p, _ in self.regular[position]), games) for points, games in self.regular[position]]
        games = [g for place, mine in ranked if place <= WHO[position][2] for g in mine]
        return round(sum(g[c] for g in games for c in COLUMN[stat]) / len(games), 9) if games else None

    def line(self, player=None, stat=None, number=None, opponent=None, place=None) -> dict:
        """What is known of one row of the list."""
        w: dict = {"games": [], "team": None, "stat": None, "number": number if isinstance(number, (int, float)) and number >= 0 else None, "opponent": None, "where": None, "game": None, "missed": 0, "known": False,
                   "wrong": "", "name": player}
        if not self.season:
            return w
        place = {"home": "Home", "away": "Away"}.get(place.lower(), place) if isinstance(place, str) else place
        teams = {f"{c} {n}".lower(): c for c, n in NAMES.items()}
        typed = teams.get(opponent.lower()) if isinstance(opponent, str) else None
        name = self.lower.get(player.lower()) if isinstance(player, str) else None
        chosen = next((s for s in COLUMN if isinstance(stat, str) and s.lower() == stat.lower()), None)
        if player is None:
            w["wrong"] = "" if (stat, number, opponent, place) == (None,) * 4 else "Pick a player."
            return w
        if name is None:
            w["wrong"] = "Name not in the list."
            return w
        games = self.players[name]
        team, position, latest = games[0]["team"], games[0]["position"], games[0]["season"]
        active = latest >= self.base
        w |= {"known": True, "name": name, "games": games, "team": team, "position": position, "active": active, "stat": chosen if chosen in OF[position] else None}
        mine = [u for u in self.coming if team in (u["home"], u["away"])] if active else []
        if opponent is not None:
            mine = [u for u in mine if typed in (u["home"], u["away"])] if typed != team else []
            there = [u for u in mine if u["neutral"] != 1 and place in ("Home", "Away") and (u["home"] == team) == (place == "Home")]
            mine = there or mine
            w["opponent"] = typed if typed != team else None
        elif mine:
            w["opponent"] = mine[0]["away"] if mine[0]["home"] == team else mine[0]["home"]
        w["game"] = mine[0] if mine else None
        w["plan"] = None if not mine else "Neutral" if mine[0]["neutral"] == 1 else "Home" if mine[0]["home"] == team else "Away"
        w["where"] = w["plan"] if place is None else place if place in ("Home", "Away") else None
        if active and self.live:
            w["missed"] = sum((g["season"], g["week"]) > (latest, games[0]["week"]) and g["fp_off"] is not None for g in self.team_games[team])
        for wrong, words in ((chosen is None, "Pick a statistic."), (w["stat"] is None, f"Not a statistic for {WHO[position][0]}."), (number is None, "Type a number."), (w["number"] is None, "Type the number again."),
                             (opponent is not None and typed is None, "Team not in the list."), (typed == team, "Same team as the player."), (place is not None and w["where"] is None, "Pick Home or Away."),
                             (not active, f"Not played since {latest}.")):
            if wrong:
                w["wrong"] = words
                break
        return w

    def value(self, g: dict, w: dict):
        return sum(g[c] for c in COLUMN[w["stat"]])

    def mean(self, games: list[dict], w: dict):
        return sum(self.value(g, w) for g in games) / len(games) if games and w["stat"] else None

    def hits(self, games: list[dict], w: dict):
        return sum(self.value(g, w) >= w["number"] - 1e-9 for g in games) if games and w["stat"] and w["number"] is not None else None

    @staticmethod
    def reached(k, n: int) -> str:
        if not n:
            return "no games"
        if k is None:
            return ""
        sign = "" if n < ENOUGH else "▲ " if 10 * k >= 6 * n else "▼ " if 10 * k <= 4 * n else ""
        return f"{sign}{k} of {n}" + ("" if n < FEW else "  few games" if n < ENOUGH else f"  {(200 * k + n) // (2 * n)}%")

    @staticmethod
    def gap(average, w: dict):
        return None if average is None or w["number"] is None else half_up(round(average - w["number"], 9), 1)

    def sets(self, w: dict) -> dict[str, list[dict]]:
        games = w["games"]
        now = [g for g in games if g["season"] == self.season]
        return {"now": now, "five": games[:5] if w["known"] and w["active"] else [], "place": [g for g in now if g["venue"] == w["where"]], "met": [g for g in games if g["opponent"] == w["opponent"]]}

    def tab(self, listed: list[tuple], card=1, examples: list[tuple] = ()) -> dict[str, object]:
        """Every cell with a formula. ``listed``: (player, statistic, number, opponent, place), None for an empty cell."""
        listed = [tuple(r) + (None,) * (5 - len(r)) for r in listed] + [(None,) * 5] * (12 - len(listed))
        out: dict[str, object] = {}
        lines = [self.line(*r) for r in listed]
        days = [w["game"]["gameday"] for w in lines if w["game"] and w["game"]["gameday"]]
        out["B2"] = "No data yet. Click Data > Refresh All." if not self.season else "The date of a game in the list has passed. The result is not in this copy." if any(d < self.today for d in days) else ""
        same = any(tuple(a[:3]) == tuple(b) for a, b in zip(listed, examples))
        out["B3"] = ("Rows 1 to 3 came with the workbook as examples: type over them or clear them.  " if same else "") + (
            "Type a player, a statistic and your number in a yellow row.  Opponent and Home/Away can stay empty: then the next game of his team counts.")
        out["B19"] = f"{tab_names.PROPS_ONE} counts only games over your number.  So a result exactly on the number is reached here, but not over there.  " + self.early
        for r, w in enumerate(lines, 6):
            s = self.sets(w)
            say = ""
            if w["wrong"]:
                say = w["wrong"]
            elif not w["known"]:
                say = "◄ Start with a player" if r == 6 and self.season and all(x is None for row in listed for x in row) else ""
            elif not w["opponent"]:
                say = "No coming game."
            else:
                at = {"Home": "vs ", "Away": "at ", "Neutral": "neutral, ", None: "against "}[w["where"]] + w["opponent"]
                say = f"{w['game']['kickoff'].split(',')[0]} {at}" if w["game"] and w["where"] == w["plan"] else f"{at}, your pick"
                say += f", missed {w['missed']}" if w["missed"] >= LONG else ""
            out |= {f"H{r}": say, f"V{r}": int(bool(w["wrong"])), f"X{r}": len(s["five"]), f"Y{r}": len(s["place"]) if w["where"] else 0, f"Z{r}": w["where"], f"AA{r}": w["number"]}
            if w["wrong"] and not w["wrong"].startswith("Not played since"):       # a mistake in the row: the words, and no figures
                out |= {f"X{r}": None, f"Y{r}": None}
                continue
            if not w["known"]:
                continue
            season, k5 = self.mean(s["now"], w), self.hits(s["five"], w)
            chances = CHANCES[w["position"]]
            out |= {f"W{r}": len(s["now"]), f"J{r}": season, f"K{r}": self.gap(season, w), f"L{r}": self.mean(s["five"], w), f"M{r}": self.mean(s["place"], w),
                    f"N{r}": sum(g[c] for g in s["five"] for c in chances) / len(s["five"]) if s["five"] and chances else None,
                    f"O{r}": self.reached(self.hits(s["now"], w), len(s["now"])), f"P{r}": None if k5 is None else f"{k5} of {len(s['five'])}"}
            if w["opponent"]:
                out |= {f"Q{r}": len(s["met"]), f"R{r}": self.mean(s["met"], w), f"S{r}": self.reached(self.hits(s["met"], w), len(s["met"]))}
                gives = w["stat"] and self.allows(w["opponent"], w["position"], w["stat"])
                if gives:
                    out |= {f"T{r}": gives[0], f"U{r}": gives[1]}
        shown = lines[card - 1] if isinstance(card, int) and 1 <= card <= 12 else None
        return out | self.detail(shown or self.line(), shown is not None)

    def detail(self, w: dict, picked: bool) -> dict[str, object]:
        known, rival, now = w["known"], w["opponent"], self.season
        s, games = self.sets(w), w["games"]
        out: dict[str, object] = {}
        if not now:
            bar = ""
        elif not picked:
            bar = "Pick a row from 1 to 12."
        elif not known:
            bar = f"{w['name'] or ''}{'.  ' if w['name'] and w['wrong'] else ''}{w['wrong']}"
        else:
            bar = f"{w['name']} ({w['team']})" + (f",  {w['stat']}" + ("" if w["number"] is None else f" {text(w['number'])} or more") if w["stat"] else "")
            if rival:
                bar += {"Home": ",  at home against ", "Away": ",  at ", "Neutral": ",  at a neutral site against ", None: ",  against "}[w["where"]] + rival
            bar += f".  {w['wrong']}" if w["wrong"] else f".  Missed the last {w['missed']} games of the team." if w["missed"] >= LONG else ""
        out["E23"] = bar
        met, lately = s["met"], known and w["active"]
        at = lambda rows, venue: [g for g in rows if g["venue"] == venue]
        tick = lambda venue, words: ("► " if w["where"] == venue else "") + words
        year = lambda n, words: f"{now - n}, all games" if now else words
        lines = [(year(0, "This season, all games"), s["now"] if known else None), (None, games[:10] if lately else None), (None, games[:5] if lately else None), (None, games[:3] if lately else None),
                 (tick("Home", "At home"), at(s["now"], "Home") if known else None), (tick("Away", "Away"), at(s["now"], "Away") if known else None), (tick("Neutral", "At a neutral site"), at(s["now"], "Neutral") if known else None),
                 (f"Against {rival or 'the opponent'}, all games", met if rival else None), (str(now) if now else "This season", [g for g in met if g["season"] == now] if rival else None),
                 (None, [g for g in met if g["season"] < now] if rival else None), (tick("Home", "At home"), at(met, "Home") if rival else None), (tick("Away", "Away"), at(met, "Away") if rival else None),
                 (year(1, "Last season"), [g for g in games if g["season"] == now - 1] if known else None), (year(2, "The season before"), [g for g in games if g["season"] == now - 2] if known else None)]
        for r, (label, rows) in enumerate(lines, 25):
            if label is not None:
                out[f"B{r}"] = label
            if rows is None:
                continue
            n, average, k = len(rows), self.mean(rows, w), self.hits(rows, w)
            out |= {f"D{r}": n, f"E{r}": average, f"F{r}": self.gap(average, w), f"AB{r}": k}
            if k is not None:
                out |= {f"G{r}": f"{k} of {n}", f"H{r}": "" if n < FEW else "few games" if n < ENOUGH else k / n}
        players = WHO[w["position"]][1] if known else "players"
        out |= {"B39": "NFL average" + (f", {players}" if known else ""), "B40": f"What {rival or 'the opponent'} allows to {players}", "B41": f"All opposing {players}",
                "B42": "All games count: regular season and playoffs." + (f"  Single games are loaded from {self.since} to {now}." if now else "") + "  History, not advice."}
        if known:
            out["G39"] = f"top {WHO[w['position']][2]} by fantasy points"
            if w["stat"]:
                out["E39"] = self.average(w["position"], w["stat"])
                out["F39"] = self.gap(out["E39"], w)
                gives = rival and self.allows(rival, w["position"], w["stat"])
                if gives:
                    out |= {"D41": gives[0], "E41": gives[2], "F41": gives[0] / gives[2] - 1 if gives[2] else None, "G41": gives[1]}
        out["P24"] = f"Latest games against {rival or 'the opponent'}" + (f":  {w['stat']}" if w["stat"] else "")
        for r, g in enumerate(met[:10] if rival else (), 26):
            chances = CHANCES[w["position"]]
            out |= {f"P{r}": f"{g['season']}" + (f" week {g['week']}" if g["season_type"] == "REG" else " playoffs"), f"Q{r}": g["venue"].lower(), f"R{r}": g["team"], f"S{r}": sum(g[c] for c in chances) if chances else None}
            if w["stat"]:
                out[f"T{r}"] = self.value(g, w)
                if w["number"] is not None:
                    out[f"U{r}"] = "yes" if self.value(g, w) >= w["number"] - 1e-9 else "no"
        other = sum(g["team"] != w["team"] for g in met) if rival else 0
        out["P36"] = f"With another team than {w['team']}: {other} of {len(met)}." if other else ""
        return out

    def chart(self, w: dict) -> list[tuple]:
        """(label, reached, not reached, number) of the ten bars, the newest last; None: no point, 0: no bar."""
        out = []
        for ago in range(10, 0, -1):
            if ago > len(w["games"]):
                out.append(("", 0, 0, w["number"] if w["known"] else None))
                continue
            g = w["games"][ago - 1]
            v = self.value(g, w) if w["stat"] else None
            seen = 0 if v is None else v or 0.001
            up = v is not None and w["number"] is not None and v >= w["number"]
            out.append((f"Wk {g['week']} {g['opponent']}" + ("" if g["season"] == self.season else f", {g['season']}"), seen if up else 0, 0 if up else seen, w["number"]))
        return out
