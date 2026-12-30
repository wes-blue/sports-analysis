"""What the designed tabs of the one workbook should show, calculated without their formulas.

Plain Python over the rows of the loaded tables. It shares no code with ``nflpipe.one_screens``: the texts, limits and places are
written down again from the design (``maintainer/research/4.0-ui/design.md``) and the approved mock-up. ``World.tabs`` returns, for one
choice in every yellow box, the expected value of each cell that holds a formula.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from statistics import mean, median

from nflpipe import tab_names                           # only the names of the tabs

NAMES = dict(zip("ARI ATL BAL BUF CAR CHI CIN CLE DAL DEN DET GB HOU IND JAX KC LA LAC LV MIA MIN NE NO NYG NYJ PHI PIT SEA SF TB TEN WAS".split(),
                 "Cardinals Falcons Ravens Bills Panthers Bears Bengals Browns Cowboys Broncos Lions Packers Texans Colts Jaguars Chiefs Rams Chargers Raiders "
                 "Dolphins Vikings Patriots Saints Giants Jets Eagles Steelers Seahawks 49ers Buccaneers Titans Commanders".split()))
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
PLURAL = {"QB": "Quarterbacks", "RB": "Running backs", "WR": "Wide receivers", "TE": "Tight ends", "K": "Kickers"}
STATISTICS = {                                           # label: column, in a sentence, positions
    "Passing yards": ("passing_yards", "passing yards", "QB"), "Passing touchdowns": ("passing_tds", "passing touchdowns", "QB"),
    "Completions": ("completions", "completions", "QB"), "Pass attempts": ("attempts", "pass attempts", "QB"),
    "Interceptions": ("passing_interceptions", "interceptions", "QB"), "Rushing yards": ("rushing_yards", "rushing yards", "QB RB WR TE"),
    "Carries": ("carries", "carries", "RB"), "Rushing touchdowns": ("rushing_tds", "rushing touchdowns", "QB RB"),
    "Receiving yards": ("receiving_yards", "receiving yards", "RB WR TE"), "Catches": ("receptions", "catches", "RB WR TE"),
    "Targets": ("targets", "targets", "RB WR TE"), "Receiving touchdowns": ("receiving_tds", "receiving touchdowns", "RB WR TE"),
    "Field goals made": ("fg_made", "field goals", "K"), "Extra points made": ("pat_made", "extra points", "K"),
    "Fantasy points": ("fantasy_points", "fantasy points", "QB RB WR TE K")}
SHOWN = ("this season - all games", "home games", "away games", "last 5 games", "last 3 games")
KICKOFF = "New kickoff rule in 2025: D/ST fantasy points are about half higher since then. "
PASSED = "This game's date has passed. The result is not in this copy."
CLICK = "Click the yellow box, then the small arrow."
DASH = "–"


def f1(x) -> str:
    """One decimal, half away from zero."""
    return str(Decimal(f"{x:.12g}").quantize(Decimal("0.1"), ROUND_HALF_UP)).replace("-0.0", "0.0")


def num(x) -> str:
    return f"{x:.12g}"


def plus(x) -> str:
    return ("+" if x > 0 else "") + num(x)


def nth(n: int) -> str:
    return f"{n}" + ("th" if 10 < n % 100 < 14 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


def few(n: int, limit: int = 5) -> str:
    return " (few)" if 0 < n < limit else ""


def games_(n: int) -> str:
    return f"{n} game" + "s" * (n != 1)


def avg(values):
    return mean(map(float, values))


def number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


NEXT = 9 + len(tab_names.GROUPS) + len(tab_names.ORDER) - 1             # Home: the coming games stand below the links, one row for each tab and each group


class World:
    def __init__(self, data: dict[str, list[list]], columns: dict[str, list[str]], today: date) -> None:
        rows = {t: [dict(zip(columns[t], r)) for r in data[t]] for t in data}
        self.today, self.upcoming = today, rows["Upcoming"]
        self.team_games = sorted(rows["TeamGames"], key=lambda g: (g["season"], g["week"]), reverse=True)
        self.of_team, self.of_player, self.seasons = defaultdict(list), defaultdict(list), defaultdict(list)
        for g in self.team_games:
            self.of_team[g["team"]].append(g)
        for g in sorted(rows["PlayerGames"], key=lambda g: (g["season"], g["week"]), reverse=True):
            self.of_player[g["player_id"]].append(g)
        for r in sorted(rows["PlayerSeasons"], key=lambda r: -r["season"]):
            self.seasons[r["player_id"]].append(r)
        self.ranks = {(r["season"], r["setting"], r["defense"], r["position"]): r for r in rows["DefenseRanks"]}
        self.ranked = defaultdict(int)
        for season, setting, _, position in self.ranks:
            self.ranked[season, setting] += position == "QB"
        self.met = defaultdict(list)                     # (team, opponent): games of skill players and kickers
        for games in self.of_player.values():
            if games[0]["position"] in PLURAL:
                for g in games:
                    self.met[g["team"], g["opponent"]].append(g)
        about = rows["About"][0]
        self.cur, self.week, self.last_day = about["data_season"], about["data_week"], about["last_gameday"]
        self.first = min(g["season"] for g in self.team_games)
        self.next_season = self.upcoming[0]["season"] if self.upcoming else 0
        self.live = self.next_season == self.cur
        early = self.week <= 4 and any(g["season"] == self.cur - 1 for g in self.team_games)
        self.base = self.cur - 1 if early else self.cur
        self.when = f"last season ({self.base})" if early else "this season" if self.live else f"season {self.cur}"
        self.ask = "last season" if early else "this season" if self.live else f"in {self.cur}"
        self.tag = "" if self.live and not early else f"{self.base}: "
        self.upto = f"Data up to week {self.week} of {self.cur}"

    # -- small pieces
    def day(self, d: date) -> str:
        return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"

    def wins(self, team: str) -> str:
        season = max(self.cur, self.next_season)
        results = [g["result"] for g in self.of_team[team] if g["season"] == season and g["season_type"] == "REG"]
        w, l, t = (results.count(x) for x in "WLT")
        return f"{w}{DASH}{l}" + (f"{DASH}{t}" if t else "")

    def coming(self, team: str) -> dict | None:
        return next((u for u in self.upcoming if team in (u["away"], u["home"])), None)

    def week_off(self, team: str) -> int:
        u = self.coming(team)
        if not u or u["week_no"] == 1 or self.upcoming[0]["season_type"] != "REG":
            return 0
        week = self.upcoming[0]["week"]
        return 0 if any(g["season"] == self.next_season and g["week"] == week for g in self.of_team[team]) else week

    def past(self, u: dict) -> bool:
        return u["gameday"] is not None and u["gameday"] < self.today

    def kickoff(self, u: dict) -> str:                   # "Fri Dec 25, 1:00 pm" -> "Fri Dec 25, 2026, 1:00 pm ET"
        head, comma, time = u["kickoff"].partition(", ")
        if not comma:                                    # no time yet, or no date
            return head
        return f"{head}, {u['gameday'].year}, {time} ET"

    def verdict(self, r: dict, setting: str, column: str = "fantasy_points") -> str:
        value, league, rank, teams = r[column], r[column + "_league"], r[column + "_rank"], self.ranked[r["season"], setting]
        place = lambda n, word: word if n == 1 else f"{nth(n)} {word}"
        if rank <= 8 and value >= league * 1.1 - 1e-9 and league > 0:
            return f"EASY ({place(rank, 'most')})"
        if rank > teams - 8 and value <= league * 0.9 + 1e-9:
            return f"HARD ({place(teams + 1 - rank, 'fewest')})"
        return f"average ({place(rank, 'most')})"

    def tabs(self, p) -> dict[str, dict[str, object]]:
        self.bets_game = None
        out = {"Home": self.home(), tab_names.MATCHUP: self.matchup(p), tab_names.PROPS_ONE: self.props(p), tab_names.BETS: self.bets(p), tab_names.HISTORY: self.players(p), tab_names.GLOSSARY: {
            "B2": "What the words mean\nIn alphabetical order"}}
        for tab, rows, columns in ((tab_names.MATCHUP, (*range(17, 29), *range(43, 47), *range(68, 80), *range(84, 95)), "QR"), (tab_names.BETS, range(42, 58), "QRST"), (tab_names.BETS, (10, 11, 12, 18, 24), "ST")):
            for r in rows:                               # hidden: numbers of games for the check marks and "(few)", and which records are green or red
                for c in columns:
                    out[tab].setdefault(f"{c}{r}", 0)
        return out

    # -- Home
    def home(self) -> dict[str, object]:
        out = {"B2": f"Look up NFL teams and players, 2017 to now\n{self.upto} ({self.day(self.last_day)}). More than 10 days old? Ask for a new copy."}
        if self.upcoming:
            u = self.upcoming[0]
            rounds = {"WC": "Wild card", "DIV": "Divisional", "CON": "Conf. final", "SB": "Super Bowl"}
            out[f"B{NEXT}"] = "Next games: " + rounds.get(u["game_type"], f"week {u['week']}")
        else:
            out[f"B{NEXT}"] = "No coming games in this copy"
        for r, u in enumerate([u for u in self.upcoming if u["week_no"] == 1], NEXT + 2):
            s, t = u["away_spread"], u["total_line"]
            out.update({f"B{r}": u["kickoff"], f"C{r}": f"{u['away']} v {u['home']} (neutral)" if u["neutral"] else f"{u['away']} at {u['home']}",
                        f"E{r}": self.wins(u["away"]), f"F{r}": self.wins(u["home"]),
                        f"G{r}": "not posted" if s is None else "even" if s == 0 else f"{u['away']} {num(s)}" if s < 0 else f"{u['home']} {num(-s)}",
                        f"H{r}": "not posted" if t is None else t, f"I{r}": "date has passed" if self.past(u) else ""})
        return out

    # -- Team Matchup
    def game(self, label) -> tuple[dict | None, str | None, str | None, bool]:
        """The coming game with this label, or the two teams that an old label names."""
        for u in self.upcoming:
            if u["game"] == label:
                return u, u["away"], u["home"], bool(u["neutral"])
        parts = str(label or "").split(" ")
        if len(parts) >= 3 and parts[1] in ("at", "v") and parts[0] in NAMES and parts[2] in NAMES:
            return None, parts[0], parts[2], parts[1] == "v"
        return None, None, None, " v " in str(label or "")

    def choice(self, p) -> tuple[int, dict | None, str | None, str | None, bool]:
        """State of Team Matchup, game, away team, home team, neutral site."""
        code = {f"{c} {n}".lower(): c for c, n in NAMES.items()}
        if str(p.game).lower() == "any two teams":
            a, h = (code.get(str(x or "").lower()) for x in (p.away, p.home))
            state = 2 if not a else 3 if not h else 4 if a == h else 5 if p.where not in ("Home team's stadium", "Neutral site") else 7
            return state, None, a, h, p.where == "Neutral site"
        u, a, h, neutral = self.game(p.game)
        return (1 if not (a and h) else 4 if a == h else 6 if u else 8), u, a, h, neutral

    def groups(self, a: str, h: str, neutral: bool, counted: str, bets: bool = False):
        """Label, games of the left team, games of the right team. ``counted``: the column that a game needs to count."""
        ga, gh = ([g for g in self.of_team[t] if g[counted] is not None] for t in (a, h))
        both = lambda test: ([g for g in ga if test(g)], [g for g in gh if test(g)])
        now = lambda g: g["season"] == self.cur
        kinds = [("at home", lambda g: g["venue"] == "Home"), ("away", lambda g: g["venue"] == "Away"), ("at a neutral site", lambda g: g["venue"] == "Neutral")]
        if bets:
            kinds += [("as the favorite", lambda g: g["spread"] < 0), ("as the underdog", lambda g: g["spread"] > 0)]
        year = "" if self.base == self.cur else f" ({self.base})"
        yield (f"This game: neutral site{year}" if neutral else f"This game: {a} away, {h} home{year}",
               [g for g in ga if g["season"] == self.base and g["venue"] == ("Neutral" if neutral else "Away")],
               [g for g in gh if g["season"] == self.base and g["venue"] == ("Neutral" if neutral else "Home")])
        yield (("This season" if self.live or not self.next_season else "Season") + f" ({self.cur})", *both(now))
        for text, test in kinds:
            yield ("   " + text, *both(lambda g: now(g) and test(g)))
        yield "Last 5 games", ga[:5], gh[:5]
        yield "Last 3 games", ga[:3], gh[:3]
        yield f"Since {self.first}", ga, gh
        for text, test in kinds:
            yield ("   " + text, *both(test))
        yield (f"   before {self.cur}", *both(lambda g: not now(g)))

    @staticmethod
    def counts(x: int, y: int, mark: bool = True) -> str:
        if x + y == 0:
            return "none"
        if not mark:
            return f"{x} / {y}"
        if x < 5 and y < 5:
            return f"{x} / {y} (few)"
        return f"{x}{' (few)' if x < 5 else ''} / {y}{' (few)' if y < 5 else ''}"

    @staticmethod
    def record(games) -> str:
        w, l, t = (sum(g["result"] == x for g in games) for x in "WLT")
        return f"{w}{DASH}{l}" + (f"{DASH}{t}" if t else "")

    def matchup(self, p) -> dict[str, object]:
        state, u, a, h, neutral = self.choice(p)
        own = str(p.game).lower() == "any two teams"
        out = {"C3": ("2  " if own else "") + "Away team", "E3": ("3  " if own else "") + "Home team", "G3": ("4  " if own else "") + "Where",
               "K3": "Yellow = your choice: click it, then the small arrow." + ("" if own else ' The grey boxes turn yellow after "Any two teams".'),
               "G6": self.when + ", unless it says otherwise", "B7": f"Who scores more {self.ask}?", "B9": "Lately?", "B10": "When these two met?", "B13": "Best player when they met?",
               "B96": f"7  Every meeting since {self.first}", "G40": f"averages since {self.first}, playoffs included"}
        out["K30"] = ("How to read this\nEASY (2nd most): only one team gives up more to this position.\nHARD (4th fewest): only three teams give up less.\n"
                      "EASY and HARD need a place among the first or last 8 of 32 teams and a difference of at least 10% from the average team.\n"
                      "D/ST: what the other team's defense and special teams score against this offense.\n\"Home games\": the home games of each team.\n" f"{self.base} regular season.")
        points_note = ('"Allowed": the lower number is better.\n✓ appears from a difference of 1 point, and only with 5 games or more.\n"Last 5" and "Last 3" can reach back into last season.\n'
                       "Playoff games count. A neutral-site game is not a home or an away game.")
        meeting_note = 'Every single meeting is listed at the bottom of this tab ("All meetings").\n✓ appears from a difference of 5 fantasy points, and only with 3 meetings or more.'
        if state < 6:
            out["B2"] = {1: "Choose a game in the yellow box", 2: "Choose the away team in box 2", 3: "Choose the home team in box 3", 4: "Choose two different teams",
                         5: "Choose in box 4 where they play"}[state] + "\n" + CLICK
            out.update({"B29": "2  Which positions have it easy?", "B40": "3  When they met", "D41": "Score", "D98": "Score", "K15": points_note, "K41": meeting_note})
            return out
        name = f"{a} v {h}" if neutral else f"{a} at {h}"
        wins = f" · Records: {a} {self.wins(a)}, {h} {self.wins(h)}"
        out["B2"] = {6: lambda: f"{name}{' (neutral)' if neutral else ''} · {self.kickoff(u)}{wins}\n{PASSED if self.past(u) else self.upto}",
                     7: lambda: f"{name} · your own pairing{wins} this season\n{self.upto}",
                     8: lambda: f"{name} · no longer in the list of coming games\nIt has been played, or it was moved. Choose another game in the yellow box."}[state]()
        out["B29"] = "2  Which positions have it easy?" if str(p.show or "").lower() in SHOWN else "2  Choose what to show in the box →"
        out["K15"] = f"How to read this\nThe two teams are always next to each other: {a} left, {h} right.\n" + points_note
        for r in (17, 67, 83):
            for c, t in zip("CDEFGH", (a, h) * 3):
                out[f"{c}{r - 1}" if r == 17 else f"{c}{r}"] = t
        for r in (42, 99):
            for c, t in zip("EFGH", (a, h, a, h)):
                out[f"{c}{r}"] = t

        # 1 and 5
        mix = self.first < 2025 <= self.cur
        for top, counted, columns in ((17, "points_for", (None, "points_for", "points_against")), (68, "fp_off", ("fp_off", "fpa_off", "fp_dst"))):
            for i, (label, x, y) in enumerate(self.groups(a, h, neutral, counted)):
                r = top + i
                out[f"B{r}"], out[f"I{r}"] = label, self.counts(len(x), len(y), label != "Last 3 games")
                out[f"Q{r}"], out[f"R{r}"] = len(x), len(y)
                for column, pair in zip(columns, ("CD", "EF", "GH")):
                    for c, games in zip(pair, (x, y)):
                        out[f"{c}{r}"] = DASH if not games else self.record(games) if column is None else avg(g[column] for g in games)
        if mix:
            out["B80"] = KICKOFF + "Rows that mix seasons are not comparable with this season."
            out["B95"] = KICKOFF + "Do not compare 2025 and later with earlier seasons."

        # 6
        for i, season in enumerate(range(self.cur, self.first - 1, -1)):
            r = 84 + i
            x, y = ([g for g in self.of_team[t] if g["season"] == season and g["fp_off"] is not None] for t in (a, h))
            out[f"B{r}"], out[f"I{r}"] = season, self.counts(len(x), len(y))
            out[f"Q{r}"], out[f"R{r}"] = len(x), len(y)
            for column, pair in zip(("fp_off", "fpa_off", "fp_dst"), ("CD", "EF", "GH")):
                for c, games in zip(pair, (x, y)):
                    out[f"{c}{r}"] = avg(g[column] for g in games) if games else DASH

        # 2
        setting = {"this season - all games": "all", "home games": "home", "away games": "away", "last 5 games": "last 5", "last 3 games": "last 3"}.get(str(p.show or "").lower())
        out.update({"D30": f"When {a} has the ball", "G30": f"When {h} has the ball", "D31": f"{a} scores", "E31": f"{h} gives up", "F31": f"{h} defense is",
                    "G31": f"{h} scores", "H31": f"{a} gives up", "I31": f"{a} defense is"})
        own_games = {}
        for t in (a, h):
            games = [g for g in self.of_team[t] if g["season"] == self.base and g["season_type"] == "REG" and g["fp_off"] is not None]
            own_games[t] = {"all": games, "home": [g for g in games if g["venue"] == "Home"], "away": [g for g in games if g["venue"] == "Away"],
                            "last 5": games[:5], "last 3": games[:3], None: []}[setting]
        for r, position in enumerate((*PLURAL, "OFF", "DST", "ALL"), 32):
            columns = {"OFF": ["fp_off"], "DST": ["fp_dst"], "ALL": ["fp_off", "fp_dst"]}.get(position, ["fp_" + position.lower()])
            found = [self.ranks.get((self.base, setting, t, position)) for t in (h, a)]
            out[f"C{r}"] = next((x["fantasy_points_league"] for x in found if x), DASH)
            for (c, d, e), t, rank in zip(("DEF", "GHI"), (a, h), found):
                games = own_games[t]
                out[f"{c}{r}"] = sum(avg(g[x] for g in games) for x in columns) if games else DASH
                out[f"{d}{r}"], out[f"{e}{r}"] = (rank["fantasy_points"], self.verdict(rank, setting)) if rank else (DASH, DASH)

        # 3 and 7
        met = [g for g in self.of_team[a] if g["opponent"] == h]
        scored = [g for g in met if g["points_for"] is not None]
        with_fp = [g for g in met if g["fp_off"] is not None]
        out.update({"B40": f"3  When {a} and {h} met", "D41": f"Score\n{a}{DASH}{h}", "D98": f"Score\n{a}{DASH}{h}"})
        missing = len(scored) - len(with_fp)
        out["K41"] = meeting_note + (f"\n{missing} meeting{' has' if missing == 1 else 's have'} a score but no player statistics yet." if missing > 0 else "")
        for r, (label, venue) in enumerate((("All meetings", None), (f"   at {h}", "Away"), (f"   at {a}", "Home"), ("   at a neutral site", "Neutral")), 43):
            x = [g for g in scored if venue in (None, g["venue"])]
            y = [g for g in with_fp if venue in (None, g["venue"])]
            out[f"Q{r}"], out[f"R{r}"] = len(x), len(y)
            w, l, t = (sum(g["result"] == k for g in x) for k in "WLT")
            out.update({f"B{r}": label, f"C{r}": f"{a} {w}, {h} {l}" + (f", tie {t}" if t else "") if x else DASH, f"I{r}": f"{len(x)}{few(len(x), 3)}" if x else "none",
                        f"D{r}": f"{f1(avg(g['points_for'] for g in x))}{DASH}{f1(avg(g['points_against'] for g in x))}" if x else DASH})
            for c, column in zip("EFGH", ("fp_off", "fpa_off", "fp_dst", "fpa_dst")):
                out[f"{c}{r}"] = avg(g[column] for g in y) if y else DASH
        eras = {g["season"] >= 2025 for g in met if g["fp_dst"] is not None}
        note = KICKOFF + "Rows that mix seasons are not comparable with this season."
        if len(eras) == 2:
            out["B47"] = out["B97"] = note
        elif not scored:
            out["B97"] = f"These two teams have not met since {self.first}."
        for r, g in enumerate(met, 100):
            m = g["margin"]
            out.update({f"B{r}": f"{self.day(g['gameday'])} · {self.round(g)}", f"C{r}": "no score yet" if m is None else "Tie" if m == 0 else f"{a if m > 0 else h} by {abs(m)}",
                        f"D{r}": DASH if m is None else f"{g['points_for']}{DASH}{g['points_against']}", f"I{r}": {"Neutral": "neutral site", "Home": a, "Away": h}[g["venue"]]})
            for c, column in zip("EFGH", ("fp_off", "fpa_off", "fp_dst", "fpa_dst")):
                out[f"{c}{r}"] = DASH if g[column] is None else g[column]

        # 4
        out.update({"C49": f"{a} players", "F49": f"{h} players"})
        best = []
        for side, (t, o, name_at, mean_at) in enumerate(((a, h, "C", "E"), (h, a, "F", "H"))):
            totals = defaultdict(list)
            for g in self.met[t, o]:
                totals[g["player_id"]].append(g)
            for i, position in enumerate(PLURAL):
                group = [(sum(float(g["fantasy_points"]) for g in games), pid, games) for pid, games in totals.items() if games[0]["position"] == position]
                group.sort(key=lambda x: (-round(x[0], 2), x[1]))
                for n in range(3):
                    r = 50 + 3 * i + n
                    if n >= len(group) or not scored:
                        out[f"{name_at}{r}"] = DASH
                        continue
                    total, pid, games = group[n]
                    out[f"{name_at}{r}"] = self.of_player[pid][0]["player"]
                    out[f"{mean_at}{r}"] = f"{f1(total / len(games))} ({len(games)}{', few' if len(games) < 3 else ''})"
                    best.append((-round(total, 2), side, i, n, pid, len(games), t))

        # the short version
        def compare(row: int, x: list, y: list, basis: str) -> None:
            out[f"H{row}"] = basis
            if not x or not y:
                out[f"C{row}"], out[f"E{row}"] = DASH, f"{a if not x else h} has no such game yet."
                return
            s, t = (avg(g["points_for"] for g in z) for z in (x, y))
            if f1(s) == f1(t):
                out[f"C{row}"], out[f"E{row}"] = "Even", f"Both score {f1(s)} points a game."
            else:
                out[f"C{row}"] = a if s > t else h
                out[f"E{row}"] = f"{f1(max(s, t))} points a game. {h if s > t else a} scores {f1(min(s, t))}."
        ga, gh = ([g for g in self.of_team[t] if g["points_for"] is not None] for t in (a, h))
        warn = lambda x, y: " (few)" if x and y and min(len(x), len(y)) < 5 else ""
        x, y = ([g for g in z if g["season"] == self.base] for z in (ga, gh))
        compare(7, x, y, f"{self.tag}{len(x)} and {len(y)} games{warn(x, y)}")
        x, y = ([g for g in z if g["season"] == self.base and g["venue"] == ("Neutral" if neutral else v)] for z, v in ((ga, "Away"), (gh, "Home")))
        out["B8"] = "And at a neutral site?" if neutral else f"And with {h} at home?"
        compare(8, x, y, self.tag + (f"{len(x)} and {len(y)} games" if neutral else f"{len(x)} away, {len(y)} home games") + warn(x, y))
        compare(9, ga[:5], gh[:5], "last 5 games each" if min(len(ga), len(gh)) >= 5 else f"{len(ga)} and {len(gh)} games{warn(ga, gh)}")
        w, l = (sum(g["result"] == k for g in scored) for k in "WL")
        n = len(scored)
        out["C10"] = "They did not meet" if not n else f"Even: {w} win{'s' * (w != 1)} each" if w == l else f"{a if w > l else h} won {max(w, l)} of {n}"
        out["E10"] = f"Average score: {a} {f1(avg(g['points_for'] for g in scored))}, {h} {f1(avg(g['points_against'] for g in scored))}." if n else f"No meeting since {self.first}."
        out["H10"] = f"{games_(n)} since {self.first}{few(n, 3)}" if n else ""
        for r, own_team, other in ((11, a, h), (12, h, a)):
            out[f"B{r}"] = f"Easiest spot for {own_team}?"
            count = sum(g["season"] == self.base and g["season_type"] == "REG" and g["fp_off"] is not None for g in self.of_team[other])
            out[f"H{r}"] = f"{self.when}, {games_(count)}{few(count)}"
            spots = [(x["fantasy_points_rank"], i, k, x) for i, k in enumerate(("QB", "RB", "WR", "TE")) if (x := self.ranks.get((self.base, "all", other, k)))]
            spots = [s for s in spots if self.verdict(s[3], "all").startswith("EASY")]
            if not spots:
                out[f"C{r}"], out[f"E{r}"] = "None", f"{other} is average or hard against QB, RB, WR and TE."
                continue
            rank, _, k, x = min(spots)
            five = self.ranks.get((self.base, "last 5", other, k))
            lately = self.verdict(five, "last 5") if five else ""
            out[f"C{r}"] = f"{own_team} {PLURAL[k].lower()}"
            out[f"E{r}"] = (f"{other} gives up {f1(x['fantasy_points'])} fantasy points a game to them, {'most' if rank == 1 else nth(rank) + ' most'} of {self.ranked[self.base, 'all']}."
                            + ("" if not lately or lately.startswith("EASY") else f" Last 5 games: {lately}."))
        if best and scored:
            total, _, _, _, pid, n, t = min(best)
            out.update({"C13": f"{self.of_player[pid][0]['player']} ({t})", "E13": f"{f1(-total)} fantasy points in all.", "H13": f"{games_(n)} since {self.first}{few(n, 3)}"})
        else:
            out["C13"] = DASH
        return out

    def round(self, g: dict) -> str:
        return {"WC": "Wild card", "DIV": "Divisional", "CON": "Conf. final", "SB": "Super Bowl"}.get(g["game_type"], f"Week {g['week']}")

    # -- Game Bets
    def bets(self, p) -> dict[str, object]:
        same = str(p.bet_game or "").lower() == f"Same game as on {tab_names.MATCHUP}".lower()
        if same:
            state, u, a, h, neutral = self.choice(p)
            state = 2 if state < 6 else {6: 3, 7: 4, 8: 5}[state]
        else:
            u, a, h, neutral = self.game(p.bet_game)
            state = 1 if not (a and h) or a == h else 3 if u else 5
        season = f"Last season ({self.base})" if self.base != self.cur else "This season" if self.live or not self.next_season else f"Season {self.cur}"
        since = f"since {self.first}, newest first"
        out = {"F4": f"It starts with the game you chose on {tab_names.MATCHUP}." if same else f'To follow {tab_names.MATCHUP} again, choose "Same game as on {tab_names.MATCHUP}".',
               "G10": season, "I23": since, "I33": self.when + ", unless it says otherwise", "I75": since}
        if state < 3:
            out.update({"B2": ("Choose a game in the yellow box" if state == 1 else f"Choose a game on {tab_names.MATCHUP}, or one here") + "\n" + CLICK, "B6": "Away team", "G6": "at", "K6": "Home team",
                        "G11": "In this game's setting", "G15": "Went over this game's line", "F25": "Score", "B37": "How often did they win?", "B75": "8  Every meeting", "F77": "Score", "G77": "Spread"})
            return out
        name = f"{a} v {h}" if neutral else f"{a} at {h}"
        spread, total = (u["away_spread"], u["total_line"]) if u else (None, None)
        spreads = f"{a} {plus(spread)}, {h} {plus(-spread)}" if spread is not None else ""
        time = f"{u['kickoff']}{' ET' if ',' in u['kickoff'] else ''}" if u else ""
        if state == 3:
            line = "no spread posted yet" if spread is None else "no favorite (spread 0)" if spread == 0 else f"spread {spreads}"
            line += " · " + ("no over/under posted yet" if total is None else f"over/under {num(total)}")
            out["B2"] = f"{name} · {line} · {time}\n{PASSED if self.past(u) else self.upto}"
        elif state == 4:
            out["B2"] = f"{name} · your own pairing on {tab_names.MATCHUP}, so there is no line\n{self.upto}"
        else:
            out["B2"] = f"{name} · no longer in the list of coming games\nIt has been played, or it was moved. Choose another game."
        out.update({"B6": f"{a} {NAMES[a]}".upper(), "K6": f"{h} {NAMES[h]}".upper(),
                    "G6": ("v (neutral site)" if neutral else "at") + "\n" + {3: time, 4: "your own pairing", 5: "not in the list of coming games"}[state]})
        whole = lambda x: x == int(x)
        returned = lambda x: f" (exactly {num(x)}: bet returned)" if whole(x) else ""
        for c, own in (("B", spread), ("K", None if spread is None else -spread)):
            out[c + "7"] = DASH if own is None else plus(own)
            out[c + "8"] = self.what_beats(own) if own is not None else "no spread posted yet" if u else "only coming games have a line"
        out["G8"] = ("No over/under posted yet" if u else "No over/under") if total is None else f"Over/under {num(total)}: over is {int(total) + 1} or more points{returned(total)}"

        # the answers on top
        won = lambda games, what="yes", column="beat_spread": sum(g[column] == what for g in games)
        few = lambda games, limit=5: " (few)" if len(games) < limit else ""
        lined = {t: [g for g in self.of_team[t] if g["margin_v_spread"] is not None] for t in (a, h)}
        played = {t: [g for g in self.of_team[t] if g["season"] == self.base and g["margin"] is not None] for t in (a, h)}

        def judged(games: list, limit: int = 5) -> int:
            """1 green, -1 red, 2 few games, 0 nothing."""
            decided = [g for g in games if g["beat_spread"] != "push"]
            if not games or len(games) < limit:
                return 2 if games else 0
            share = Fraction(won(games), len(decided)) if len(decided) >= 10 else Fraction(1, 2)
            return 1 if share > Fraction(6, 10) else -1 if share < Fraction(4, 10) else 0

        def beaten(r: int, x: list, y: list, words: str = "", limit: int = 5) -> None:
            for c, hidden, games in (("B", "S", x), ("K", "T", y)):
                out[f"{hidden}{r}"] = judged(games, limit)
                out[f"{c}{r}"] = {1: "✓ ", -1: "✗ "}.get(judged(games, limit), "") + f"{won(games)} of {len(games)}{words}{few(games, limit)}" if games else DASH
        x, y = ([g for g in lined[t] if g["season"] == self.base] for t in (a, h))
        beaten(10, x, y)
        out["G11"] = "Both at a neutral site" if neutral else f"{a} away, {h} at home"
        beaten(11, [g for g in x if g["venue"] == ("Neutral" if neutral else "Away")], [g for g in y if g["venue"] == ("Neutral" if neutral else "Home")])
        beaten(12, lined[a][:5], lined[h][:5])
        both = lambda games: [g for g in games if g["total_points"] is not None and g["total_line"] is not None]
        out["G15"] = "Went over this game's line" if total is None else f"Went over {num(total)}, this game's line"
        for c, t in (("B", a), ("K", h)):
            games = both(g for g in self.of_team[t] if g["season"] == self.base)
            out[f"{c}14"] = f"{sum(g['total_points'] > g['total_line'] for g in games)} of {len(games)}{few(games)}" if games else DASH
            out[f"{c}15"] = f"{sum(g['total_points'] > total for g in played[t])} of {len(played[t])}{few(played[t])}" if played[t] and total is not None else DASH
            out[f"{c}16"] = f1(avg(g["total_points"] for g in played[t])) if played[t] else DASH
        beaten(18, lined[a][:10], lined[h][:10], " beat the spread")
        for t, columns in ((a, "BCDEF"), (h, "KLMNO")):
            for i, g in enumerate(self.of_team[t][:10]):
                c, r = columns[i % 5], i // 5
                against = g["margin"] + g["spread"] if g["margin"] is not None and g["spread"] is not None else None
                out[f"{c}{19 + r}"] = ("– " if against is None else "✓ " if against > 0 else "✗ " if against < 0 else "= ") + g["opponent"]
                more = g["total_points"] - g["total_line"] if g["total_points"] is not None and g["total_line"] is not None else None
                out[f"{c}{21 + r}"] = "no line" if g["total_line"] is None else ("– " if more is None else "▲ " if more > 0 else "▼ " if more < 0 else "= ") + num(g["total_line"])
        met = [g for g in self.of_team[a] if g["opponent"] == h]
        beaten(24, [g for g in met if g["margin_v_spread"] is not None], [g for g in self.of_team[h] if g["opponent"] == a and g["margin_v_spread"] is not None], " beat the spread", 3)
        ties = won(met, "T", "result")
        out["G24"] = (f"{a} won {won(met, 'W', 'result')}, {h} {won(met, 'L', 'result')}{f', tie {ties}' if ties else ''}. Over: {won(both(met), 'over', 'over_under')} of {len(both(met))}"
                      if met else f"They have not met since {self.first}")
        winner = lambda m: "no score yet" if m is None else "Tie" if m == 0 else f"{a if m > 0 else h} by {abs(m)}"
        points = lambda g: DASH if g["margin"] is None else f"{g['points_for']}{DASH}{g['points_against']}"
        out["F25"] = out["F77"] = f"Score\n{a}{DASH}{h}"
        for r, g in enumerate(met[:5], 26):
            s, m, better = g["spread"], g["margin"], {"yes": a, "no": h, "push": "push"}.get(g["beat_spread"], DASH)
            favorite = None if not s else a if s < 0 else h
            covered = DASH if s is None or m is None else "no favorite" if s == 0 else {0: "= push", 1: "✓ yes", -1: "✗ no"}[(lambda x: (x > 0) - (x < 0))((m if favorite == a else -m) - abs(s))]
            out.update({f"B{r}": self.day(g["gameday"]), f"D{r}": winner(m), f"F{r}": points(g), f"G{r}": "no line" if s is None else f"{favorite} by {num(abs(s))}" if favorite else "none", f"I{r}": covered,
                        f"K{r}": better, f"M{r}": "no line" if g["total_line"] is None else g["total_line"], f"N{r}": DASH if g["total_points"] is None else g["total_points"],
                        f"O{r}": {"over": "▲ over", "under": "▼ under", "push": "= push"}.get(g["over_under"], DASH)})

        # 5
        posted = "line at the last data update"
        if spread is None:
            out.update({"E34": "No spread", "H34": "No spread was posted yet." if u else "This workbook only has lines for coming games."})
        elif spread == 0:
            out.update({"E34": "No favorite", "H34": "The spread is 0: whoever wins, beats it.", "M34": posted})
        else:
            by, favorite = int(abs(spread)) + 1, a if spread < 0 else h
            out.update({"E34": spreads, "M34": posted, "H34": f"{favorite} is the favorite and beats the spread by winning by {by} or more."
                        + (f" By exactly {num(abs(spread))}, the bet is returned." if whole(spread) else "")})
        if total is None:
            out.update({"E35": "No over/under", "H35": "No over/under was posted yet." if u else "This workbook only has lines for coming games."})
        else:
            out.update({"E35": num(total), "M35": posted, "H35": f"Over: both teams together score {int(total) + 1} or more. Under: {int(total) - whole(total)} or fewer."
                        + (f" By exactly {num(total)}, the bet is returned." if whole(total) else "")})
        if u:
            opener = any(not [g for g in self.of_team[t] if g["season"] == u["season"]] for t in (a, h))
            days = ["?" if x is None else x - 1 for x in (u["away_rest"], u["home_rest"])]
            roof = {"outdoors": "The game is outdoors.", "dome": "The game is indoors.", "closed": "The roof is closed.", "open": "The roof is open."}.get(u["roof"], "Roof open or closed: not known yet.")
            out.update({"E36": "First game of the season" if opener else f"{days[0]} and {days[1]} full days off", "H36": ("" if opener else f"{a} {days[0]}, {h} {days[1]}. ") + roof, "M36": "this game"})
        else:
            out.update({"E36": DASH, "H36": "Only known for coming games."})
        out["M37"] = f"{self.when}, any opponent" + (" (few)" if min(map(len, played.values())) < 5 else "")
        if not spread:
            wins = lambda t: f"{t} won {sum(g['margin'] > 0 for g in played[t])} of {len(played[t])}"
            out.update({"B37": "How often did they win?", "E37": wins(a), "H37": wins(h) + "."})
        else:
            other = h if favorite == a else a
            out.update({"B37": f"Do they win or lose by {by} or more?", "E37": f"{favorite} won by {by}+ in {sum(g['margin'] >= by for g in played[favorite])} of {len(played[favorite])}",
                        "H37": f"{other} lost by {by} or more in {sum(g['margin'] <= -by for g in played[other])} of {len(played[other])}."})

        # 6
        out.update({c + "41": t for c, t in zip("EFGIKL", (a, h) * 3)})
        for r, (label, x, y) in enumerate(self.groups(a, h, neutral, "margin_v_spread", bets=True), 42):
            out[f"B{r}"], out[f"M{r}"] = label, self.counts(len(x), len(y), label != "Last 3 games")
            for games, (beat, over, gap, n, mark) in ((x, "EGKQS"), (y, "FILRT")):
                out[f"{n}{r}"] = len(games)
                state = judged(games)
                out[f"{mark}{r}"] = 0 if state == 2 and label == "Last 3 games" else state
                out[f"{beat}{r}"] = f"{won(games)} of {len(games)}" if games else DASH
                out[f"{over}{r}"] = f"{won(both(games), 'over', 'over_under')} of {len(both(games))}" if both(games) else DASH
                out[f"{gap}{r}"] = float(f1(avg(g["margin_v_spread"] for g in games))) if games else DASH

        # 7
        out.update({"B61": f"{a} {NAMES[a]}", "K61": f"{h} {NAMES[h]}"})
        for t, cells in ((a, "BDF"), (h, "KMO")):
            for i in range(10):
                r = 63 + i
                if i >= len(self.of_team[t]):
                    out.update({f"{c}{r}": DASH for c in cells})
                    continue
                g = self.of_team[t][i]
                out[f"{cells[0]}{r}"] = ("at " if g["venue"] == "Away" else "v ") + g["opponent"] + ("" if g["margin"] is None else f" {g['points_for']}{DASH}{g['points_against']}")
                out[f"{cells[1]}{r}"] = "no line" if g["spread"] is None else plus(g["spread"]) + (f", {g['beat_spread']}" if g["beat_spread"] else "")
                out[f"{cells[2]}{r}"] = "no line" if g["total_line"] is None else f"{g['over_under'] or 'line'} {num(g['total_line'])}"

        # 8
        n = len(met)
        out.update({"B75": f"8  Every time {a} and {h} met", "G77": f"{a} spread"})
        out["B76"] = f"These two teams have not met since {self.first}." if not n else f"Only {n} meeting{'s' * (n > 1)} since {self.first} (few): too few to say anything." if n < 3 else ""
        for r, g in enumerate(met, 78):
            out.update({f"B{r}": f"{self.day(g['gameday'])} · {self.round(g)}", f"E{r}": winner(g["margin"]), f"F{r}": points(g), f"G{r}": "no line" if g["spread"] is None else plus(g["spread"]),
                        f"I{r}": {"yes": a, "no": h, "push": "push"}.get(g["beat_spread"], DASH), f"K{r}": "no line" if g["total_line"] is None else g["total_line"],
                        f"M{r}": DASH if g["total_points"] is None else g["total_points"], f"O{r}": g["over_under"] or DASH})
        return out

    @staticmethod
    def what_beats(own: float) -> str:
        """In words, found by trying every margin from a loss by 60 to a win by 60: which ones beat this spread?"""
        beat = [m for m in range(-60, 61) if m + own > 0]
        least = beat[0]
        if own == 0:
            return "beats it by winning"
        text = f"beats it by winning by {least} or more" if own < 0 else "beats it with a win or a tie" if least == 0 else f"beats it by losing by {-least} or less, or winning"
        return text + (f" (exactly {num(abs(own))}: bet returned)" if own == int(own) else "")

    # -- Props 1 Player
    def squad(self, team: str) -> list[tuple[str, dict]]:
        """(label, latest season) of the players whose latest team it is, with a game in the season of the short version or later."""
        rows = [s[0] for s in self.seasons.values() if s[0]["team"] == team and s[0]["season"] >= self.base and s[0]["position"] in PLURAL]
        rows.sort(key=lambda s: (list(PLURAL).index(s["position"]), -s["season"], s["rank_at_position"]))
        return [(f"{s['player']} ({s['position']})", s) for s in rows]

    def missed(self, team: str, last: dict) -> int:
        """Games of the team after this one, of which the player statistics are known."""
        return sum((g["season"], g["week"]) > (last["season"], last["week"]) and g["fp_off"] is not None for g in self.of_team[team])

    def pending(self, team: str, last: dict) -> str:
        new = self.of_team[team][0]
        waits = last["season"] == self.cur and new["points_for"] is not None and new["fp_off"] is None and (new["season"], new["week"]) != (last["season"], last["week"])
        return f" (week {new['week']} statistics not in yet)" if waits else ""

    def props(self, p) -> dict[str, object]:
        code = {f"{c} {n}".lower(): c for c, n in NAMES.items()}
        team = code.get(str(p.prop_team or "").lower())
        found = next((s for label, s in self.squad(team) if label.lower() == str(p.prop_player or "").lower()), None) if team else None
        stat = next(((k, *v) for k, v in STATISTICS.items() if k.lower() == str(p.prop_stat or "").lower() and found and found["position"] in v[2].split()), None)
        line = p.prop_line
        out = {"G6": self.when + ", unless it says otherwise", "B8": "Lately?", "D26": f"since {self.first}", "F26": f"since {self.first}", "H26": f"since {self.first}",
               "C26": self.cur, "E26": self.cur, "G26": self.cur, "I25": "Middle game this season" if self.live else f"Middle game in {self.cur}", "G64": f"since {self.first}, newest first",
               "C38": "Games", "E38": "Average team"}
        for r in (43, 65):
            out.update({f"B{r}": "Game", f"C{r}": "Teams", f"I{r}": "Fantasy points"})
        beside = {"QB": ("Pass attempts", "Completions", "Touchdowns"), "RB": ("Carries", "Catches", "Touchdowns"), "WR": ("Targets", "Catches", "Touchdowns"),
                  "TE": ("Targets", "Catches", "Touchdowns"), "K": ("Field goals made", "Field goals missed", "Extra points made")}
        if found:
            for r in (43, 65):
                out.update({f"{c}{r}": t for c, t in zip("FGH", beside[found["position"]])})
        if not stat:
            bar = ("Choose his team in box 1" if not team else (f"{p.prop_player} is not in the list of {p.prop_team}: choose a player in box 2" if p.prop_player else "Choose a player in box 2")
                   if not found else f"Choose in box 3 what to count for {found['player']}")
            usable = number(line) and line >= 0
            say = num(line) if usable else "your line"
            out.update({"B2": bar + "\n" + CLICK, "B7": f"How often over {say}?", "B9": "At home or away?", "B10": "Against the next opponent?", "B11": "Is the opponent easy?", "F5": "Opponent",
                        "C25": f"Over {say}", "E25": f"Under {say}", "B37": "2  Is the opponent easy?", "B38": "Which opponent games", "D38": "opponent gives up", "F38": "opponent defense is",
                        "B64": "4  Every game against the opponent"})
            for r in (43, 65):
                out.update({f"D{r}": "Statistic", f"E{r}": f"Against {say}"})
            return out
        label, column, noun, _ = stat
        name, position, games = found["player"], found["position"], self.of_player[found["player_id"]]
        values = lambda gs: [float(g[column]) for g in gs]
        base = [g for g in games if g["season"] == self.base]
        typical = avg(values(base or games))
        state = "none" if line in (None, "") else "wrong" if not number(line) or line < 0 else "ask" if (line > 2 * typical or line < typical / 2) and abs(line - typical) > 2 else "ok"
        ok, say = state == "ok", num(line) if state == "ok" else "your line"

        # opponent, game and place
        u = self.coming(team)
        following = str(p.prop_opponent or "").lower() == "next opponent"
        after = (u["away"] if u["home"] == team else u["home"]) if u else None
        opp = after if following else code.get(str(p.prop_opponent or "").lower())
        opp = None if opp == team else opp
        if not opp or opp != after:
            u = None
        meeting = next((x for x in self.upcoming if {x["home"], x["away"]} == {team, opp}), None)      # the first one: they can meet twice
        place = "" if not meeting else "Neutral" if meeting["neutral"] else "Home" if meeting["home"] == team else "Away"
        where = {"Home": "at home", "Away": "away", "Neutral": "at a neutral site", "": ""}[place]
        bar = {"none": f"{name}, {noun}, no line typed: averages only", "wrong": "Box 4 needs a number, for example 99.5", "ask": f"Is {line if not number(line) else num(line)} still the right line for {noun}?",
               "ok": f"{name}, {noun}, your line: {say}"}[state]
        latest = games[0]
        if state == "ask":
            second = f"His average is {f1(typical)}. Type the line from your betting app into box 4."
        else:
            if not opp:
                second = f"No coming game of {team} in this copy" if following else "Choose another opponent in box 5"
            else:
                second = f"{team} {'at' if place == 'Away' else 'v'} {opp}" + (f" {where}" if place in ("Home", "Neutral") else "")
                second += (f", {self.kickoff(u)}" + (" (date has passed)" if self.past(u) else "")) if u else ", later this season" if place else ", no such game planned"
            off = self.week_off(team)
            when = f"week {latest['week']}" + ("" if latest["season"] == self.cur else f" of {latest['season']}") + self.pending(team, latest)
            second += f" · Week off: week {off}" if off else ""
            second = f"Has not played since {when} · {second}" if self.live and self.missed(team, latest) >= 3 else f"{second} · Last played: {when}"
        out["B2"] = bar + "\n" + second

        # the short version
        def answer(r: int, gs: list, basis: str, none: str = "", last: bool = False) -> None:
            n = len(gs)
            if not n:
                out.update({f"C{r}": DASH, f"E{r}": none, f"H{r}": ""})
                return
            v = values(gs)
            hits = sum(x > line for x in v) if ok else 0
            out[f"C{r}"] = f"Over in {hits} of " + (f"the last {n}" if last else games_(n)) if ok else f"{f1(avg(v))} {noun} a game"
            out[f"E{r}"], out[f"H{r}"] = (f"Average {f1(avg(v))}. " if ok else "") + f"Middle game {f1(median(v))}.", basis + few(n)
        out.update({"B7": f"How often over {say}?" if ok else "His average?", "B9": f"{where[0].upper()}{where[1:]}, like this game?" if where else "At home or away?", "B10": f"Against {opp}?" if opp else "Against the next opponent?"})
        answer(7, base, self.when, f"He has not played yet in {self.base}.")
        five = games[:5]
        old, new = five[-1], five[0]
        answer(8, five, (f"week {new['week']}" if len(games) == 1 else f"weeks {old['week']} to {new['week']}") + ("" if new["season"] == self.cur else f" of {new['season']}") if old["season"] == new["season"]
               else f"{old['season']} week {old['week']} to {new['season']} week {new['week']}", last=True)
        answer(9, [g for g in base if place and g["venue"] == place], self.when, "No such game planned." if not place else f"No game {where} in {self.base}.")
        for venue, words in (("Home", "At home"), ("Away", "Away")):
            if venue != place:
                v = values([g for g in base if g["venue"] == venue])
                out["E9"] += f" {words}: " + ("no game" if not v else (f"over in {sum(x > line for x in v)} of {len(v)}" if ok else f"{f1(avg(v))} a game") + few(len(v))) + "."
        faced = [g for g in games if opp and g["opponent"] == opp]
        answer(10, faced, f"since {faced[-1]['season'] if faced else ''}, playoffs included", f"No game against {opp} since {self.first}." if opp else "No opponent chosen or known.")
        ranks = [(s, self.ranks.get((self.base, s, opp, position))) for s in ({"Home": "away", "Away": "home"}.get(place, "none"), "all", "last 5")]
        verdicts = [self.verdict(x, s, column) if x else DASH for s, x in ranks]
        out["B11"] = easy = f"Is {opp} easy for {PLURAL[position].lower()}?" if opp else "Is the opponent easy?"
        out["C11"] = verdicts[1]
        if ranks[1][1]:
            x = ranks[1][1]
            short = "yards" if column == "receiving_yards" and position in ("WR", "TE") else noun
            out["E11"] = (f"{opp} gives up {f1(x[column])} {short} a game to all {position}s together. The average team: {f1(x[column + '_league'])}. Last 5 games: {verdicts[2]}.")
            out["H11"] = f"{self.when}, {games_(x['games'])}{few(x['games'])}"
        else:
            out["E11"] = "No opponent chosen or known."

        # 1
        out.update({"G24": noun + (f", your line {say}" if ok else ""), "C25": f"Over {say}", "E25": f"Under {say}", "F5": f"Against {opp}" if opp else "Opponent"})
        now = [g for g in games if g["season"] == self.cur]
        at = lambda gs, v: [g for g in gs if v and g["venue"] == v]
        lines = [(f"This game: {where or 'place not known'}" + ("" if self.base == self.cur else f" ({self.base})"), at(base, place), at(games, place)), ("All games", now, games),
                 *((f"   {t}", at(now, v), at(games, v)) for t, v in (("at home", "Home"), ("away", "Away"), ("at a neutral site", "Neutral"))),
                 (f"Against {opp or 'the opponent'}", [g for g in faced if g["season"] == self.cur], faced),
                 (f"   {where or 'place not known'}", at([g for g in faced if g["season"] == self.cur], place), at(faced, place)),
                 *((f"Last {n} games", games[:n], None) for n in (3, 5, 10))]
        for r, (text, x, y) in enumerate(lines, 27):
            out.update({f"B{r}": text, f"I{r}": median(values(x)) if x else DASH})
            for gs, (c, d, e) in ((x, "CEG"), (y, "DFH")):
                if not gs:
                    out.update({f"{c}{r}": DASH, f"{d}{r}": DASH, f"{e}{r}": DASH})
                    continue
                v = values(gs)
                mark = "" if text == "Last 3 games" else few(len(v))
                out[f"{c}{r}"] = f"{sum(z > line for z in v)} of {len(v)}{mark}" if ok else DASH
                out[f"{d}{r}"] = f"{sum(z < line for z in v)} of {len(v)}{mark}" if ok else DASH
                out[f"{e}{r}"] = avg(v)

        # 2
        out.update({"B37": "2  " + easy, "G37": f"{noun} per game, all {position}s together", "B38": f"Which {opp or 'opponent'} games", "D38": f"{opp or 'opponent'} gives up", "F38": f"{opp or 'opponent'} defense is"})
        there = {"Home": f"{opp} away", "Away": f"{opp} at home", "Neutral": "neutral site"}.get(place, "place not known")
        season = f"Season {self.base}" if self.base != self.cur or not self.live else "This season"
        for r, text, (_, x), v in zip((39, 40, 41), (f"This game: {there}", season, "Last 5 games"), ranks, verdicts):
            out.update({f"B{r}": text, f"F{r}": v, **({f"C{r}": x["games"], f"D{r}": x[column], f"E{r}": x[column + "_league"]} if x else {f"{c}{r}": DASH for c in "CDE"})})

        # 3 and 4
        out["B64"] = f"4  Every game against {opp or 'the opponent'}"
        for top, gs in ((44, games[:20]), (66, faced)):
            out.update({f"D{top - 1}": label, f"E{top - 1}": f"Against {say}"})
            for r, g in enumerate(gs, top):
                v = g[column]
                three = {"QB": (g["attempts"], g["completions"], g["passing_tds"] + g["rushing_tds"]), "RB": (g["carries"], g["receptions"], g["rushing_tds"] + g["receiving_tds"]),
                         "K": (g["fg_made"], g["fg_missed"], g["pat_made"])}.get(position, (g["targets"], g["receptions"], g["receiving_tds"] + g["rushing_tds"]))
                gap = round(abs(v - line), 2) if ok else 0
                out.update({f"B{r}": f"{g['season']} week {g['week']}" if g["season_type"] == "REG" else f"{g['season']} playoffs (week {g['week']})",
                            f"C{r}": f"{g['team']} {'at' if g['venue'] == 'Away' else 'v'} {g['opponent']}", f"D{r}": v, f"I{r}": g["fantasy_points"],
                            f"E{r}": DASH if not ok else f"over by {num(gap)}" if v > line else f"under by {num(gap)}" if v < line else "exactly", **{f"{c}{r}": x for c, x in zip("FGH", three)}})
        return out

    # -- Player History
    def players(self, p) -> dict[str, object]:
        code = {f"{c} {n}".lower(): c for c, n in NAMES.items()}
        team, position = code.get(str(p.team or "").lower()), next((k for k in PLURAL if k.lower() == str(p.position or "").lower()), None)
        squad = [s for s in self.seasons.values() if s[0]["team"] == team and s[0]["position"] == position]
        seasons = next((s for s in squad if s[0]["player"].lower() == str(p.player or "").lower()), None)
        year = p.season
        r0 = next((s for s in seasons or () if s["season"] == year), None)
        out = {"B9": "Lately?", "B10": "Best and worst week?", "G6": "regular season", "B23": "Season", "C23": "Games", "D23": "Fantasy points a game", "E23": "Fantasy points in all",
               "N23": "Best week", "F23": f"Rank at {p.position if position else 'position'}", "B38": "Week", "C38": "Opponent", "D38": "Fantasy points", "F38": "Team result"}
        k = position or "QB"
        catch = [("Receiving yards", "receiving_yards"), ("Catches", "receptions"), ("Receiving touchdowns", "receiving_tds"), ("Rushing yards", "rushing_yards"), ("Rushing TDs", "rushing_tds"),
                 ("Fumbles lost", "fumbles_lost_total")]
        columns = {"QB": [("Passing yards", "passing_yards"), ("Passing touchdowns", "passing_tds"), ("Interceptions", "passing_interceptions"), *catch[3:]],
                   "RB": [("Rushing yards", "rushing_yards"), ("Carries", "carries"), ("Rushing touchdowns", "rushing_tds"), ("Receiving yards", "receiving_yards"), ("Receiving TDs", "receiving_tds"), catch[5]],
                   "K": [("Field goals made", "fg_made"), ("Field goals missed", "fg_missed"), ("Extra points made", "pat_made"), ("Extra points missed", "pat_missed"), ("", ""), ("", "")]}.get(k, catch)
        pair = {"QB": ("Completed / thrown", "completions", "attempts"), "K": None}.get(k, ("Catches / targets", "receptions", "targets"))
        last = None if k in ("RB", "K") else "carries"
        for c, (text, _) in zip("GHIKLM", columns):
            out[f"{c}23"] = out[f"{c}38"] = text
        since = f"since {self.base}" if self.base != self.cur else "this season" if self.live else f"in {self.cur}"
        listed = bool(seasons) and seasons[0]["season"] >= self.base
        out["K6"] = f"Go to {tab_names.PROPS_ONE} →" if listed else ""
        out["K7"] = (f"How often did a player go over a line? Open {tab_names.PROPS_ONE}. It lists players with a game {since}." if not seasons else
                     f"How often did he go over a line? Open {tab_names.PROPS_ONE} and choose him there." if listed else f"He is not on {tab_names.PROPS_ONE}. It lists only players with a game {since}.")
        out["E38"], out["N38"] = pair[0] if pair else "", "Carries" if last else ""
        plural = PLURAL[k].lower()
        out["B37"] = "2  Week by week"
        if not seasons:
            bar = ("Choose his latest team in box 1" if not team else "Choose a position in box 2" if not position else "Choose a player in box 3" if not p.player else
                   f"{p.player} is not in the list of {p.team}, {p.position}: choose a player in box 3")
            out.update({"B2": bar + "\n" + CLICK, "B7": "How is he doing?", "B8": "Better than last season?"})
            return out
        pid, name = seasons[0]["player_id"], seasons[0]["player"]

        # 1
        for r, s in enumerate(seasons, 24):
            out.update({f"B{r}": f"{s['season']} · {s['team']}", f"C{r}": s["games"], f"D{r}": s["fantasy_points_avg"], f"E{r}": s["fantasy_points"], f"N{r}": s["best_game"],
                        f"F{r}": f"{nth(s['rank_at_position'])} of {s['players_at_position']}", **{f"{c}{r}": s[column] for c, (_, column) in zip("GHIKLM", columns) if column}})
        r = 24 + len(seasons)
        total = lambda column: sum(float(s[column]) for s in seasons)
        out.update({f"B{r}": "All seasons", f"C{r}": total("games"), f"D{r}": total("fantasy_points") / total("games"), f"E{r}": total("fantasy_points"), f"F{r}": DASH, f"N{r}": max(s["best_game"] for s in seasons),
                    **{f"{c}{r}": total(column) for c, (_, column) in zip("GHIKLM", columns) if column}})
        if not r0:
            bar = "Choose a season in box 4" if year in (None, "") else f"{name} has no regular season {num(year) if number(year) else year} in this workbook: choose another one in box 4"
            out.update({"B2": f"{bar}\n{CLICK}",
                        "B7": "How is he doing?", "B8": "Better than last season?"})
            return out
        games = self.of_player[pid]
        out["B2"] = f"{name}, {position}, {team} {NAMES[team]} · Last played: week {games[0]['week']} of {games[0]['season']}{self.pending(team, games[0])}\n"
        now = year == self.cur and self.live
        out["B2"] += (f"Has not played since week {games[0]['week']} · " if now and self.missed(team, games[0]) >= 3 else "") + f"Fantasy points use the rules on {tab_names.SCORING}"

        # 2
        weeks = [g for g in games if g["season"] == year]
        out["B37"] = f"2  Week by week, {year}"
        for r, g in enumerate(weeks, 39):
            t = next((t for t in self.of_team[g["team"]] if (t["season"], t["week"]) == (year, g["week"])), None)
            result = "no score yet" if not t or t["margin"] is None else f"{'Won' if t['margin'] > 0 else 'Lost' if t['margin'] < 0 else 'Tied'} {t['points_for']}{DASH}{t['points_against']}"
            out.update({f"B{r}": f"{'Week' if g['season_type'] == 'REG' else 'Playoffs, week'} {g['week']}", f"D{r}": g["fantasy_points"], f"F{r}": result,
                        f"C{r}": ("" if g["team"] == r0["team"] else g["team"] + " ") + ("at " if g["venue"] == "Away" else "v ") + g["opponent"],
                        **{f"{c}{r}": g[column] for c, (_, column) in zip("GHIKLM", columns) if column}})
            if pair:
                out[f"E{r}"] = f"{num(g[pair[1]])} / {num(g[pair[2]])}"
            if last:
                out[f"N{r}"] = g[last]

        # the short version
        n = r0["games"]
        out.update({"B7": f"How {'is he doing' if now else 'did he do'} in {year}?", "C7": f"{f1(r0['fantasy_points_avg'])} fantasy points a game", "H7": games_(n) + few(n),
                    "E7": f"{f1(r0['fantasy_points'])} in all: number {r0['rank_at_position']} of {r0['players_at_position']} {plural}.",
                    "B8": "Better than last season?" if now else f"Better than in {year - 1}?", "B9": "Lately?" if now else f"At the end of {year}?"})
        before = next((s for s in seasons if s["season"] == year - 1), None)
        if before:
            gap = r0["fantasy_points_avg"] - before["fantasy_points_avg"]
            out.update({"C8": "About the same" if f1(abs(gap)) == "0.0" else f"{'Up' if gap > 0 else 'Down'} {f1(abs(gap))} fantasy points a game", "E8": f"{f1(before['fantasy_points_avg'])} a game in {year - 1}.",
                        "H8": f"{games_(before['games'])} in {year - 1}{few(before['games'])}"})
        else:
            out.update({"C8": DASH, "E8": f"No regular-season games in {year - 1}."})
        regular = [g for g in weeks if g["season_type"] == "REG"]
        five = [float(g["fantasy_points"]) for g in regular[:5]]
        out.update({"C9": f"{f1(avg(five))} fantasy points a game", "E9": ", ".join(map(f1, five)) + " (newest first).", "H9": "last 5 games" if len(five) == 5 else f"{games_(len(five))} (few)"})
        high, low = max(regular, key=lambda g: g["fantasy_points"]), min(regular, key=lambda g: g["fantasy_points"])
        game = lambda g: f"{g['week']} {'at' if g['venue'] == 'Away' else 'v'} {g['opponent']}"
        out.update({"C10": f"{f1(high['fantasy_points'])} and {f1(low['fantasy_points'])}", "E10": f"Week {game(high)}, week {game(low)}.",
                    "H10": ("this season" if now else f"season {year}") + few(len(regular))})
        return out
