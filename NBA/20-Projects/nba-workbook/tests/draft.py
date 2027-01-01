"""What the five Draft sheets must show, calculated separately from their formulas: the draft is played seat by seat, names
are compared word by word, and every list comes from sorting and filtering whole players."""

from __future__ import annotations

import unicodedata
from datetime import date, timedelta
from functools import cache, cached_property

from cases import fantasy
from league import League

THIS, LAST, EXPECTED, THIS_ALL, LAST_ALL = RANKS = (
    "FPTS per game, this season", "FPTS per game, last season", "FPTS per game, expected",
    "FPTS, missed games count as 0, this season", "FPTS, missed games count as 0, last season")
MINE = [f"Draft!C{row}" for row in range(10, 26)]
GONE = [f"Draft!{column}{row}" for column in "HIJKL" for row in range(10, 40)]
BELOW = [f"Draft!{column}{row}" for row in range(40, 200) for column in "HIJKL"]
ENOUGH, REGULAR = 150, 10           # this season counts once so many players have so many games in it
KNOWN = 200                         # a short name that fits several players means the one among so many best
ROWS, ROOM, LONG = 30, 150, 10
OFTEN = 0.2                         # a season with fewer of the games cannot be the best one
PLACES = {"G", "F", "C", "PG", "SG", "SF", "PF", "UTIL"}
LETTERS_ELSEWHERE = {"GS": "GSW", "NY": "NYK", "SA": "SAS", "NO": "NOP", "UTAH": "UTA", "WSH": "WAS"}     # how other sites write a team
SUFFIXES = {"jr", "sr", "ii", "iii", "iv"}
LETTERS = str.maketrans({"đ": "d", "ð": "d", "ł": "l", "ø": "o", "ı": "i", "ß": "ss", "æ": "ae", "œ": "oe"})


def words(text: str) -> tuple[str, ...]:
    """Small letters without accents, dots and apostrophes. "," is any other mark; Jr. and the like hang on the word before."""
    out = []
    for c in unicodedata.normalize("NFKD", text.lower().translate(LETTERS)):
        kind = unicodedata.category(c)
        if c.isspace() or kind == "Co":
            out.append(" ")
        elif c in ".'`´‘’‛′" or kind[0] in "MC":
            continue
        else:
            out.append(c if c.isascii() and c.isalpha() else "#" if kind[0] == "L" else "-" if kind == "Pd" else " , ")
    found: list[str] = []
    for word in "".join(out).split():
        if word in SUFFIXES and [w for w in found if w != ","]:
            while found[-1] == ",":
                found.pop()
            found[-1] += "+" + word
        else:
            found.append(word)
    return tuple(found)


def plain(name: tuple[str, ...]) -> tuple[str, ...]:
    """Without Jr. and the like."""
    return tuple(word.split("+")[0] for word in name)


def empty(text, teams: set[str]) -> bool:
    """What a pasted table brings along beside the names: a number, the letters of a team, positions."""
    text = str("" if text is None else text).replace("\xa0", " ").strip()
    try:
        return float(text) is not None
    except ValueError:
        return text in teams or bool(text) and {part.strip() for part in text.replace("/", ",").split(",")} <= PLACES


def holds(text: tuple[str, ...], part: tuple[str, ...]) -> bool:
    """As whole words, one after the other."""
    return any(text[i:i + len(part)] == part for i in range(len(text) - len(part) + 1)) if part else False


@cache
def seats(teams: int, rounds: int) -> tuple[int, ...]:
    """Who chooses at pick 1, 2, 3, ...: from the first to the last, then back, and so on."""
    row, found = list(range(1, teams + 1)), []
    for _ in range(rounds):
        found += row
        row = row[::-1]
    return tuple(found)


def turn(teams: int, rounds: int, place: int | None, entered: int) -> dict:
    """The next pick; whether it is mine; how many others choose before I do (again), None when I do not; my turns so far."""
    order = seats(teams, rounds)
    rest = order[entered:]
    mine = bool(rest) and rest[0] == place
    later = rest[1:] if mine else rest
    return {"pick": entered + 1, "over": not rest, "all": len(order), "mine": mine, "others": later.index(place) if place in later else None, "before": order[:entered].count(place)}


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


class Names:
    """Whom does a text mean? `pool`: FantasyPlayers, `everyone`: Players, `best`: the players whom a short name means first."""

    def __init__(self, pool: list[dict], everyone: list[dict], best: set[str]) -> None:
        self.pool, self.best = [(words(p["player"]), p) for p in pool], best
        known = {name for name, _ in self.pool}
        self.all = self.pool + [(w, p) for p in everyone if (w := words(p["player"])) not in known]
        self.exact = {name: p for name, p in reversed(self.all)}
        self.letters = {"".join(plain(name)).replace("-", "") + name[-1].partition("+")[2]: p for name, p in reversed(self.all) if name}
        self.seen: dict[str, tuple] = {}

    def meaning(self, text) -> tuple[str, object]:
        """"" for an empty cell, "found" and the player, "unknown", "several" names, or "unclear" and the players it fits."""
        text = "" if text is None else str(text)
        if text not in self.seen:
            self.seen[text] = self._meaning(words(text))
        return self.seen[text]

    def _meaning(self, text: tuple[str, ...]) -> tuple[str, object]:
        if not text:
            return "", None
        if player := self.exact.get(text) or self.letters.get("".join(text).replace("-", "").replace("+", "").replace(",", "")):
            return "found", player
        held = [(True, len(" ".join(name)), name, p) for name, p in self.all if holds(text, name)]
        held += [(False, len(" ".join(name)), name, p) for name, p in self.all if plain(name) != name and holds(text, plain(name))]
        if held:
            _, _, name, player = max(held, key=lambda h: h[:2])
            return ("found", player) if all(other == name or holds(name, other) for _, _, other, _ in held) else ("several", None)
        return self.short(text)

    def short(self, text: tuple[str, ...]) -> tuple[str, object]:
        def last(name) -> tuple:
            return name[1:], name[-1:]

        people = [(name if "+" in text[-1] else plain(name), p) for name, p in self.pool]       # "Porter Jr." means one with Jr.
        for fits in (lambda name: text in last(name),
                     lambda name: len(text) > 1 and name[0].startswith(text[0]) and text[1:] in last(name),
                     lambda name: holds(name, text)):
            if found := [p for name, p in people if fits(name)]:
                best = [p for p in found if p["player_id"] in self.best]
                one = found if len(found) == 1 else best
                return ("found", one[0]) if len(one) == 1 else ("unclear", found)
        return "unknown", None


class Draft:
    """The answers for one set of yellow cells. `picks`: the address or name of the cell -> what is typed there."""

    def __init__(self, picks: dict, tables: dict[str, list[dict]], today: date | None = None) -> None:
        self.picks, self.tables, self.today = picks, tables, today or date.today()
        self.pool = tables.get("FantasyPlayers", [])
        self.ready = bool(self.pool)
        self.wrong: list[str] = []          # the yellow cells with a value that does not fit
        self.kind = self.choice("DraftRankPick", RANKS[0], RANKS.__contains__)
        self.position = self.choice("DraftPositionPick", "All", ("All", "G", "F", "C").__contains__)
        self.teams = int(self.choice("DraftTeamsPick", 10, lambda n: 2 <= n < 21, True))
        self.rounds = int(self.choice("DraftRoundsPick", 13, lambda n: 1 <= n < 17, True))
        self.place = self.choice("DraftPlacePick", None, lambda n: 1 <= n < self.teams + 1, True)
        self.least = self.choice("DraftMinPick", 10, lambda n: n >= 0, True)
        self.hide = self.choice("DraftLongPick", "Yes", ("Yes", "No").__contains__) == "Yes"
        self.most = int(self.choice("DraftMostPick", 1, lambda n: 1 <= n < 17, True))
        self._seasons()
        self._ranking()
        self._names()

    def choice(self, name: str, default, fits, number: bool = False):
        value = self.picks.get(name, default)
        if value in ("", None):
            return default
        if isinstance(value, (int, float)) == number and fits(value):
            return value
        self.wrong.append(name)
        return default

    # The seasons
    def _seasons(self) -> None:
        self.schedule = [g for g in self.tables.get("Schedule", []) if g["season_type"] == "REG"]
        self.now = max([r["season"] for r in self.pool] + [g["season"] for g in self.schedule], default=0)
        self.year = {(r["player_id"], r["season"]): r for r in self.tables.get("PlayerSeasons", []) if r["season_type"] == "REG" and r["is_total"] == 1}
        self.played: dict[int, dict[str, int]] = {}
        for r in self.tables.get("TeamSeasons", []):
            if r["season_type"] == "REG" and r["team"] != "LEAGUE":
                self.played.setdefault(r["season"], {})[r["team_id"]] = r["games"]
        self.over = not any(g["season"] == self.now and not g["final"] for g in self.schedule)          # nothing left to play
        self.enough = sum(season == self.now and r["games"] >= REGULAR for (_, season), r in self.year.items()) >= ENOUGH
        self.column = fantasy(self.picks)

    def games(self, p: dict, season: int) -> int:
        return self.year.get((p["player_id"], season), {}).get("games", 0)

    def team_games(self, p: dict, season: int) -> int:
        """The games a player could have played. While the season runs, a player without a team has no such number."""
        played = self.played.get(season, {})
        most = max(played.values(), default=0)
        return most if season != self.now or self.over else played.get(p["team_id"], 0)

    def share(self, p: dict, season: int) -> float | None:
        games, of = self.games(p, season), self.team_games(p, season)
        return min(1.0, games / of) if of else 1.0 if games and p["team_id"] else None

    def average(self, p: dict, season: int) -> float | None:
        return self.year.get((p["player_id"], season), {}).get(self.column)

    # The ranking
    def _ranking(self) -> None:
        league = League(self.picks, {"FantasyPlayers": [], "Schedule": []} | self.tables)
        self.expected, self.places = league.scores, [*league.slots, league.places - sum(league.slots)]
        order = {p["player_id"]: i for i, p in enumerate(self.pool)}
        scored = sorted((p for p in self.pool if self.expected[p["player_id"]] is not None), key=lambda p: (-self.expected[p["player_id"]], order[p["player_id"]]))
        self.best = {p["player_id"] for p in scored[:KNOWN]}
        self.used = self.now - 1 if self.kind in (LAST, LAST_ALL) or not self.enough else self.now
        self.fallback = self.kind in (THIS, THIS_ALL) and not self.enough and self.ready
        self.score = {p["player_id"]: self._score(p) for p in self.pool}
        self.row = {i: n for n, i in enumerate(order, start=1)}
        self.ranked = sorted((p for p in self.pool if p["team_id"] and self.score[p["player_id"]] is not None and self.games(p, self.used) >= self.least),
                             key=lambda p: (-self.score[p["player_id"]], order[p["player_id"]]))
        self.rank = {p["player_id"]: n for n, p in enumerate(self.ranked, start=1)}
        self.hidden = {p["player_id"] for p in self.pool if self.hide and (p["missed"] or 0) >= LONG}

    def _score(self, p: dict) -> float | None:
        if self.kind == EXPECTED:
            return self.expected[p["player_id"]]
        value, share = self.average(p, self.used), self.share(p, self.used) if self.kind in (THIS_ALL, LAST_ALL) else 1
        return None if value is None or share is None else round(value * share, 6)

    # The names
    def _names(self) -> None:
        self.names = Names(self.pool, self.tables.get("Players", []), self.best)
        teams = {t["team"] for t in self.tables.get("Teams", [])} | {*LETTERS_ELSEWHERE.values()}
        self.cells = {a: (typed := self.picks.get(a), *(("", None) if empty(typed, teams) else self.names.meaning(typed))) for a in [*MINE, *GONE]}
        self.below = sum(bool(words(str(self.picks.get(a) or ""))) for a in BELOW)
        found = [p["player_id"] for _, how, p in self.cells.values() if how == "found"]
        self.twice = {i for i in found if found.count(i) > 1}
        self.red = [a for a, (_, how, p) in self.cells.items() if how not in ("", "found") or how == "found" and p["player_id"] in self.twice]
        nobody = [a for a, (_, how, _) in self.cells.items() if how not in ("", "found")]
        self.entered = len(set(found)) + len(nobody)
        inside = set(self.row)
        own = [self.cells[a] for a in MINE]
        ids = [p["player_id"] if how == "found" else None for _, how, p in own]
        self.my_picks = len({i for i in ids if i}) + sum(a in nobody for a in MINE)
        self.mine_rows = [self.row.get(i, 0) if i and i not in ids[:n] else 0 for n, i in enumerate(ids)]
        self.mine = [self.pool[row - 1] for row in self.mine_rows if row]
        mine = {i for i in ids if i}
        self.gone = set(found)
        self.others = [p for p in self.pool if p["player_id"] in self.gone - mine]
        assert inside >= {p["player_id"] for p in self.others}

    def on_team(self, players: list[dict], team_id) -> int:
        return sum(p["team_id"] == team_id for p in players)

    def may(self, p: dict) -> bool:
        """Whether list 2 may take a player of this team."""
        return self.on_team(self.mine, p["team_id"]) < self.most

    def value(self, p: dict) -> float:
        return self.score[p["player_id"]]

    # The turns
    @cached_property
    def turns(self) -> dict:
        return turn(self.teams, self.rounds, self.place, self.entered)

    @property
    def line(self) -> int | None:
        """The row below which the dashed line stands."""
        t = self.turns
        k = None if self.place is None or t["others"] is None else t["others"] + t["mine"]
        return k if k and k <= ROWS else None

    @property
    def missing(self) -> bool:
        """Whether my picks do not fit my turns."""
        t = self.turns
        return self.place is not None and self.my_picks != t["before"] and not (t["mine"] and self.my_picks == t["before"] + 1)

    # Draft
    @cached_property
    def left(self) -> list[dict]:
        """Everybody left, of any position."""
        return [p for p in self.ranked if p["player_id"] not in self.gone | self.hidden]

    @cached_property
    def free(self) -> list[dict]:
        """Those whom list 2 may take, of any position."""
        return [p for p in self.left if self.may(p)]

    def fits(self, p: dict) -> bool:
        return self.position in ("All", p["position"])

    @cached_property
    def lists(self) -> tuple[list[dict], list[dict]]:
        return tuple([p for p in players if self.fits(p)][:ROWS] for players in (self.left, self.free))

    @cached_property
    def not_shown(self) -> list[dict]:
        """With nobody in list 1 there is no last player to be better than: then all of them."""
        shown = {p["player_id"] for p in self.left}
        least = self.value(self.lists[0][-1]) if self.lists[0] else -1e8
        found = [p for p in self.pool if p["team_id"] and self.fits(p) and p["player_id"] not in self.gone | shown and (score := self.expected[p["player_id"]]) is not None and score >= least]
        return sorted(found, key=lambda p: (-self.expected[p["player_id"]], self.row[p["player_id"]]))

    @property
    def to_pick(self) -> list[dict]:
        """The list behind the yellow cells of my picks: whoever is on a team and not gone, ranked or not."""
        found = [p for p in self.pool if p["team_id"] and p["player_id"] not in self.gone]
        return sorted(found, key=lambda p: ((score := self.expected[p["player_id"]]) is None, -(score or 0), self.row[p["player_id"]]))

    def have(self, position: str) -> int:
        return sum(p["position"] == position for p in self.mine)

    def open_place(self, p: dict) -> bool:
        """Whether a player of this position fills one of my G, F or C places."""
        return p["position"] in tuple("GFC") and self.have(p["position"]) < self.places["GFC".index(p["position"])]

    @property
    def filled(self) -> list[int]:
        """Places of G, F, C, UTIL and the bench in use: the own position first, then UTIL, then the bench."""
        used = [min(self.have(position), n) for position, n in zip("GFC", self.places)]
        util = min(len(self.mine) - sum(used), self.places[3])
        return [*used, util, len(self.mine) - sum(used) - util]

    # The views
    def by_team(self) -> list[dict]:
        """The rows of Draft Teams: those I may still take from come first, then by the best player left. "top": one of the 20 best left."""
        top, found = {p["player_id"] for p in self.left[:20]}, []
        for n, team in enumerate(self.tables.get("Teams", [])):
            best = [p for p in self.left if p["team_id"] == team["team_id"]][:3]
            mine = [p for p in self.mine if p["team_id"] == team["team_id"]]
            found.append({"team": team, "mine": mine, "taken": self.on_team(self.others, team["team_id"]), "best": best, "top": [p["player_id"] in top for p in best],
                          "full": len(mine) >= self.most, "order": (len(mine) >= self.most, not best, self.rank[best[0]["player_id"]] if best else n)})
        return sorted(found, key=lambda r: r["order"])

    def at_position(self, position: str) -> list[dict]:
        """20 players of a position, and what is lost to the next one whom I may take."""
        everyone, found = [p for p in self.left if p["position"] == position], []
        for i, p in enumerate(everyone[:20]):
            later = next((q for q in everyone[i + 1:] if self.may(q)), None)
            found.append({"player": p, "step": self.value(p) - self.value(later) if later and self.may(p) else None})
        return found

    @property
    def newest(self) -> int:
        """The first of the four seasons of Draft History."""
        return self.now if any(season == self.now for _, season in self.year) else self.now - 1

    def history(self, p: dict) -> dict:
        """Points and share of games in four seasons: "–" for none. And which one is the best, and the share of all
        of them since the player's first."""
        first = min(season for i, season in self.year if i == p["player_id"])
        seasons, games, of = [], 0, 0
        for season in range(self.newest, self.newest - 4, -1):
            value = self.average(p, season)
            seasons.append((value, self.share(p, season)) if value is not None else ("–", 0) if season > first else ("–", "–"))
            if season >= first:
                games, of = games + self.games(p, season), of + self.team_games(p, season)
        enough = [v != "–" and share >= OFTEN - 1e-9 for v, share in seasons]
        most = max((v for (v, _), counts in zip(seasons, enough) if counts), default=None)
        return {"seasons": seasons, "best": [sum(enough) > 1 and counts and v == most for (v, _), counts in zip(seasons, enough)], "all": min(1.0, games / of)}

    def first_week(self) -> tuple[date | None, str]:
        """The Monday of Draft Nights, and why: typed, today, before the season or after it."""
        typed, days = self.picks.get("DraftDayPick"), sorted(g["game_date"] for g in self.schedule)
        if isinstance(typed, date):
            return monday(typed), "typed"
        if not days:
            return None, "none"
        if self.today > days[-1]:
            return monday(days[-1]) - timedelta(days=7), "after"
        return (monday(days[0]), "before") if self.today < days[0] else (monday(self.today), "today")

    def nights(self, p: dict, start: date) -> list[bool]:
        on = {g["game_date"] for g in self.schedule if p["team_id"] and p["team_id"] in (g["home_team_id"], g["away_team_id"])}
        return [start + timedelta(days=d) in on for d in range(14)]
