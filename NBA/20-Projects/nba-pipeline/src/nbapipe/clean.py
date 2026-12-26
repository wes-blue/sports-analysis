"""Turn a season's source files into clean games, player lines and team lines (PLAN.md 2B)."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date

from .settings import NO_EXTRAS_SEASON, ROSTER_SIZE, TEAM_IDS, UNMARKED_SEASON, Config
from .source import SourceError

# Order of the numbers in every statistics list.
STATS = "min pts fgm fga fg3m fg3a ftm fta oreb dreb reb ast stl blk tov pf pm starts dd td".split()
IX = {name: i for i, name in enumerate(STATS)}
_PLAYER_SOURCE = {
    "min": "minutes", "pts": "points", "fgm": "field_goals_made", "fga": "field_goals_attempted",
    "fg3m": "three_point_field_goals_made", "fg3a": "three_point_field_goals_attempted",
    "ftm": "free_throws_made", "fta": "free_throws_attempted", "oreb": "offensive_rebounds",
    "dreb": "defensive_rebounds", "reb": "rebounds", "ast": "assists", "stl": "steals", "blk": "blocks",
    "tov": "turnovers", "pf": "fouls", "pm": "plus_minus",
}
POSITIONS = {"G": "G", "PG": "G", "SG": "G", "F": "F", "SF": "F", "PF": "F", "C": "C"}
# Statistics a team line has (its own; the opponent's come from the other team's line).
TEAM_LINE = "fgm fga fg3m fg3a ftm fta oreb dreb ast stl blk tov".split()
EXTRAS = {"paint": "points_in_paint", "fastbreak": "fast_break_points", "offtov": "turnover_points"}
_NOT_PLAYED = {"STATUS_POSTPONED", "STATUS_CANCELED", "STATUS_CANCELLED", "STATUS_SUSPENDED", "STATUS_FORFEIT"}


@dataclass(frozen=True)
class Problem:
    """Something wrong in the source for one game (or one team in it)."""
    season: int
    game_id: str
    game_date: str
    teams: str
    kind: str
    detail: str

    def text(self) -> str:
        return f"{self.season} game {self.game_id} on {self.game_date}, {self.teams}: {self.kind} ({self.detail})"


@dataclass
class Game:
    game_id: str
    day: date
    season_type: str
    final: bool
    neutral: bool
    periods: int
    tipoff: str
    ids: tuple[str, str]            # home, away
    scores: tuple[int, int]

    def side(self, team_id: str) -> int:
        return self.ids.index(team_id)


@dataclass
class PlayerLine:
    game: Game
    player_id: str
    name: str
    position: str
    team_id: str
    stats: list[int]


@dataclass
class TeamLine:
    game: Game
    team_id: str
    points: int
    opp_points: int
    stats: dict[str, float] | None = None       # None: no box score
    opp: dict[str, float] | None = None
    possessions: float = 0.0
    minutes: int = 0

    @property
    def won(self) -> bool:
        return self.points > self.opp_points


@dataclass(frozen=True)
class RosterPlayer:
    name: str
    position: str
    team_id: str


@dataclass
class Season:
    season: int
    games: list[Game]                           # final games, in order of date
    scheduled: list[Game]                       # not final, not postponed
    players: list[PlayerLine]
    teams: list[TeamLine]
    team_names: dict[str, tuple[str, str]]      # ID -> abbreviation, full name
    rest: dict[tuple[str, str], int]            # (game, team) -> full days off before it
    problems: list[Problem] = field(default_factory=list)


def number(text: str) -> int:
    """A whole number; blank is 0. Raises ValueError with a readable message for anything else."""
    try:
        value = float(text) if text else 0.0
        if value == int(value):
            return int(value)
    except (ValueError, OverflowError):
        pass
    raise ValueError(f"'{text}' is not a whole number")


def _position(label: str) -> str:
    return POSITIONS.get(label.strip().upper(), "")


def is_true(text: str) -> bool:
    return text.strip().lower() == "true"


def clean_games(season: int, rows: list[dict[str, str]], dates: dict[str, date]
                ) -> tuple[list[Game], dict[str, tuple[str, str]], list[Problem]]:
    """Games between NBA teams, those over without a result left out."""
    real = {str(i) for i in TEAM_IDS}
    games: dict[str, Game] = {}
    names: dict[str, tuple[str, str]] = {}
    problems: list[Problem] = []
    for r in rows:
        if r["home_id"] not in real or r["away_id"] not in real:
            continue
        code = r["season_type"]
        if code == "1" or r["status_type_name"] in _NOT_PLAYED:        # 1 = preseason
            continue
        if code == "2":
            kind = "CUP" if r["type_abbreviation"] == "CC" else "REG"
        elif code in ("3", "5"):
            kind = {"3": "POST", "5": "PLAYIN"}[code]
        else:
            raise SourceError(f"nba_schedule_{season}.csv: unknown season type '{code}'")
        gid = r["game_id"]
        if gid in games:
            raise SourceError(f"nba_schedule_{season}.csv lists game {gid} twice")
        final = r["status_type_name"] == "STATUS_FINAL"
        try:
            day = dates.get(gid) or date.fromisoformat(r["game_date"])
        except ValueError as e:
            raise SourceError(f"nba_schedule_{season}.csv: game {gid} has no valid date") from e
        scores, periods = (0, 0), 4
        if final or r["status_type_state"] == "post":
            try:
                if not final:
                    raise ValueError(f"unknown status {r['status_type_name']}")
                scores = number(r["home_score"]), number(r["away_score"])
                if scores[0] == scores[1] or min(scores) <= 0:
                    raise ValueError(f"the score is {scores[0]}-{scores[1]}")
            except ValueError as e:
                problems.append(Problem(season, gid, r["game_date"], f"{r['away_abbreviation']} at "
                                        f"{r['home_abbreviation']}", "no final score", str(e)))
                continue
            try:
                periods = max(4, number(r["status_period"]))
            except ValueError:
                pass                       # the players' minutes will tell
        time_known = is_true(r["time_valid"]) and "T" in r["game_date_time"]
        games[gid] = Game(gid, day, kind, final, is_true(r["neutral_site"]), periods,
                          r["game_date_time"].split("T")[1][:5] if time_known else "",
                          (r["home_id"], r["away_id"]), scores)
        for side in ("home", "away"):
            names[r[side + "_id"]] = (r[side + "_abbreviation"], r[side + "_display_name"])
    return sorted(games.values(), key=lambda g: (g.day, g.game_id)), names, problems


def clean_season(season: int, schedule: list[dict[str, str]], player_box: list[dict[str, str]],
                 team_box: list[dict[str, str]], config: Config) -> Season:
    all_games, names, problems = clean_games(season, schedule, config.dates)
    finals = [g for g in all_games if g.final]
    by_id = {g.game_id: g for g in finals}
    abbr = {t: n[0] for t, n in names.items()}
    problems += _unscheduled(season, schedule, player_box + team_box, abbr)

    def report(game: Game, kind: str, detail: str, team_id: str = "") -> None:
        home, away = game.ids
        teams = abbr[team_id] if team_id in game.ids else f"{abbr[away]} at {abbr[home]}"
        problems.append(Problem(season, game.game_id, game.day.isoformat(), teams, kind, detail))

    players = _player_lines(season, by_id, player_box, config, report)
    boxes = _team_boxes(season, by_id, team_box, report)

    lines_in: dict[tuple[str, str], list[PlayerLine]] = defaultdict(list)
    for p in players:
        lines_in[p.game.game_id, p.team_id].append(p)

    teams: list[TeamLine] = []
    without_players: set[str] = set()
    for g in finals:
        keys = [(g.game_id, t) for t in g.ids]
        has_players = all(lines_in.get(k) for k in keys)
        has_box = all(k in boxes for k in keys)
        if not has_players:
            without_players.add(g.game_id)
            report(g, "no player statistics" if has_box else "no statistics",
                   "the source has no players with minutes for both teams")
        else:
            for k, score in zip(keys, g.scores):
                total = sum(p.stats[IX["pts"]] for p in lines_in[k])
                if total != score:
                    report(g, "points mismatch", f"players {total}, final score {score}", k[1])
            _fix_overtime(g, [sum(p.stats[IX["min"]] for p in lines_in[k]) for k in keys], report)

        own = [boxes.get(k) for k in keys]
        if has_box and any(None in [b[n] for n in TEAM_LINE] for b in own):
            report(g, "incomplete team statistics", "a team row has blank statistics")
            has_box = False
        elif has_box and has_players and any(
                2 * b["fgm"] + b["fg3m"] + b["ftm"] != s for b, s in zip(own, g.scores)):
            report(g, "incomplete team statistics", "team shooting does not add up to the final score")
            has_box = False
        elif not has_box and has_players:
            report(g, "no team statistics", "the source has no team rows for both teams")
        if not has_box and has_players:
            own = [_from_players(lines_in[k]) for k in keys]
            has_box = True
        if has_box:
            _check_extras(season, g, own, report)
        teams += _team_lines(g, own if has_box else None)

    players = [p for p in players if p.game.game_id not in without_players]
    rest = _rest_days(finals, report)
    return Season(season, finals, [g for g in all_games if not g.final], players, teams, names, rest, problems)


def _unscheduled(season: int, schedule, box_rows, abbr: dict[str, str]) -> list[Problem]:
    """Games between two NBA teams that have statistics but are missing from the schedule file."""
    listed = {r["game_id"] for r in schedule}
    sides: dict[tuple[str, str], set[str]] = defaultdict(set)
    for r in box_rows:
        if r["game_id"] not in listed:
            sides[r["game_id"], r["game_date"]].add(r["team_id"])
    real = {str(i) for i in TEAM_IDS}
    return [Problem(season, gid, day, " and ".join(abbr.get(t, t) for t in sorted(teams, key=int)),
                    "not in the schedule", "it has statistics, but the schedule file does not list it")
            for (gid, day), teams in sides.items() if len(teams) == 2 and teams <= real]


def _player_lines(season, by_id, rows, config: Config, report) -> list[PlayerLine]:
    id_fixes = {second: pid for second, pid in config.id_fixes.items() if second != pid}
    listed = {(r["game_id"], r["athlete_id"]) for r in rows}
    lines: dict[tuple[str, str], PlayerLine] = {}
    named: set[tuple[str, str, str]] = set()
    for r in rows:
        game = by_id.get(r["game_id"])
        if game is None:
            continue
        pid = r["athlete_id"]
        if pid in id_fixes:
            if (r["game_id"], id_fixes[pid]) in listed:
                continue
            pid = id_fixes[pid]
        name = r["athlete_display_name"].strip()
        played = config.played.get((r["game_id"], r["athlete_id"]), config.played.get((r["game_id"], pid)))
        if played is False or (is_true(r["did_not_play"]) and not played):
            continue
        if r["minutes"] == "" and pid:
            continue
        s = [0] * len(STATS)
        try:
            if not pid:
                raise ValueError("no player ID")
            for stat, column in _PLAYER_SOURCE.items():
                s[IX[stat]] = number(r[column])
            if season == UNMARKED_SEASON and not played and not r["reason"] and not any(s):
                continue                   # on the bench, but the did-not-play mark is missing
            if r["team_id"] not in game.ids:
                raise ValueError(f"team {r['team_id']} did not play in this game")
            if (game.game_id, pid) in lines:
                raise ValueError("listed twice with the same ID")
        except ValueError as e:
            report(game, "unusable player line", f"{name or pid}: {e}", r["team_id"])
            continue
        if (game.game_id, r["team_id"], name.casefold()) in named:
            report(game, "player listed twice", f"{name}, second ID {pid}", r["team_id"])
        named.add((game.game_id, r["team_id"], name.casefold()))
        if (any(s[IX[n]] < 0 for n in STATS if n != "pm") or s[IX["fgm"]] > s[IX["fga"]]
                or s[IX["fg3m"]] > s[IX["fg3a"]] or s[IX["ftm"]] > s[IX["fta"]] or s[IX["fg3m"]] > s[IX["fgm"]]
                or s[IX["oreb"]] + s[IX["dreb"]] != s[IX["reb"]]
                or 2 * s[IX["fgm"]] + s[IX["fg3m"]] + s[IX["ftm"]] != s[IX["pts"]]):
            report(game, "impossible player line", f"{name}'s statistics contradict each other", r["team_id"])
        tens = sum(s[IX[n]] >= 10 for n in ("pts", "reb", "ast", "stl", "blk"))
        s[IX["dd"]], s[IX["td"]] = int(tens >= 2), int(tens >= 3)
        s[IX["starts"]] = int(is_true(r["starter"]))
        lines[game.game_id, pid] = PlayerLine(game, pid, name, _position(r["athlete_position_abbreviation"]),
                                              r["team_id"], s)
    return sorted(lines.values(), key=lambda p: (p.game.day, p.game.game_id, int(p.team_id), int(p.player_id)))


def _team_boxes(season, by_id, rows, report) -> dict[tuple[str, str], dict[str, float | None]]:
    boxes: dict[tuple[str, str], dict[str, float | None]] = {}
    for r in rows:
        game = by_id.get(r["game_id"])
        if game is None:
            continue
        key = (r["game_id"], r["team_id"])
        try:
            if key[1] not in game.ids:
                raise ValueError(f"team {key[1]} did not play in this game")
            if key in boxes:
                raise ValueError("listed twice")
            columns = {n: _PLAYER_SOURCE[n] for n in TEAM_LINE} | EXTRAS
            boxes[key] = {n: number(r[c]) if r[c] else None for n, c in columns.items()}
            if season == NO_EXTRAS_SEASON:
                boxes[key] |= {n: None for n in EXTRAS}
        except ValueError as e:
            report(game, "unusable team line", str(e), key[1])
    return boxes


def _from_players(lines: list[PlayerLine]) -> dict[str, float | None]:
    box: dict[str, float | None] = {n: sum(p.stats[IX[n]] for p in lines) for n in TEAM_LINE}
    return box | {n: None for n in EXTRAS}


def _fix_overtime(game: Game, minutes: list[int], report) -> None:
    """Trust the players' minutes when both teams' totals point to the same, different game length."""
    seen = [4 + max(0, round((m - 240) / 25)) for m in minutes]
    if seen[0] == seen[1] != game.periods:
        report(game, "not overtime" if seen[0] < game.periods else "missing overtime",
               f"{game.periods} periods in the schedule, players' minutes fit {seen[0]}")
        game.periods = seen[0]


def _check_extras(season, game, own, report) -> None:
    for team_id, score, box in zip(game.ids, game.scores, own):
        bad = [n for n in EXTRAS if box[n] is not None and not 0 <= box[n] <= score]
        if bad:
            report(game, "impossible value", ", ".join(f"{EXTRAS[n]} {box[n]}" for n in bad), team_id)
        for n in bad:
            box[n] = None
        if (min(box[n] for n in TEAM_LINE) < 0 or box["fgm"] > box["fga"] or box["fg3m"] > box["fg3a"]
                or box["ftm"] > box["fta"] or box["fg3m"] > box["fgm"]):
            report(game, "impossible team line", "the team's statistics contradict each other", team_id)


def _team_lines(game: Game, own) -> list[TeamLine]:
    lines = [TeamLine(game, t, game.scores[i], game.scores[1 - i]) for i, t in enumerate(game.ids)]
    if own:
        poss = sum(b["fga"] - b["oreb"] + b["tov"] + 0.44 * b["fta"] for b in own) / 2
        for i, line in enumerate(lines):
            line.stats, line.opp = own[i], own[1 - i]
            line.possessions, line.minutes = poss, 48 + 5 * (game.periods - 4)
    return lines


def _rest_days(finals: list[Game], report) -> dict[tuple[str, str], int]:
    rest: dict[tuple[str, str], int] = {}
    last: dict[str, Game] = {}
    for g in finals:
        for t in g.ids:
            if t in last:
                days = (g.day - last[t].day).days - 1
                if days < 0:
                    # Either game can be the misdated one, so both are named; listing one is enough.
                    report(last[t], "two games on one date", f"also game {g.game_id}")
                    report(g, "two games on one date", f"also game {last[t].game_id}")
                rest[g.game_id, t] = max(0, days)
            last[t] = g
    return rest


def clean_roster(rows: list[dict[str, str]], config: Config) -> dict[str, RosterPlayer]:
    """Player ID -> name, position and team. Rows without a player ID or an NBA team are left out, and
    of repeated players the first row counts."""
    def as_id(text: str) -> int:
        try:
            return number(text)                 # 123.0 is 123
        except ValueError:
            return 0

    roster: dict[str, RosterPlayer] = {}
    for r in rows:
        pid, team = as_id(r["athlete_id"]), as_id(r["team_id"])
        player_id = config.id_fixes.get(str(pid), str(pid))
        if pid > 0 and team in TEAM_IDS and player_id not in roster:
            roster[player_id] = RosterPlayer(r["display_name"].strip(), _position(r["position_abbreviation"]), str(team))
    return roster


def roster_problem(roster: dict[str, RosterPlayer], latest_team: dict[str, str], abbr: dict[str, str]) -> str:
    """Why a roster file does not count (TABLES.md 2.10), blank when it does. `latest_team` has the team of
    the latest game of everyone who has played this season."""
    sizes = Counter(p.team_id for p in roster.values())
    low, high = ROSTER_SIZE
    wrong = [t for t in map(str, TEAM_IDS) if not low <= sizes[t] <= high]
    if wrong:
        more = f" (and {len(wrong) - 1} more teams are wrong)" if len(wrong) > 1 else ""
        return f"lists {sizes[wrong[0]]} players for {abbr.get(wrong[0], wrong[0])}, not {low} to {high}{more}"
    same = [p.team_id == latest_team[pid] for pid, p in roster.items() if pid in latest_team]
    if 2 * sum(same) < len(same):
        return "has fewer than half of its players on the team of their latest game"
    return ""


def new_problems(problems: list[Problem], known: list[dict[str, str]]) -> list[Problem]:
    """Problems that config/known_source_errors.csv does not list."""
    listed = {(k["game_id"], k["teams"], k["problem"]) for k in known}
    listed_games = {(k["game_id"], k["problem"]) for k in known}
    result = []
    for p in problems:
        if (p.game_id, p.teams, p.kind) in listed:
            continue
        if p.kind == "two games on one date" and (p.detail.split()[-1], p.kind) in listed_games:
            continue
        result.append(p)
    return result


def gone_errors(problems: list[Problem], known: list[dict[str, str]], seasons: set[int]) -> list[dict[str, str]]:
    """Listed errors in these seasons that the source no longer has."""
    found = {(p.game_id, p.teams, p.kind) for p in problems}
    return [k for k in known if int(k["season"]) in seasons
            and (k["game_id"], k["teams"], k["problem"]) not in found]
