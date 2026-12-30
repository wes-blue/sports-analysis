"""Calculate the published tables from clean seasons (PLAN.md 2C, columns in TABLES.md section 2).

Every table is a list of rows of text, exactly as written to the CSV file.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from math import fsum

from .clean import EXTRAS, IX, STATS, TEAM_LINE, Game, PlayerLine, RosterPlayer, Season, TeamLine
from .settings import (DEFENSE_MORE, GAME_STATS, HISTORY_PARTS, HISTORY_STATS, MIX_STATS, SEASON_TYPES, SPLITS,
                       TEAM_GAME_STATS, UPCOMING_DAYS, season_label)

Row = list[str]
Scoring = dict[str, dict[str, float]]


def show(value: float | None, digits: int = 2) -> str:
    """A number as text: no trailing zeros, blank for unknown."""
    if value is None:
        return ""
    text = f"{value:.{digits}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def ratio(top: float, bottom: float, digits: int = 4, times: float = 1) -> str:
    return show(times * top / bottom, digits) if bottom else ""


def _season_keys(season: int) -> Row:
    return [str(season), season_label(season)]


def _month_keys(day: date) -> tuple[str, str]:
    return day.strftime("%Y-%m"), str(day.month)


# ---- players -----------------------------------------------------------------------------------


def player_stats(lines: list[PlayerLine], scoring: Scoring) -> Row:
    """The PLAYER_STATS columns and the fantasy columns for a set of games."""
    n = len(lines)
    total = [sum(column) for column in zip(*(p.stats for p in lines))]
    t = {name: total[IX[name]] for name in STATS}
    per_game = [
        t["min"], t["pts"], t["reb"], t["ast"], t["fg3m"], t["stl"], t["blk"], t["tov"],
        t["pts"] + t["reb"] + t["ast"], t["pts"] + t["reb"], t["pts"] + t["ast"], t["reb"] + t["ast"],
        t["stl"] + t["blk"], t["oreb"], t["dreb"], t["pf"], t["pm"],
        t["fgm"], t["fga"], t["fg3a"], t["ftm"], t["fta"],
    ]
    return (
        [str(n), str(t["starts"]), str(t["min"])]
        + [show(v / n) for v in per_game]
        + [ratio(t["fgm"], t["fga"]), ratio(t["fg3m"], t["fg3a"]), ratio(t["ftm"], t["fta"]),
           ratio(t["fgm"] + 0.5 * t["fg3m"], t["fga"]), ratio(t["pts"], 2 * (t["fga"] + 0.44 * t["fta"]))]
        + [str(t["dd"]), str(t["td"])]
        + [show(fantasy(t, points) / n) for points in scoring.values()]
    )


def fantasy(totals: dict[str, int], points: dict[str, float]) -> float:
    return fsum(totals[stat] * value for stat, value in points.items())


def position_of(lines: list[PlayerLine]) -> str:
    """The position listed most often; in a tie, the more recent one. `lines` are in date order."""
    counts = Counter(p.position for p in lines if p.position)
    if not counts:
        return ""
    most = max(counts.values())
    return next(p.position for p in reversed(lines) if counts.get(p.position) == most)


def player_rows(season: Season, scoring: Scoring, monthly: bool) -> list[Row]:
    groups: dict[tuple, list[PlayerLine]] = defaultdict(list)
    for p in season.players:
        month = _month_keys(p.game.day) if monthly else ()
        groups[p.game.season_type, month, p.player_id].append(p)
    rows = []
    for (kind, month, pid), lines in groups.items():
        keys = _season_keys(season.season) + [kind, *month, pid, lines[-1].name]
        by_team: dict[str, list[PlayerLine]] = defaultdict(list)
        for p in lines:
            by_team[p.team_id].append(p)
        alone = len(by_team) == 1
        if not alone:
            rows.append(keys + [position_of(lines), "0", "TOT", "1"] + player_stats(lines, scoring))
        for team_id, part in by_team.items():
            rows.append(keys + [position_of(part), team_id, season.team_names[team_id][0], str(int(alone))]
                        + player_stats(part, scoring))
    return rows


def player_game_rows(season: Season, scoring: Scoring) -> list[Row]:
    """One row per player and game, in order of date, game, team and player."""
    stats = [IX["pm" if c == "plus_minus" else c] for c in GAME_STATS]
    abbr = {t: names[0] for t, names in season.team_names.items()}
    game_no: Counter = Counter()
    rows = []
    for p in season.players:
        g = p.game
        side = g.side(p.team_id)
        opponent = g.ids[1 - side]
        game_no[p.player_id] += 1
        totals = dict(zip(STATS, p.stats))
        rows.append([str(season.season), g.season_type, g.game_id, g.day.isoformat(), str(game_no[p.player_id]),
                     p.player_id, p.name, p.position, p.team_id, abbr[p.team_id],
                     "NEUTRAL" if g.neutral else ("HOME", "AWAY")[side], opponent, abbr[opponent],
                     str(g.scores[side]), str(g.scores[1 - side]), str(totals["starts"])]
                    + [str(p.stats[i]) for i in stats]
                    + [show(fantasy(totals, points)) for points in scoring.values()])
    return rows


# ---- fantasy players ---------------------------------------------------------------------------

SEASON_SHARE = 0.7               # of the mix; the last 10 games are the rest
MIX_LAST_GAMES = 10
PRIOR_GAMES = 10                 # last season counts as this many games, and needs as many to count at all


@dataclass
class PlayerSeason:
    """One player's season, as far as fantasy_players.csv needs it. Only `position` and `team_id`, the
    team of the latest game, count more than the regular season."""
    position: str
    team_id: str
    days: list[str]              # of the games, in order
    total: list[int]
    last: list[int]              # total of the last 10 games


def player_seasons(season: Season) -> dict[str, PlayerSeason]:
    def total(lines: list[PlayerLine]) -> list[int]:
        return [sum(column) for column in zip(*(p.stats for p in lines))]

    result = {}
    for pid, lines in _by(season.players, lambda p: p.player_id).items():
        regular = [p for p in lines if p.game.season_type == "REG"]
        result[pid] = PlayerSeason(position_of(lines), lines[-1].team_id, [p.game.day.isoformat() for p in regular],
                                   total(regular), total(regular[-MIX_LAST_GAMES:]))
    return result


def regular_days(season: Season) -> dict[str, list[str]]:
    """The dates of each team's regular-season games that have player statistics."""
    days: dict[str, list[str]] = defaultdict(list)
    with_players = {p.game.game_id for p in season.players}
    for g in season.games:
        if g.season_type == "REG" and g.game_id in with_players:
            for t in g.ids:
                days[t].append(g.day.isoformat())
    return days


def mix(now: PlayerSeason | None, before: PlayerSeason | None) -> Row:
    """What to expect per game: 70% season average, 30% average of the last 10 games."""
    games = len(now.days) if now else 0
    prior = len(before.days) if before else 0
    row = []
    for i in (IX[c] for c in MIX_STATS):
        old = before.total[i] / prior if prior >= PRIOR_GAMES else None
        if not games:
            row.append(show(old, 3))
            continue
        average = now.total[i] / games if old is None else (now.total[i] + PRIOR_GAMES * old) / (games + PRIOR_GAMES)
        recent = now.last[i] / min(games, MIX_LAST_GAMES)
        row.append(show(SEASON_SHARE * average + (1 - SEASON_SHARE) * recent, 3))
    return row


def fantasy_player_rows(season: int, now: dict[str, PlayerSeason], before: dict[str, PlayerSeason],
                        team_days: dict[str, list[str]] | None, roster: dict[str, RosterPlayer] | None,
                        names: dict[str, str], abbr: dict[str, str]) -> list[Row]:
    """Everyone on a roster or with a game this season. Without a roster (None), a player's team is that of
    the latest game. Without team days (None), `missed` stays blank."""
    rows = []
    for pid in sorted(set(now) | set(roster or {}), key=int):
        this, listed = now.get(pid), (roster or {}).get(pid)
        days = this.days if this else []
        last_day = days[-1] if days else ""
        team = listed.team_id if listed else this.team_id if roster is None else ""
        missed = str(sum(d > last_day for d in team_days.get(team, []))) if team and team_days is not None else ""
        rows.append([str(season), pid, names[pid] if pid in names else listed.name,
                     this.position if this else listed.position, team, abbr.get(team, ""),
                     str(len(days)), last_day, missed, str(len(before[pid].days) if pid in before else 0)]
                    + mix(this, before.get(pid)))
    return rows


# ---- player history ----------------------------------------------------------------------------


def history_totals(season: Season) -> dict[tuple[str, str], list[int]]:
    """(player ID, split) -> games and totals of one season. The split of an opponent is still its team ID,
    because an abbreviation can change between seasons."""
    at = [IX[c] for c in HISTORY_STATS]
    totals: dict[tuple[str, str], list[int]] = {}
    for p in season.players:
        side = p.game.side(p.team_id)
        line = [1, *(p.stats[i] for i in at)]
        for split in ("ALL", p.game.ids[1 - side], *(() if p.game.neutral else (("HOME", "AWAY")[side],))):
            before = totals.get((p.player_id, split))
            totals[p.player_id, split] = [a + b for a, b in zip(before, line)] if before else line
    return totals


def history_rows(season: int, names: dict[str, str], totals: list[dict[tuple[str, str], list[int]]],
                 abbr: dict[str, str]) -> list[Row]:
    """The players in `names`, this season and the seasons before it. `totals` starts with this season's and
    goes back in time."""
    splits = [(s, s) for s in ("ALL", "HOME", "AWAY")] + sorted(abbr.items(), key=lambda t: t[1])
    nothing = [0] * (1 + len(HISTORY_STATS))
    rows = []
    for pid in sorted(names, key=int):
        for split, name in splits:
            seasons = [t.get((pid, split), nothing) for t in totals]
            if any(games for games, *_ in seasons):
                rows.append([str(season), pid, names[pid], name]
                            + [str(sum(column)) for first, last in HISTORY_PARTS.values()
                               for column in zip(nothing, *seasons[first:last + 1])])
    return rows


# ---- teams -------------------------------------------------------------------------------------


def _side(own: dict[str, float], opp: dict[str, float], points: int, possessions: float, n: int,
          extras: dict[str, tuple[float, int]]) -> Row:
    per_game = [own["oreb"] + own["dreb"], own["oreb"], own["ast"], own["stl"], own["blk"], own["tov"],
                own["fg3m"], own["fg3a"], own["fta"]]
    return (
        [ratio(v, n, 2) for v in per_game]
        + [ratio(own["fgm"], own["fga"]), ratio(own["fg3m"], own["fg3a"]), ratio(own["ftm"], own["fta"]),
           ratio(own["fgm"] + 0.5 * own["fg3m"], own["fga"]),
           ratio(points, 2 * (own["fga"] + 0.44 * own["fta"])),
           ratio(own["tov"], possessions), ratio(own["oreb"], own["oreb"] + opp["dreb"]),
           ratio(own["ftm"], own["fga"])]
        + [ratio(value, games, 2) for value, games in extras.values()]
    )


def team_stats(lines: list[TeamLine]) -> Row:
    """The TEAM_STATS columns for a set of games."""
    box = [t for t in lines if t.stats is not None]
    n = len(box)
    wins = sum(t.won for t in lines)
    points, allowed = sum(t.points for t in box), sum(t.opp_points for t in box)
    poss, minutes = fsum(t.possessions for t in box), sum(t.minutes for t in box)

    def total(which: Callable[[TeamLine], dict]) -> dict[str, float]:
        return {s: sum(which(t)[s] for t in box) for s in TEAM_LINE}

    def extra(which: Callable[[TeamLine], dict]) -> dict[str, tuple[float, int]]:
        known = {s: [which(t)[s] for t in box if which(t)[s] is not None] for s in EXTRAS}
        return {s: (sum(v), len(v)) for s, v in known.items()}

    own, opp = total(lambda t: t.stats), total(lambda t: t.opp)
    return (
        [str(len(lines)), str(wins), str(len(lines) - wins), str(n),
         ratio(points, n, 2), ratio(allowed, n, 2), ratio(points - allowed, n, 2),
         ratio(poss, minutes, 2, 48), ratio(points, poss, 2, 100), ratio(allowed, poss, 2, 100),
         ratio(points - allowed, poss, 2, 100)]
        + _side(own, opp, points, poss, n, extra(lambda t: t.stats))
        + _side(opp, own, allowed, poss, n, extra(lambda t: t.opp))
    )


def team_rows(season: Season, monthly: bool) -> list[Row]:
    groups: dict[tuple, list[TeamLine]] = defaultdict(list)
    for t in season.teams:
        month = _month_keys(t.game.day) if monthly else ()
        groups[t.game.season_type, month, t.team_id].append(t)
        groups[t.game.season_type, month, "0"].append(t)
    return [_season_keys(season.season)
            + [kind, *month, team_id, "LEAGUE" if team_id == "0" else season.team_names[team_id][0]]
            + team_stats(lines) for (kind, month, team_id), lines in groups.items()]


def team_game_rows(season: Season) -> list[Row]:
    """One row per team and final game, in order of date, game and team."""
    abbr = {t: names[0] for t, names in season.team_names.items()}
    rows = []
    for t in sorted(season.teams, key=lambda t: (t.game.day, int(t.game.game_id), int(t.team_id))):
        g, side = t.game, t.game.side(t.team_id)
        opponent = g.ids[1 - side]
        rows.append([str(season.season), g.season_type, g.game_id, g.day.isoformat(), t.team_id, abbr[t.team_id],
                     "NEUTRAL" if g.neutral else ("HOME", "AWAY")[side], opponent, abbr[opponent],
                     str(t.points), str(t.opp_points)] + team_game_stats(t))
    return rows


def team_game_stats(t: TeamLine) -> Row:
    """The TEAM_GAME_STATS columns: the team's own totals, blank without a box score."""
    if t.stats is None:
        return [""] * len(TEAM_GAME_STATS)
    values = t.stats | {"minutes": t.minutes, "reb": t.stats["oreb"] + t.stats["dreb"], "paint_pts": t.stats["paint"],
                        "fastbreak_pts": t.stats["fastbreak"], "pts_off_tov": t.stats["offtov"]}
    return [show(values[c], 0) for c in TEAM_GAME_STATS]


def defense_rows(season: Season, scoring: Scoring) -> list[Row]:
    """What each team's opponents produced, by the opponents' position group."""
    totals: dict[tuple, list[int]] = defaultdict(lambda: [0] * len(STATS))
    games: dict[tuple[str, str], set] = defaultdict(set)
    for p in season.players:
        kind = p.game.season_type
        defender = p.game.ids[1 - p.game.side(p.team_id)]
        for team_id in (defender, "0"):
            games[kind, team_id].add((p.game.game_id, defender))
            if p.position:
                sums = totals[kind, team_id, p.position]
                for i, v in enumerate(p.stats):
                    sums[i] += v
    rows = []
    for (kind, team_id), played in games.items():
        n = len(played)
        for position in ("G", "F", "C"):
            t = dict(zip(STATS, totals[kind, team_id, position]))
            per_game = [t["pts"], t["reb"], t["ast"], t["fg3m"], t["stl"], t["blk"], t["tov"],
                        t["pts"] + t["reb"] + t["ast"]]
            rows.append(
                _season_keys(season.season)
                + [kind, team_id, "LEAGUE" if team_id == "0" else season.team_names[team_id][0], position, str(n)]
                + [show(v / n) for v in per_game]
                + [ratio(t["fgm"], t["fga"]), ratio(t["fg3m"], t["fg3a"])]
                + [show(fantasy(t, points) / n) for points in scoring.values()]
                + [show(t[c.removesuffix("_pg")] / n) if c.endswith("_pg") else str(t[c]) for c in DEFENSE_MORE])
    return rows


# ---- recent form -------------------------------------------------------------------------------


def _splits(lines: list, side: Callable[..., int], rest: Callable[..., int | None]) -> Iterable[tuple[str, list]]:
    """Each split with its games. `lines` are one player's or team's games in date order."""
    def where(x) -> str:
        return "" if x.game.neutral else ("HOME", "AWAY")[side(x)]

    def off(x) -> str:
        days = rest(x)
        return "" if days is None else f"REST{days}" if days < 2 else "REST2PLUS"

    choose = {
        "SEASON": lambda: lines, "LAST5": lambda: lines[-5:], "LAST10": lambda: lines[-10:],
        "LAST20": lambda: lines[-20:],
    }
    for split in SPLITS:
        if split in choose:
            part = choose[split]()
        elif split in ("HOME", "AWAY"):
            part = [x for x in lines if where(x) == split]
        else:
            part = [x for x in lines if off(x) == split]
        if part:
            yield split, part


def _by(lines: list, key: Callable) -> dict[str, list]:
    groups: dict[str, list] = defaultdict(list)
    for x in lines:
        groups[key(x)].append(x)
    return groups


def player_form_rows(season: Season, scoring: Scoring) -> list[Row]:
    rows = []
    for pid, lines in _by(season.players, lambda p: p.player_id).items():
        last = lines[-1]
        for split, part in _splits(lines, lambda p: p.game.side(p.team_id),
                                   lambda p: season.rest.get((p.game.game_id, p.team_id))):
            rows.append(_season_keys(season.season)
                        + [pid, last.name, position_of(part), last.team_id, season.team_names[last.team_id][0],
                           last.game.day.isoformat(), split] + player_stats(part, scoring))
    return rows


def team_form_rows(season: Season) -> list[Row]:
    rows = []
    for team_id, lines in _by(season.teams, lambda t: t.team_id).items():
        for split, part in _splits(lines, lambda t: t.game.side(t.team_id),
                                   lambda t: season.rest.get((t.game.game_id, t.team_id))):
            rows.append(_season_keys(season.season)
                        + [team_id, season.team_names[team_id][0], lines[-1].game.day.isoformat(), split]
                        + team_stats(part))
    return rows


# ---- upcoming games ----------------------------------------------------------------------------


def upcoming_rows(finals: list[Game], scheduled: list[Game], team_lines: list[TeamLine],
                  names: dict[str, tuple[str, str]], today: date) -> list[Row]:
    lines = _by(team_lines, lambda t: t.team_id)
    calendar: dict[str, list[date]] = defaultdict(list)
    for g in finals + scheduled:
        for t in g.ids:
            calendar[t].append(g.day)

    def record(team_id: str) -> Row:
        regular = [t for t in lines.get(team_id, []) if t.game.season_type == "REG"]
        wins = sum(t.won for t in regular)
        return [str(wins), str(len(regular) - wins)]

    def form(team_id: str) -> Row:
        last = lines.get(team_id, [])[-10:]
        if not last:
            return ["", "", ""]
        box = [t for t in last if t.stats is not None]
        return [str(sum(t.won for t in last)), str(len(last)),
                ratio(sum(t.points - t.opp_points for t in box), fsum(t.possessions for t in box), 2, 100)]

    def rest(team_id: str, day: date) -> str:
        before = [d for d in calendar[team_id] if d < day]
        return str((day - max(before)).days - 1) if before else ""

    rows = []
    for g in scheduled:
        if today <= g.day < today + timedelta(days=UPCOMING_DAYS):
            home, away = g.ids
            rows.append([g.game_id, g.day.isoformat(), g.tipoff, g.season_type, str(int(g.neutral)),
                         home, names[home][0], away, names[away][0]]
                        + record(home) + record(away) + form(home) + form(away)
                        + [rest(home, g.day), rest(away, g.day)])
    return rows


def schedule_rows(season: int, games: list[Game], names: dict[str, tuple[str, str]]) -> list[Row]:
    rows = []
    for g in sorted(games, key=lambda g: (g.day, g.tipoff, g.game_id)):
        home, away = g.ids
        rows.append([str(season), g.season_type, g.game_id, g.day.isoformat(), g.tipoff, str(int(g.neutral)),
                     home, names[home][0], away, names[away][0], str(int(g.final))]
                    + ([str(s) for s in g.scores] if g.final else ["", ""]))
    return rows


# ---- order -------------------------------------------------------------------------------------

# Their functions return the rows in order.
IN_ORDER = ("team_games", "player_games", "schedule", "fantasy_players", "player_history")


def sorted_rows(table: str, columns: list[str], rows: list[Row]) -> list[Row]:
    """A fixed order, newest season first, so that a daily update changes few lines."""
    if table in IN_ORDER:
        return rows
    at = {c: i for i, c in enumerate(columns)}
    types = {t: i for i, t in enumerate(SEASON_TYPES)}
    splits = {s: i for i, s in enumerate(SPLITS)}
    positions = {"G": 0, "F": 1, "C": 2}

    def key(r: Row):
        def get(c: str) -> str:
            return r[at[c]] if c in at else ""
        return (-int(get("season") or 0), types.get(get("season_type"), 0), get("year_month"),
                get("game_date"), get("tipoff_et"), get("player").casefold(), int(get("player_id") or 0),
                get("is_total") != "1", int(get("team_id") or 0), splits.get(get("split"), 0),
                positions.get(get("position"), 3), get("game_id"), get("kind"), get("teams"), get("problem"))
    return sorted(rows, key=key)
