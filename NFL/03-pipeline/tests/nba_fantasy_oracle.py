"""What ``My Fantasy Team`` must show, worked out from the published files without its formulas. The best lineup comes from trying out every way
to fill the slots (over the numbers of slots in use), not from the rule that the formulas follow."""

from __future__ import annotations

from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from screens_oracle import NAMES

CODES = ["QB", "RB", "WR", "TE", "DST", "K"]
LABEL = {**{c: c for c in CODES}, "DST": "D/ST"}
USUAL = {"QB": 12, "RB": 30, "WR": 30, "TE": 12, "DST": 12, "K": 12}
SLOTS = {"QB": 1, "RB": 2, "WR": 2, "TE": 1, "FLEX": 1, "DST": 1, "K": 1, "BENCH": 7}
MINE, TAKEN, SHOWN, ADDS = 18, 200, 10, 15
TIE = 1 << 20                                             # of two equal players the upper one goes first
MUST = 1 << 70                                            # worth more than any lineup: a starter whose game has been played stays
NO_DATA = "No data yet. Click Data > Refresh All."


def rounded(x: float, digits: int = 0) -> float:
    return float(Decimal(f"{x:.15g}").quantize(Decimal(1).scaleb(-digits), ROUND_HALF_UP))


def text(x: float) -> str:
    return f"{Decimal(f'{x:.15g}').quantize(Decimal('0.1'), ROUND_HALF_UP)}"


def best_total(players: list[tuple[int, str]], slots: dict[str, int]) -> int:
    """The highest total of (value, position): every player takes a slot of his position, a FLEX slot or none; all ways are tried."""
    kinds = [*CODES, "FLEX"]
    here = {tuple(0 for _ in kinds): 0}
    for value, position in players:
        after = dict(here)
        for used, total in here.items():
            for n, kind in enumerate(kinds):
                if (kind == position or kind == "FLEX" and position in ("RB", "WR", "TE")) and used[n] < slots[kind]:
                    then = used[:n] + (used[n] + 1,) + used[n + 1:]
                    if after.get(then, -1) < total + value:
                        after[then] = total + value
        here = after
    return max(here.values())


def points(total: int) -> float:
    return total % MUST // TIE / 1e4


class League:
    def __init__(self, files, today=None) -> None:
        at = {n: i for i, n in enumerate(files.names)}
        get = lambda v, *columns: [v[at[c]] for c in columns]
        self.cur = files.about["data_season"]
        schedule = files.schedule
        last_day = str(schedule[0]["last_day_no"])
        last_day = f"{last_day[:4]}-{last_day[4:6]}-{last_day[6:]}"
        scored = lambda g: g["away_score"] is not None and g["home_score"] is not None
        coming = [g for g in schedule if not scored(g) and (g["gameday"] is None or g["gameday"].isoformat() > last_day)]
        done = [g for g in schedule if not any(g is c for c in coming)] if len(coming) < 40 else self._others(schedule, coming)
        self.next_season = min(((g["season"], g["week"]) for g in coming), default=(0, 0))[0]
        regular = [g for g in coming if g["season_type"] == "REG" and g["season"] == self.next_season]
        self.next = min((g["week"] for g in regular), default=0)
        self.last = max((g["week"] for g in regular), default=0)
        self.calendar: dict[tuple[str, int], tuple[str, bool]] = {}           # (team, week): how the game is shown, played
        for games, played in (([g for g in done if g["season"] == self.next_season and g["season_type"] == "REG" and g["week"] >= self.next], True), (regular, False)):
            for g in games:
                self.calendar[g["home"], g["week"]] = g["away"] + "*" * played, played
                self.calendar[g["away"], g["week"]] = ("" if g["neutral"] == 1 else "@") + g["home"] + "*" * played, played
        # Players
        rows = defaultdict(list)
        sides = defaultdict(set)
        for v in files.games:
            season, week, kind, player_id, name, position, team, value = get(v, "season", "week", "season_type", "player_id", "player", "position", "team", "published_points")
            rows[player_id].append((season, week, kind, name, "RB" if position == "FB" else position, team, value))
            sides[season, week, team].add(position)
        whole = {k for k, have in sides.items() if "DST" in have and len(have) > 1}
        weeks = defaultdict(list)                                              # team: weeks with the statistics of both teams
        for g in done:
            if {(g["season"], g["week"], g["away"]), (g["season"], g["week"], g["home"])} <= whole:
                weeks[g["away"]].append((g["season"], g["week"]))
                weeks[g["home"]].append((g["season"], g["week"]))
        players = []
        for player_id, games in rows.items():
            games.sort(key=lambda g: g[:2], reverse=True)
            season, week, _, name, position, team, _ = games[0]
            players.append({"id": player_id, "name": name, "position": position, "team": team, "season": season, "games": games,
                            "missed": sum(w > (season, week) for w in weeks[team]) if team in NAMES else 0})
        players.sort(key=lambda p: (p["name"].upper()[:14].ljust(14), p["id"]))
        for n, p in enumerate(players):
            twin = any(0 <= m < len(players) and players[m]["name"].lower() == p["name"].lower() for m in (n - 1, n + 1))
            p["label"] = p["name"] + (f" ({p['position']})" if twin else "")
        self.players = players
        self.by_name: dict[str, dict] = {}
        for p in players:
            self.by_name.setdefault(p["label"].lower(), p)
        self.pool = [p for p in players if p["season"] >= self.cur - 1]
        for p in self.pool:
            self.rate(p)
        self.usual = {}
        for c in CODES:
            best = sorted((p["score"] for p in self.pool if p["position"] == c and p["score"] is not None and p["missed"] < 3), reverse=True)
            if best:
                line = best[min(len(best), USUAL[c]) - 1]
                best = [v for v in best if v >= line]
                self.usual[c] = sum(best) / len(best)

    @staticmethod
    def _others(schedule, coming):
        ids = {id(g) for g in coming}
        return [g for g in schedule if id(g) not in ids]

    def rate(self, p: dict) -> None:
        now, before = ([g[6] for g in p["games"] if g[0] == s and g[2] == "REG"] for s in (self.cur, self.cur - 1))
        mean = lambda x: rounded(rounded(sum(x), 2) / len(x), 4) if x else None
        p["n"], p["now"], p["before"] = len(now), mean(now), mean(before)
        p["last5"] = sum(now[:5]) / len(now[:5]) if now else None
        if not now:
            p["score"] = p["before"]
        else:
            season = p["now"] if p["before"] is None else (rounded(sum(now), 2) + 4 * p["before"]) / (len(now) + 4)
            p["score"] = rounded(0.8 * season + 0.2 * rounded(p["last5"], 9), 4)

    def game(self, p: dict, week: int) -> tuple[str, int]:
        """How the game is shown; 0 none, 1 to come, 2 played."""
        if (p["team"], week) not in self.calendar:
            return "", 0
        shown, played = self.calendar[p["team"], week]
        return shown, 1 + played

    @staticmethod
    def lineup(mine: list[dict], state: list[int], slots: dict[str, int]) -> dict[str, object]:
        """One week: who starts, the points lost without each, and the best total without a player and with other slots."""
        worth = lambda k: round(mine[k]["score"] * 1e4) * TIE + (1 << (MINE - k))
        can = [k for k, p in enumerate(mine) if state[k] and p["score"] > 0]
        whole = best_total([(worth(k), mine[k]["position"]) for k in can], slots)
        starts = {k for k in can if best_total([(worth(o), mine[o]["position"]) for o in can if o != k], slots) < whole}
        stays = [k for k in can if state[k] == 1 or k in starts]               # who sat in a game that has been played cannot come in
        value = lambda k: worth(k) + MUST * (state[k] == 2)
        total = lambda without, room: best_total([(value(k), mine[k]["position"]) for k in stays if k != without or state[k] == 2], room)
        full = total(None, slots)
        lost = {k: points(full) - points(total(k, slots)) if k in starts and state[k] == 1 else 0 for k in range(len(mine))}
        return {"state": state, "starts": starts, "lost": lost, "total": total, "forced": sum(state[k] == 2 for k in stays)}

    # ---------------------------------------------------------------- one choice
    def tab(self, **picks) -> dict[str, object]:
        """Every cell with a formula. ``picks``: the names of the yellow cells, for example nbf_my1."""
        pick = lambda name, default=None: picks.get("nbf_" + name, default)
        number = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
        clean = lambda x: "" if x is None else " ".join(str(x).replace("\xa0", " ").split())
        find = lambda x: self.by_name.get(clean(x).lower()) if clean(x) else None
        out: dict[str, object] = {}
        ready = self.cur is not None and self.next > 0

        # Weeks and slots
        first, count = pick("first"), pick("weeks", 4)
        start = int(first) if number(first) and self.next <= first and int(first) <= self.last else self.next
        want = max(1, min(SHOWN, int(count // 1))) if number(count) else 4
        weeks = list(range(start, min(start + want - 1, self.last) + 1)) if ready else []
        slots = {k: max(0, int(v // 1)) if number(v := pick("slot_" + k, n)) else 0 for k, n in SLOTS.items()}
        bench = slots.pop("BENCH")
        size = sum(slots.values())
        out["E30"] = f"{size + bench} places" if size + bench else ""
        if ready:
            if first is None or first == "":
                out["E8"] = f"week {start}"
            elif start == self.next and not (number(first) and self.next <= first < self.next + 1):
                out["E8"] = f"◄ only {self.next} to {self.last}: takes {start}" if number(first) else f"◄ no number: takes {start}"
            else:
                out["E8"] = f"week {start}"
            if not number(count):
                out["E9"] = "◄ no number: takes 4"
            elif want != count:
                out["E9"] = f"◄ 1 to 10: takes {want}"
            else:
                out["E9"] = (f"only {len(weeks)} left: " if len(weeks) < want else "") + f"until week {weeks[-1]}"
            for n, (k, d) in enumerate(SLOTS.items()):
                v = pick("slot_" + k, d)
                out[f"E{31 + n}"] = ("◄ takes 0" if v < 0 else "" if v == v // 1 else f"◄ takes {int(v)}") if number(v) else "◄ blank counts as 0" if clean(v) == "" else "◄ no number: 0"

        # My players
        mine, seen, used = [], [], 0
        for i in range(MINE):
            typed, hurt = pick(f"my{i + 1}"), clean(pick(f"out{i + 1}")) != ""
            p, r = find(typed), 11 + i
            out[f"C{r}"] = LABEL[p["position"]] if p else ""
            says = ""
            if clean(typed) == "":
                says = "◄ name missing" if hurt else ""
            elif p is None:
                says = "◄ name not found"
            elif any(p is q for q in seen):
                says = "◄ typed twice"
            else:
                used += not hurt
                score = p.get("score")
                if hurt:
                    says = "injured: left out"
                elif score is None:
                    says = ("◄ no score" if any(p is q for q in self.pool) else f"◄ last game {p['season']}") + ": left out"
                elif p["team"] not in NAMES:
                    says = "◄ on no NFL team"
                elif p["missed"] >= 3:
                    says = f"◄ missed {p['missed']}: injured?"
                else:
                    says = f"{p['team']} {NAMES[p['team']]}"
                if not hurt and score is not None:
                    mine.append((i, p))
            if p:
                seen.append(p)
            out[f"E{r}"] = says if ready else ""
        mine.sort(key=lambda x: (-x[1]["score"], x[0]))
        mine = [p for _, p in mine]
        gone = []
        for i in range(TAKEN):
            typed = pick(f"gone{i + 1}")
            p = find(typed)
            gone += [p] if p else []
            out[f"E{46 + i}"] = "" if not ready or clean(typed) == "" else "◄ name not found" if not p else "◄ also on your team" if any(p is q for q in seen) else ""

        # Lineups
        plan = []                                          # for each week: who has a game, who starts, points lost without each
        for w in weeks:
            plan.append(self.lineup(mine, [self.game(p, w)[1] for p in mine], slots))
        lost = [rounded(sum(w["lost"][k] for w in plan), 4) for k in range(len(mine))]
        dropped = find(pick("drop"))
        dropped = dropped if dropped and any(dropped is q for q in seen) else None
        who = next((k for k, p in enumerate(mine) if p is dropped), None)
        cost = lost[who] if who is not None else 0
        beat = []                                          # for each week and position: what a new player must beat, None = no slot at all; is one empty
        for w in plan:
            base, found = w["total"](who, slots), {}
            for c in CODES:
                rooms = [w["total"](who, {**slots, kind: slots[kind] - 1}) for kind in (c, *(["FLEX"] if c in ("RB", "WR", "TE") else [])) if slots[kind]]
                rooms = [x for x in rooms if x // MUST == w["forced"]]
                found[c] = (points(base) - points(max(rooms)), max(rooms) == base) if rooms else (None, False)
            beat.append(found)

        # The summary and the weeks
        show, letters = ready and bool(mine), "OPQRSTUVWX"
        for n, w in enumerate(weeks):
            for r in (8, 60):
                out[f"{letters[n]}{r}"], out[f"{letters[n]}{r + 1}"] = "Week", w
        empty = [size - len(w["starts"]) for w in plan]
        sits = [sum(p["score"] for k, p in enumerate(mine) if w["state"][k] and k not in w["starts"] and p["score"] > 0) for w in plan]
        if show:
            busy = [sum(x > 0 for x in w["state"]) for w in plan]
            for r, line in ((10, empty), (11, busy), (12, sits)):
                out[f"H{r}"] = sum(line)
                for n, v in enumerate(line):
                    out[f"{letters[n]}{r}"] = v
            out["G4"] = f"{sum(empty)} of {size * len(weeks)}"
            out["G5"] = "none in these weeks" if not sum(empty) else f"most: {max(empty)} in week {weeks[empty.index(max(empty))]}"
        elif ready:
            out["G5"] = "type your team"
        where = lambda p: LABEL[p["position"]] + (f", {p['team']}" if p["team"] in NAMES else "")
        for k, p in enumerate(mine if ready else []):
            r = 13 + k
            games, starts = sum(w["state"][k] > 0 for w in plan), sum(k in w["starts"] for w in plan)
            out |= {f"G{r}": p["label"], f"H{r}": where(p), f"I{r}": p["score"], f"J{r}": games, f"K{r}": starts, f"L{r}": games - starts, f"M{r}": starts * p["score"], f"N{r}": p["missed"], f"Y{r}": p["n"]}
            for n, w in enumerate(weeks):
                shown = self.game(p, w)[0]
                out[f"{letters[n]}{r}"] = ("P " if k in plan[n]["starts"] else "S ") + shown if shown else "BYE"
        for k in range(len(mine)):
            out[f"Y{13 + k}"] = mine[k]["n"]

        # Whom to drop
        span = f"in week {start}" if len(weeks) == 1 else f"over weeks {start} to {start + len(weeks) - 1}"
        out["G33"] = "2   Whom to drop: the cheapest first" + (f", {span}" if weeks else "")
        over = [any(w["state"][k] == 2 for w in plan) for k in range(len(mine))]             # has already played: that costs nothing, but is no reason
        for n, k in enumerate(sorted(range(len(mine)), key=lambda k: (over[k], lost[k], -k))):
            p, r = mine[k], 36 + n
            out[f"Y{r}"] = p["n"]
            if not ready:
                continue
            games, starts = sum(w["state"][k] > 0 for w in plan), sum(k in w["starts"] for w in plan)
            usual = self.usual.get(p["position"])
            against = None if usual is None else p["score"] - usual
            why = ["Already played"] if over[k] else []
            if p["team"] not in NAMES:
                why.append("On no NFL team")
            elif p["missed"] >= 2:
                why.append(f"Missed {p['missed']} in a row")
            if games - starts >= 2 and 2 * starts <= games:
                why.append(f"Sits {games - starts} of {games} games")
            if p["n"] > 5 and (down := rounded(p["now"] - p["last5"])) >= 3 and p["last5"] <= 0.9 * p["now"]:
                why.append(f"Last 5 down {down:.0f}")
            if against is not None and (below := rounded(-against)) >= 3 and -against >= 0.1 * usual:
                why.append(f"{below:.0f} below the usual starter")
            why = ". ".join(why[:2]) or (f"Plays {starts} of {games} game" + "s" * (games != 1) if games else "No games in these weeks")
            out |= {f"G{r}": p["label"], f"H{r}": lost[k], f"I{r}": p["score"], f"J{r}": p["now"], f"K{r}": p["last5"], f"L{r}": p["before"], f"M{r}": against, f"N{r}": p["missed"], f"O{r}": why}
            if n == 0 and over[k]:
                out["I5"] = "all have already played"
            elif n == 0:
                out["I4"] = p["label"]
                span_ = f"{len(weeks)} week" + "s" * (len(weeks) != 1)
                out["I5"] = f"costs nothing in {span_}" if lost[k] == 0 else f"costs {text(lost[k])} points in {span_}"

        # Whom to add
        most, position, long = pick("most"), pick("pos", "All"), pick("long", "No") == "Yes"
        found = []
        for p in self.pool if ready else []:
            score = p["score"]
            if (score is None or score <= 0 or number(most) and score > most or position != "All" and LABEL[p["position"]] != position or p["missed"] >= 3 and not long
                    or any(p is q for q in seen) or any(p is q for q in gone)):
                continue
            total, marks = 0.0, []
            for n, w in enumerate(weeks):
                shown, state = self.game(p, w)
                need, empty_ = beat[n][p["position"]]
                if state != 1:
                    marks.append(shown or "BYE")
                    continue
                gain = 0 if need is None else max(0, score - need)
                total += gain
                marks.append(("+ " if empty_ else "P " if gain > 1e-9 else "S ") + shown)
            if (total := rounded(total, 4)) > 0:
                found.append((total + rounded(score, 2) / 1e6, total, p, marks))
        found.sort(key=lambda x: -rounded(x[0], 9))
        if position == "All":                              # at most three D/STs and three kickers
            count = defaultdict(int)
            kept = []
            for x in found:
                count[x[2]["position"]] += 1
                if x[2]["position"] not in ("DST", "K") or count[x[2]["position"]] <= 3:
                    kept.append(x)
            found = kept
        for n, (_, total, p, marks) in enumerate(found[:ADDS]):
            r = 62 + n
            fills = sum(m.startswith("+") for m in marks)
            out |= {f"G{r}": p["label"], f"H{r}": where(p), f"I{r}": total, f"J{r}": total - cost, f"K{r}": p["score"], f"L{r}": sum(self.game(p, w)[1] == 1 for w in weeks), f"M{r}": fills,
                    f"N{r}": p["missed"], f"Y{r}": p["n"], **{f"{letters[k]}{r}": m for k, m in enumerate(marks)}}
        names = any(clean(pick(f"my{i + 1}")) for i in range(MINE))
        out["O3"] = "Best player to add" + (" after the drop" if dropped else "")
        if found and names:
            _, total, p, marks = found[0]
            fills = sum(m.startswith("+") for m in marks)
            out["O4"], out["O5"] = p["label"], f"adds {text(total)} points, fills {fills} empty slot" + "s" * (fills != 1)
        if ready:
            places = size + bench
            out["O58"] = ("That player is not on your team. Nobody is dropped." if clean(pick("drop")) and not dropped else f"The drop costs {text(cost)} points in these weeks." if dropped
                          else f"{places - used} of {places} places are free." if used < places else f"Your {places} places are full. Pick whom to drop.")
            out["O59"] = ("Score at most: not a number. No limit." if most not in (None, "") and not number(most) else "Nobody adds points in these weeks." if not found
                          else "At most 3 D/STs and 3 kickers: pick a position to see all. Only stars? Set Score at most." if position == "All" else "")

        # The red line
        marked = any(isinstance(v, str) and v.startswith("◄") for ref, v in out.items() if ref[0] == "E")
        if self.cur is None:
            out["B5"] = NO_DATA
        elif not ready:
            out["B5"] = f"The regular season of {self.cur} is over. This tab works again when the next schedule is out."
        elif not names:
            out["B5"] = "Start here: pick your first player in cell B11."
        elif marked:
            out["B5"] = "Please look at the cells marked ◄ in column E."
        elif self.next_season > self.cur:
            out["B5"] = f"Season {self.next_season} has not begun. The scores are from {self.cur}."
        elif len(weeks) < want:
            out["B5"] = f"The regular season ends after week {self.last}: {len(weeks)} week" + ("s are" if len(weeks) != 1 else " is") + " left."
        else:
            out["B5"] = ""
        return out
