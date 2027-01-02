"""What ``Draft Day`` and ``Draft Board`` must show, worked out from the games without their formulas: sorted lists of players in place of ranks,
and a lineup that is filled one player after the other."""

from __future__ import annotations

from collections import Counter

from nba_props_oracle import half_up
from nba_props_team_oracle import TeamTruth
from nflpipe.export_xlsx import col_letter

ORDER = ["QB", "RB", "WR", "TE", "D/ST", "K"]
CODE = {"DST": "D/ST"}
FLEXIBLE = ("RB", "WR", "TE")
KEEPS, GAMES = {"D/ST": 0.27, "K": 0.55}, {"D/ST": 17}
USUAL = {"QB": 1, "RB": 2, "WR": 2, "TE": 1, "D/ST": 1, "K": 1, "FLEX": 1, "BENCH": 7}
VIEWS = ["Best left overall", "Best for my team", "Most points a game", *ORDER]
OPEN_ORDER = ["QB", "RB", "WR", "TE", "FLEX", "D/ST", "K"]


def clean(text) -> str:
    return " ".join((text or "").replace("\xa0", " ").split()).lower()


class Draft(TeamTruth):
    def average(self, name: str, season: int) -> tuple[int, float]:                                       # type: ignore[override]
        games = [g for g in self.players[name] if g["season"] == season and g["season_type"] == "REG"]
        return len(games), half_up(half_up(sum(g["fantasy_points"] for g in games), 2) / len(games), 4) if games else 0

    def pool(self, own: dict[int, dict], slots: dict, teams: int) -> list[dict]:
        """Everybody of the two seasons from A to Z, then the new names; ``lead`` and ``value`` are missing for a player who does not count."""
        order = sorted((n for n, g in self.players.items() if g[0]["season"] >= self.base - 1), key=self.places.get)
        men = []
        for name in order:
            (n1, a1), (n0, a0) = self.average(name, self.base), self.average(name, self.base - 1)
            men.append({"name": name, "p": CODE.get(self.players[name][0]["position"], self.players[name][0]["position"]), "team": self.players[name][0]["team"], "n1": n1, "a1": a1, "n0": n0, "a0": a0, "mine": None})
        self.known = {clean(m["name"]): m for m in men}
        lines = {}
        for key in "10":
            least = max(1, min(8, max((m["n" + key] for m in men), default=0) // 2))
            for p in ORDER:
                best = sorted((m["a" + key] for m in men if m["p"] == p and m["n" + key] >= least), reverse=True)
                last = max(1, teams * slots[p] + (half_up(teams * slots["FLEX"] / 2, 0) if p in ("RB", "WR") else 0))
                lines[key, p] = best[int(min(last, len(best))) - 1] if best else 0
        self.lines, self.new, seen = lines, {}, set()
        for i in range(1, 13):
            e = own.get(i, {})
            text, points = clean(e.get("name")), e.get("pts")
            if not text:
                continue
            twice, seen = text in seen, seen | {text}
            if text in self.known:
                if self.known[text]["mine"] is None:
                    self.known[text]["mine"] = {"pts": points, "out": bool(e.get("out"))}
            elif e.get("pos") and points is not None and not e.get("out") and not twice:
                self.new[i] = {"name": " ".join(e["name"].split()), "p": e["pos"], "team": "new", "n1": 0, "a1": 0, "n0": 0, "a0": 0, "mine": {"pts": points, "out": False}}
        for place, m in enumerate(men, 1):
            m["place"] = place
        for i, m in self.new.items():
            m["place"] = 1000 + i
        for m in (men := [*men, *self.new.values()]):
            typed = m["mine"]["pts"] if m["mine"] else None
            m["pts"] = None if m["mine"] and m["mine"]["out"] else typed if typed is not None else m["a1"] if m["n1"] else None
            if m["pts"] is None:
                m["lead"] = m["value"] = None
                continue
            p = m["p"]
            weight = m["n1"] + 0.5 * m["n0"]
            above = (m["a1"] - lines["1", p]) * m["n1"] + 0.5 * (m["a0"] - lines["0", p]) * m["n0"] if m["n1"] else 0
            steady = 3 if above >= 0 or p in KEEPS else 0    # few games do not make a weak player better
            m["lead"] = half_up(typed - lines["1", p], 4) if typed is not None else half_up(above / (weight + steady) * KEEPS.get(p, 1), 4)
            m["value"] = half_up(m["lead"] * GAMES.get(p, 14), 2)
        for p in ORDER:
            for m in (all_ := [m for m in men if m["p"] == p and m["value"] is not None]):
                m["at"] = 1 + sum(x["value"] > m["value"] for x in all_)
        return men

    def tabs(self, my: dict[int, str] = {}, gone: dict[int, str] = {}, own: dict[int, dict] = {}, teams=10, place=1, order="Snake", slots: dict = {}, view=VIEWS[0]) -> tuple[dict, dict]:
        slots = {**USUAL, **slots}
        day: dict[str, object] = {}
        men = self.pool(own, slots, teams)
        place = min(place, teams)
        rounds = min(18, sum(slots.values()))
        find = {clean(m["name"]): m for m in reversed(men)}
        mine = {i: find.get(clean(t)) for i, t in my.items() if clean(t)}
        others = {i: find.get(clean(t)) for i, t in gone.items() if clean(t)}
        taken = {id(m) for m in (*mine.values(), *others.values()) if m}
        left = sorted((m for m in men if m["value"] is not None and id(m) not in taken), key=lambda m: (-m["value"], m["place"]))
        ok = bool(self.season and left)
        # My team and its lineup
        roster, seen = [], set()
        for i in range(1, 19):
            m = mine.get(i)
            twice = m is not None and id(m) in seen
            if i in mine:
                day[f"D{7 + i}"] = "◄ ?" if m is None else "◄ twice" if twice else m["p"]
                day[f"E{7 + i}"] = m["pts"] if m else None
            if m and not twice:
                seen.add(id(m))
                roster.append((-(m["lead"] or 0), i, m))
        filled, flex, spots, bench = Counter(), 0, {}, 0
        for _, _, m in sorted(roster, key=lambda x: x[:2]):
            if filled[m["p"]] < slots[m["p"]]:
                filled[m["p"]] += 1
                spots[m["p"], filled[m["p"]]] = m
            elif m["p"] in FLEXIBLE and flex < slots["FLEX"]:
                flex += 1
                spots["FLEX", flex] = m
            else:
                bench += 1
        rows = [(p, n) for p in OPEN_ORDER for n in range(1, slots[p] + 1)][:12]
        for i, (p, n) in enumerate(rows):
            day[f"B{29 + i}"] = "FLX" if p == "FLEX" else p
            day[f"C{29 + i}"] = spots[p, n]["name"] if (p, n) in spots else "OPEN"
        day["B41"] = f"Bench: {bench} of {slots['BENCH']}" if ok else ""
        open_ = {p: slots[p] - filled[p] for p in ORDER} | {"FLEX": slots["FLEX"] - flex}
        have = Counter(m["p"] for *_, m in roster)
        need = {}
        for p in ORDER:
            need[p] = "own" if open_[p] > 0 else "FLEX" if p in FLEXIBLE and open_["FLEX"] > 0 else "bench" if p in ("RB", "WR") else None
            if need[p] is None and p != "K" and 0 < slots[p] and have[p] <= slots[p]:
                need[p] = "bye" if p == "D/ST" else "bench"
        for p, other in (("RB", "WR"), ("WR", "RB")):        # the one with more players beyond its slots waits
            if need[p] == "bench" and slots[other] and have[p] - slots[p] > have[other] - slots[other]:
                need[p] = "later"
        # The picks
        typed = len(mine)
        turns = [r * teams + (teams + 1 - place if r % 2 and order == "Snake" else place) for r in range(rounds)]
        now = max(len(mine) + len(others), turns[min(typed, rounds) - 1] if typed else 0) + 1
        lost = now - 1 - len(mine) - len(others)             # picks of the others that nobody typed
        coming = [t for t in turns if t >= now] if typed < rounds else []
        turn, later = (coming + [0, 0])[:2]
        before = turn - now if turn else 0
        until = lost + (later - now if later else before)
        away = lost + before
        due = sum(t < now for t in turns)
        for n, m in enumerate(left, 1):
            m["rank"] = n
            what = need[m["p"]] if typed < rounds else None
            m["fills"] = what
            m["worth"] = None if what is None else m["value"] if what in ("own", "FLEX") else 0 if what == "bye" else half_up((0.15 if what == "later" else 0.3) * m["value"], 2) if m["value"] > 0 else m["value"] - 10 * (what == "later")
        late = lambda m: m["p"] not in ("RB", "WR") and m["at"] > (teams - 1) * slots[m["p"]]      # the others do not need him as a starter
        for n, m in enumerate(sorted(left, key=late), 1):
            m["goes"] = n
        must = rounds - typed <= sum(open_.values())
        core = any(n > 0 for p, n in open_.items() if p not in ("D/ST", "K"))
        starts = lambda m: m["fills"] in ("own", "FLEX") and m["p"] not in ("D/ST", "K")
        for_me = sorted((m for m in left if m["fills"] and not (must and m["fills"] in ("bench", "later", "bye"))), key=lambda m: (core and not starts(m), (m["at"] / 100 if m["fills"] == "bye" else 0) - m["worth"], m["place"]))
        fills = lambda m: {"own": f"{m['p']} starter", "FLEX": "FLEX", "bench": "bench", "bye": "for the bye week", "later": "bench, later", None: "enough"}[m["fills"]]
        tiles = {}
        if ok:
            tiles = {"now": f"{now} (round {(now - 1) // teams + 1})" if turn else "your team is complete",
                     "turn": "-" if not turn else "YOUR PICK NOW" if not before else f"pick {turn}, after {before} more",
                     "later": f"pick {later} ({later - turn - 1} by others between)" if later else "none", "team": f"{typed} of {rounds} players"}
            free = [p for p in OPEN_ORDER if open_[p] > 0]
            day |= {"B4": tiles["now"], "G4": tiles["turn"], "J4": tiles["later"], "N4": tiles["team"], "P4": "".join(p + "  " for p in free) if sum(open_.values()) > 0 else "nothing: all slots are filled"}
        day["B5"] = ("No players with games." if not ok else f"Before the draft: fill in Set once. Then type every player as soon as he is taken. Points: season {self.base}, with your rules." if not mine and not others
                     else f"◄ By this pick you should have {due} players, and My team has {typed}. Is one missing?" if typed < due
                     else f"◄ {lost} picks of the other teams are not typed: the {lost} best players left count as gone. In a real draft, type them." if lost else "")
        # Take now
        day["G6"] = "1   " + ("Your team is complete" if not turn else "Take now: best for my team" if not before else f"Best for my team at your turn: pick {turn}")
        for i, m in enumerate([m for m in for_me if m["goes"] > away][:10] if ok else []):
            r = 8 + i
            day |= {f"H{r}": m["name"], f"I{r}": m["p"], f"J{r}": m["team"], f"K{r}": fills(m), f"L{r}": m["pts"], f"M{r}": m["worth"],
                    f"N{r}": "your last pick" if not later else "likely gone next time" if m["goes"] <= until else "may still be there"}
        # The positions
        for i, p in enumerate(ORDER if ok and turn else []):
            r = 23 + i
            here, next_ = ([m for m in left if m["p"] == p and m["goes"] > limit] for limit in (away, until))
            name = lambda some, n: some[n]["name"] if len(some) > n else "-"
            day |= {f"H{r}": name(here, 0), f"I{r}": {"own": "a starter", "FLEX": "FLEX", "bench": "bench", "bye": "bye week", "later": "bench, later", None: "enough"}[need[p]], f"K{r}": name(here, 1)}
            if later:
                day[f"N{r}"] = name(next_, 0)
                day[f"M{r}"] = half_up(here[0]["value"] - next_[0]["value"], 2) if here and next_ else ""
        day["I37"] = rounds
        every = Counter(id(m) for m in (*mine.values(), *others.values()) if m)
        for i in range(1, 217):
            m = others.get(i)
            day[f"{col_letter(22 + (i - 1) // 36)}{8 + (i - 1) % 36}"] = 0 if i not in others else 1 if m is None or every[id(m)] > 1 else 0
        self.men, self.left, self.costs = men, left, day
        return day, self.board(ok, tiles, left, for_me, view, own, fills)

    def board(self, ok: bool, tiles: dict, left: list[dict], for_me: list[dict], view: str, own: dict, fills) -> dict[str, object]:
        out: dict[str, object] = {}
        if ok:
            out |= {"B4": tiles["now"], "E4": tiles["turn"], "J4": tiles["later"], "O4": tiles["team"], "Q4": f"season {self.base}, with the rules on My Scoring"}
        else:
            out["B5"] = "No players with games."
        view = next((v for v in VIEWS if v.lower() == str(view).lower()), VIEWS[0])
        some = (left if view == VIEWS[0] else for_me if view == VIEWS[1] else sorted(left, key=lambda m: (-m["pts"], m["place"])) if view == VIEWS[2] else [m for m in left if m["p"] == view])[:40]
        top = max([1, *(m["value"] for m in some)])
        for r, m in enumerate(some if ok else [], 9):
            out |= {f"C{r}": m["name"], f"D{r}": m["p"], f"E{r}": m["team"], f"F{r}": f"{m['p']} {m['at']}", f"G{r}": m["n1"], f"H{r}": m["pts"], f"I{r}": half_up(m["pts"] - self.lines["1", m["p"]], 1),
                    f"J{r}": m["value"], f"K{r}": "█" * int(half_up(20 * max(0, m["value"]) / top, 0)), f"L{r}": fills(m), f"M{r}": m["worth"]}
        best = {p: next((m for m in left if m["p"] == p), None) for p in ORDER}
        for r, p in enumerate(sorted(ORDER, key=lambda p: best[p]["rank"] if best[p] else 10 ** 9) if ok else [], 9):
            out[f"O{r}"] = p
            if m := best[p]:
                out |= {f"P{r}": m["name"], f"Q{r}": m["pts"], f"R{r}": self.lines["1", p], f"S{r}": half_up(m["pts"] - self.lines["1", p], 1), f"T{r}": m["lead"], f"U{r}": m["value"],
                        f"V{r}": sum(x["value"] >= 50 for x in left if x["p"] == p), f"W{r}": m["rank"]}
        # The best D/STs a year later
        found = []
        for i in range(9):
            here, after = ({s["player_id"]: s for s in self.seasons if s["season"] == self.base - i - back and s["position"] == "DST"} for back in (1, 0))
            three = sorted(here.values(), key=lambda s: (s["rank_at_position"], s["row"]))[:3]
            if ok and three and i < 5:
                out[f"O{20 + i}"] = f"{self.base - i - 1} → {self.base - i}"
            for c, s in zip("PQT", three):
                if s["player_id"] in after:
                    found.append((i, after[s["player_id"]]["rank_at_position"]))
                    if ok and i < 5:
                        out[f"{c}{20 + i}"] = f"{s['team']} → number {found[-1][1]}"
        if ok and found:
            since = self.base - len({i for i, _ in found})
            out["O25"] = f"On average they were number {int(half_up(sum(x for _, x in found) / len(found), 0))} of 32 a year later ({len(found)} cases since {since})."
        texts = Counter(clean(e.get("name")) for e in own.values())
        for i, e in own.items():
            text = clean(e.get("name"))
            if text:
                known = text in self.known
                out[f"T{27 + i}"] = (("left out" if known else "◄ name not found") if e.get("out") else "◄ typed twice" if texts[text] > 1 else ("instead of last season" if e.get("pts") is not None else "◄ my points missing") if known
                                     else "◄ new: position missing" if not e.get("pos") else "◄ new: points missing" if e.get("pts") is None else "new player")
        return out

    def __init__(self, data, columns, today) -> None:
        super().__init__(data, columns, today)
        self.seasons = [dict(zip(columns["PlayerSeasons"], r), row=i) for i, r in enumerate(data["PlayerSeasons"])]
