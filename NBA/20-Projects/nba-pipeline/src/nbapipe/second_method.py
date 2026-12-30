"""Second method: recalculate the published tables from the raw files by a separate route.

Written from 00-Governance/TABLES.md alone and sharing no code with the main pipeline, so
that a mistake in either one shows up as a disagreement. Each season is loaded into an
in-memory SQLite database and the tables are rebuilt with SQL. player_history.csv, which spans
all seasons, is instead added up from the player_games files, which are compared as well.
"""

from __future__ import annotations

import csv
import datetime as dt
import random
import sqlite3
from collections import Counter
from pathlib import Path
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")
MAX_MESSAGES = 50
FIRST_SEASON_WITH_EXTRAS = 2019  # points in the paint, on fast breaks and off turnovers
UNMARKED_SEASON = 2024  # the source left out some did-not-play marks
READ_ERRORS = (OSError, ValueError, TypeError, LookupError, OverflowError, csv.Error, sqlite3.Error)
UNREADABLE = (ValueError, OverflowError)
POSITIONS = {"G": "G", "PG": "G", "SG": "G", "F": "F", "SF": "F", "PF": "F", "C": "C"}
NO_RESULT = ("POSTPONED", "CANCEL", "SUSPEND", "FORFEIT")
LAST_N = {"LAST5": 5, "LAST10": 10, "LAST20": 20}
MIN_LAST_SEASON = 10  # games a player needs in last season for it to count in the mix
LAST_SEASON_WEIGHT = 10  # games it then counts as
ROSTER_SIZES = range(10, 26)  # players per team; with fewer or more, the file is wrong
CONFIG_COLS = "stat meaning second_id player_id game_id game_date played".split()

# Our name -> source column, for statistics present in both box score files.
BOX = {
    "fgm": "field_goals_made", "fga": "field_goals_attempted",
    "fg3m": "three_point_field_goals_made", "fg3a": "three_point_field_goals_attempted",
    "ftm": "free_throws_made", "fta": "free_throws_attempted",
    "oreb": "offensive_rebounds", "dreb": "defensive_rebounds",
    "ast": "assists", "stl": "steals", "blk": "blocks", "tov": "turnovers",
}
PLAYER_BOX = {**BOX, "reb": "rebounds", "pf": "fouls", "pts": "points", "pm": "plus_minus"}
EXTRAS = {"paint": "points_in_paint", "fastbreak": "fast_break_points", "offtov": "turnover_points"}
PLAYER_SUMS = [*PLAYER_BOX, "min", "starter", "dd", "td"]
TEAM_SUMS = [*BOX, *EXTRAS]

# ---------------------------------------------------------------- column lists of TABLES.md

SEASON_COLS = ["season", "season_label"]
MONTH_COLS = ["year_month", "month"]
PLAYER_STATS = (
    "games starts minutes min_pg pts_pg reb_pg ast_pg fg3m_pg stl_pg blk_pg tov_pg "
    "pra_pg pr_pg pa_pg ra_pg sb_pg oreb_pg dreb_pg pf_pg plus_minus_pg "
    "fgm_pg fga_pg fg3a_pg ftm_pg fta_pg fg_pct fg3_pct ft_pct efg_pct ts_pct dd td"
).split()
SIDE_STATS = (
    "reb_pg oreb_pg ast_pg stl_pg blk_pg tov_pg fg3m_pg fg3a_pg fta_pg "
    "fg_pct fg3_pct ft_pct efg_pct ts_pct tov_rate oreb_rate ft_rate "
    "paint_pts_pg fastbreak_pts_pg pts_off_tov_pg"
).split()
TEAM_STATS = [
    *"games wins losses box_games pts_pg opp_pts_pg margin_pg pace off_rtg def_rtg net_rtg".split(),
    *SIDE_STATS, *("opp_" + c for c in SIDE_STATS),
]
DEFENSE_STATS = (
    "box_games pts_pg reb_pg ast_pg fg3m_pg stl_pg blk_pg tov_pg pra_pg fg_pct fg3_pct"
).split()
DEFENSE_EXTRA = (  # added later, so after the fantasy columns
    "oreb_pg dreb_pg pf_pg fgm_pg fga_pg fg3a_pg ftm_pg fta_pg dd td"
).split()
UPCOMING_COLS = [
    *"game_id game_date tipoff_et season_type neutral_site".split(),
    *"home_team_id home_team away_team_id away_team".split(),
    *"home_wins home_losses away_wins away_losses".split(),
    *(f"{s}_last10_{c}" for s in ("home", "away") for c in ("wins", "games", "net_rtg")),
    "home_rest_days", "away_rest_days",
]
GAME_STATS = ("min pts reb ast fg3m stl blk tov oreb dreb pf plus_minus "
              "fgm fga fg3a ftm fta").split()
GAME_COLS = [
    *"season season_type game_id game_date game_no player_id player position".split(),
    *"team_id team home_away opponent_id opponent team_score opponent_score starter".split(),
    *GAME_STATS,
]
TEAM_GAME_COLS = (
    "season season_type game_id game_date team_id team home_away "
    "opponent_id opponent team_score opponent_score "
    "minutes reb ast fg3m stl blk tov oreb dreb fgm fga fg3a ftm fta "
    "paint_pts fastbreak_pts pts_off_tov"
).split()
SCHEDULE_COLS = (
    "season season_type game_id game_date tipoff_et neutral_site "
    "home_team_id home_team away_team_id away_team final home_score away_score"
).split()
MIX_STATS = [*(c for c in GAME_STATS if c != "plus_minus"), "dd", "td"]
FANTASY_COLS = [
    *"season player_id player position team_id team".split(),
    *"games last_game_date missed last_season_games".split(), *("mix_" + c for c in MIX_STATS),
]
HISTORY_PARTS = {"now": (0, 0), "past3": (1, 3), "past5": (1, 5), "past9": (1, 9)}  # seasons ago
HISTORY_STATS = "games min pts reb ast fg3m stl blk tov oreb pf fgm fga fg3a ftm fta dd td".split()
HISTORY_COLS = ["season", "player_id", "player", "split",
                *(f"{part}_{c}" for part in HISTORY_PARTS for c in HISTORY_STATS)]
KEYS = {
    "player_seasons": ["season", "season_type", "player_id", "team_id"],
    "player_months": ["season", "season_type", "year_month", "player_id", "team_id"],
    "player_form": ["season", "player_id", "split"],
    "team_seasons": ["season", "season_type", "team_id"],
    "team_months": ["season", "season_type", "year_month", "team_id"],
    "team_form": ["season", "team_id", "split"],
    "defense_by_position": ["season", "season_type", "team_id", "position"],
    "upcoming_games": ["game_id"],
    "team_games": ["game_id", "team_id"],
    "player_games": ["game_id", "player_id"],
    "schedule": ["game_id"],
    "fantasy_players": ["player_id"],
    "player_history": ["player_id", "split"],
}
# Tables with a promised row order.
SORTED = ("team_games", "player_games", "schedule", "fantasy_players", "player_history")
ONE_SEASON = ("player_form", "team_form", "upcoming_games", *SORTED[1:])


def table_columns(table: str, scoring: list[str]) -> list[str]:
    """The columns a published table must have."""
    fantasy = [f"fp_{name}_pg" for name in scoring]
    season_type = [*SEASON_COLS, "season_type"]
    player, team = ["player_id", "player", "position"], ["team_id", "team"]
    return {
        "player_seasons": [*season_type, *player, *team, "is_total", *PLAYER_STATS, *fantasy],
        "player_months": [*season_type, *MONTH_COLS, *player, *team, "is_total",
                          *PLAYER_STATS, *fantasy],
        "player_form": [*SEASON_COLS, *player, *team, "last_game_date", "split",
                        *PLAYER_STATS, *fantasy],
        "team_seasons": [*season_type, *team, *TEAM_STATS],
        "team_months": [*season_type, *MONTH_COLS, *team, *TEAM_STATS],
        "team_form": [*SEASON_COLS, *team, "last_game_date", "split", *TEAM_STATS],
        "defense_by_position": [*season_type, *team, "position", *DEFENSE_STATS, *fantasy,
                                *DEFENSE_EXTRA],
        "team_games": TEAM_GAME_COLS,
        "upcoming_games": UPCOMING_COLS,
        "player_games": [*GAME_COLS, *(f"fp_{name}" for name in scoring)],
        "schedule": SCHEDULE_COLS,
        "fantasy_players": FANTASY_COLS,
        "player_history": HISTORY_COLS,
    }[table]


# ---------------------------------------------------------------- reading


def read_csv(path: Path) -> list[dict[str, str]]:
    with open(path, encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def read_config(path: Path) -> list[dict[str, str]]:
    """A settings file as Excel may save it: outer spaces and empty rows and columns ignored."""
    with open(path, encoding="utf-8-sig", newline="") as handle:
        rows = [[cell.strip() for cell in row] for row in csv.reader(handle)]
    header, *rows = [row for row in rows if any(row)]
    if any(any(row[len(header):]) for row in rows):
        raise ValueError(f"{path.name} has a value outside its columns")
    header = [h.lower() if h.lower() in CONFIG_COLS else h for h in header]
    return [{h: row[i] if i < len(row) else "" for i, h in enumerate(header) if h} for row in rows]


def read_optional(path: Path) -> list[dict[str, str]]:
    return read_config(path) if path.is_file() else []


def read_columns(path: Path, columns: list[str]):
    """Yield the named columns of a raw file as tuples of text, one per record."""
    csv.field_size_limit(50_000_000)
    with open(path, encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, [])
        missing = [c for c in columns if c not in header]
        if missing:
            raise ValueError(f"{path.name} lacks the columns {missing}")
        places = [header.index(c) for c in columns]
        for record in reader:
            if record:
                yield tuple(record[i].strip() if i < len(record) else "" for i in places)


def whole(text: str) -> int | None:
    """'37.0' or '+4' as an integer; blank as None. Anything else is UNREADABLE."""
    if text == "":
        return None
    number = float(text)
    if number != int(number) or abs(number) > 1e15:
        raise ValueError(f"not a whole number: {text!r}")
    return int(number)


def whole_or_none(text: str) -> int | None:
    try:
        return whole(text)
    except UNREADABLE:
        return None


def true(text: str) -> bool:
    return text.lower() in ("true", "1", "1.0")


def ratio(top, bottom, factor=1):
    """factor x top / bottom, or None when it does not apply."""
    return None if top is None or not bottom else factor * top / bottom


def label(season: int) -> str:
    return f"{season - 1}-{season % 100:02d}"


def read_scoring(config_dir: Path) -> dict[str, dict[str, float]]:
    """Scoring set name -> {statistic: value}."""
    rows = read_config(config_dir / "fantasy_scoring.csv")
    stats = [r["stat"].lower() for r in rows]
    wrong = sorted({s for s in stats if s not in PLAYER_SUMS or stats.count(s) > 1})
    if wrong:
        raise ValueError(f"fantasy_scoring.csv has unknown or repeated statistics: {wrong}")
    return {name: {stat: float(r[name] or 0) for stat, r in zip(stats, rows)}
            for name in rows[0] if name not in ("stat", "meaning")}


def read_id_fixes(config_dir: Path) -> dict[str, str]:
    """Second ID -> player ID. An ID listed as its own is a namesake, who keeps it."""
    return {r["second_id"]: r["player_id"] for r in read_config(config_dir / "player_id_fixes.csv")
            if r["second_id"] != r["player_id"]}


def read_date_fixes(config_dir: Path) -> dict[str, str]:
    """Game ID -> the right date."""
    return {r["game_id"]: dt.date.fromisoformat(r["game_date"]).isoformat()
            for r in read_optional(config_dir / "game_date_fixes.csv")}


def read_line_fixes(config_dir: Path) -> dict[tuple[str, str], bool]:
    """(Game ID, player ID) -> whether the player played, whatever the source says."""
    return {(r["game_id"], r["player_id"]): {"0": False, "1": True}[r["played"]]
            for r in read_optional(config_dir / "player_line_fixes.csv")}


def read_roster(raw_dir: Path, seasons: list[int], config_dir: Path,
                latest: dict[int, int]) -> dict[int, tuple] | None:
    """Player ID -> (team, name, position), from the first of the seasons' files that counts.

    One counts when every team has a full roster and at least half of the players in `latest`,
    the teams of the latest games, are still on that team. None when no file does.
    """
    fixes = read_id_fixes(config_dir)
    columns = ["athlete_id", "team_id", "display_name", "position_abbreviation"]
    for season in seasons:
        roster = {}
        try:
            for pid, team, name, position in read_columns(raw_dir / f"rosters_{season}.csv",
                                                          columns):
                pid, team = whole_or_none(pid), whole_or_none(team)
                if pid and team in range(1, 31):
                    pid = int(fixes.get(str(pid), pid))
                    roster.setdefault(pid, (team, name, POSITIONS.get(position.upper())))
        except READ_ERRORS:
            continue
        sizes = Counter(team for team, _, _ in roster.values())
        stayed = [team == latest[pid] for pid, (team, _, _) in roster.items() if pid in latest]
        if (all(sizes[team] in ROSTER_SIZES for team in range(1, 31))
                and 2 * sum(stayed) >= len(stayed)):
            return roster
    return None


def read_names(path: Path, book: Season) -> dict[int, str]:
    """The name each player must have, in every table.

    It is recalculated for the players whose last season is this one. The others' comes from
    player_seasons.csv, where the check of their own last season covers it.
    """
    try:
        rows = [(int(r["player_id"]), int(r["season"]), r["player"]) for r in read_csv(path)]
    except READ_ERRORS:
        return {}  # compare() reports the file
    own, latest = book.names(), {}
    for pid, season, name in rows:
        latest[pid] = max(latest.get(pid, (0, "")), (season, name))
    return {pid: own.get(pid, name) if season == book.season else name
            for pid, (season, name) in latest.items()}


# ---------------------------------------------------------------- one season in SQLite


def season_type(source_type: str, headline: str) -> str | None:
    if source_type == "2":
        text = headline.lower()
        cup = "cup" in text or "in-season tournament" in text
        return "CUP" if cup and ("championship" in text or text.endswith(" final")) else "REG"
    return {"3": "POST", "5": "PLAYIN"}.get(source_type)


def load_schedule(db: sqlite3.Connection, path: Path, dates: dict[str, str]) -> dict[int, str]:
    """Fill `slate`: each game twice, once per team, final (final=1) or still to play (0).

    Games that are over without a usable result are left out. Returns the team abbreviations.
    """
    columns = (
        "game_id date game_date time_valid neutral_site season_type notes_headline status_period "
        "status_type_name status_type_state home_id away_id home_score away_score "
        "home_abbreviation away_abbreviation"
    ).split()
    games, teams = [], {}
    for record in read_columns(path, columns):
        g = dict(zip(columns, record))
        home, away = whole_or_none(g["home_id"]) or 0, whole_or_none(g["away_id"]) or 0
        if not (1 <= home <= 30 and 1 <= away <= 30):
            continue
        status, scores = g["status_type_name"].upper(), [None, None]
        if final := status == "STATUS_FINAL":
            scores = [whole_or_none(g["home_score"]) or 0, whole_or_none(g["away_score"]) or 0]
            if min(scores) <= 0 or scores[0] == scores[1]:
                continue
        elif g["status_type_state"] == "post" or any(word in status for word in NO_RESULT):
            continue
        kind = season_type(g["season_type"], g["notes_headline"])
        if kind is None:
            continue
        start = dt.datetime.fromisoformat(g["date"].replace("Z", "+00:00")).astimezone(EASTERN)
        timed = true(g["time_valid"])
        date = dates.get(g["game_id"], start.date().isoformat() if timed else g["game_date"])
        tip = start.strftime("%H:%M") if timed else None
        periods = whole_or_none(g["status_period"]) or 4
        games.append((g["game_id"], date, tip, kind, int(true(g["neutral_site"])), int(final),
                      48 + 5 * max(0, periods - 4), home, away, *scores))
        teams[home], teams[away] = g["home_abbreviation"], g["away_abbreviation"]
    db.execute("CREATE TABLE games (gid TEXT PRIMARY KEY, date, tip, kind, neutral, final, mins,"
               " home, away, hs, aws)")
    db.executemany("INSERT INTO games VALUES (?,?,?,?,?,?,?,?,?,?,?)", games)
    db.executescript("""
        CREATE TABLE slate AS
        WITH s AS (SELECT *, ROW_NUMBER() OVER (ORDER BY date, tip, gid) AS seq FROM games)
        SELECT gid, seq, date, substr(date, 1, 7) AS ym, kind, final, mins, home AS team,
               away AS opp, hs AS pts, aws AS opp_pts, CASE neutral WHEN 0 THEN 'HOME' END AS site
        FROM s UNION ALL
        SELECT gid, seq, date, substr(date, 1, 7), kind, final, mins, away, home, aws, hs,
               CASE neutral WHEN 0 THEN 'AWAY' END
        FROM s;
        CREATE TABLE tg AS
        SELECT *, pts > opp_pts AS win,
               ROW_NUMBER() OVER (PARTITION BY team ORDER BY seq DESC) AS recency,
               MAX(0, CAST(julianday(date) - julianday(LAG(date) OVER
                           (PARTITION BY team ORDER BY seq)) AS INTEGER) - 1) AS rest
        FROM slate WHERE final = 1;
        CREATE UNIQUE INDEX tg_key ON tg (gid, team);
    """)
    return teams


def load_players(db: sqlite3.Connection, path: Path, season: int, fixes: dict[str, str],
                 lines: dict[tuple[str, str], bool]) -> None:
    """Fill `pg`: one row per player who played in a final game.

    Games with players on one side only are left out. Overtime is then set to what the
    players' minutes give, where both teams' minutes agree.
    """
    stats = list(PLAYER_BOX)
    columns = ["game_id", "athlete_id", "athlete_display_name", "team_id",
               "athlete_position_abbreviation", "starter", "did_not_play", "reason", "minutes",
               *PLAYER_BOX.values()]
    known = set(map(tuple, db.execute("SELECT gid, team FROM tg")))
    finals = {gid for gid, _ in known}
    records = [r for r in read_columns(path, columns) if r[0] in finals]
    own_id = {(r[0], r[1]) for r in records if r[1] not in fixes}
    rows = []
    for gid, pid, name, team, position, starter, dnp, reason, minutes, *values in records:
        # True or False from player_line_fixes.csv, by either ID; None when not listed.
        listed = lines.get((gid, pid), lines.get((gid, fixes.get(pid, pid))))
        if minutes == "" or listed is False or (true(dnp) and not listed):
            continue
        if pid in fixes and (gid, fixes[pid]) in own_id:
            continue
        try:
            pid, team, played = whole(fixes.get(pid, pid)), whole(team), whole(minutes)
            numbers = [whole(v) or 0 for v in values]
        except UNREADABLE:
            continue
        if pid is None or (gid, team) not in known:
            continue
        if (season == UNMARKED_SEASON and not listed
                and played == 0 and not any(numbers) and not reason):
            continue
        s = dict(zip(stats, numbers))
        tens = sum(s[c] >= 10 for c in ("pts", "reb", "ast", "stl", "blk"))
        rows.append((gid, pid, name, team, POSITIONS.get(position.upper()),
                     int(true(starter)), played, *numbers, int(tens >= 2), int(tens >= 3)))
    names = ["gid", "pid", "name", "team", "pos", "starter", "min", *stats, "dd", "td"]
    db.execute(f"CREATE TABLE raw_pg ({', '.join(names)}, PRIMARY KEY (gid, pid))")
    # OR IGNORE keeps the first of repeated rows, here and in load_teams.
    db.executemany(f"INSERT OR IGNORE INTO raw_pg VALUES ({','.join('?' * len(names))})", rows)
    db.execute("""DELETE FROM raw_pg WHERE gid IN
                  (SELECT gid FROM raw_pg GROUP BY gid HAVING COUNT(DISTINCT team) < 2)""")
    carried = ", ".join("p." + n for n in names if n not in ("gid", "team"))
    db.execute(f"""
        CREATE TABLE pg AS SELECT t.gid, t.team, t.opp, t.seq, t.date, t.ym, t.kind, t.site,
               t.rest, {carried}, ROW_NUMBER() OVER (PARTITION BY p.pid ORDER BY t.seq DESC) recency
        FROM raw_pg p JOIN tg t USING (gid, team)""")
    db.execute("""
        WITH side AS (SELECT gid, MAX(0, ROUND((SUM(min) - 240) / 25.0)) AS extra
                      FROM pg GROUP BY gid, team),
             fits AS (SELECT gid, MIN(extra) AS extra FROM side
                      GROUP BY gid HAVING MIN(extra) = MAX(extra))
        UPDATE tg SET mins = 48 + 5 * (SELECT extra FROM fits WHERE fits.gid = tg.gid)
        WHERE gid IN (SELECT gid FROM fits)""")


def load_teams(db: sqlite3.Connection, path: Path, season: int) -> None:
    """Fill `tb`: `tg` plus the statistics of the team (o_) and its opponent (d_).

    Unless both team rows are there and fit the score, both are added up from the players.
    """
    columns = ["game_id", "team_id", *BOX.values(), *EXTRAS.values()]
    scores = {(g, t): p for g, t, p in db.execute("SELECT gid, team, pts FROM tg")}
    rows = []
    for gid, team, *values in read_columns(path, columns):
        try:
            team, *numbers = map(whole, (team, *values))
        except UNREADABLE:
            continue
        if (gid, team) not in scores:
            continue
        box, extras = numbers[:len(BOX)], numbers[len(BOX):]
        possible = range(scores[gid, team] + 1 if season >= FIRST_SEASON_WITH_EXTRAS else 0)
        rows.append((gid, team, *box, *(v if v in possible else None for v in extras)))
    db.execute(f"CREATE TABLE ts (gid, team, {', '.join(TEAM_SUMS)}, PRIMARY KEY (gid, team))")
    db.executemany(f"INSERT OR IGNORE INTO ts VALUES (?,?{',?' * len(TEAM_SUMS)})", rows)
    db.execute(f"DELETE FROM ts WHERE {' + '.join(BOX)} IS NULL")  # any blank statistic
    db.executescript(f"""
        CREATE TEMP TABLE short AS SELECT DISTINCT gid FROM pg WHERE gid NOT IN (
            SELECT gid FROM ts JOIN tg USING (gid, team)
            WHERE 2 * fgm + fg3m + ftm = pts GROUP BY gid HAVING COUNT(*) = 2);
        DELETE FROM ts WHERE gid IN short;
        INSERT INTO ts SELECT gid, team, {', '.join(f'SUM({c})' for c in BOX)}, NULL, NULL, NULL
        FROM pg WHERE gid IN short GROUP BY gid, team;
        DELETE FROM ts WHERE gid IN (SELECT gid FROM ts GROUP BY gid HAVING COUNT(*) < 2);""")
    both = ", ".join(f"o.{c} AS o_{c}, d.{c} AS d_{c}" for c in TEAM_SUMS)
    db.execute(f"""
        CREATE TABLE tb AS SELECT t.*, o.gid IS NOT NULL AND d.gid IS NOT NULL AS box,
               (o.fga - o.oreb + o.tov + 0.44 * o.fta
                + d.fga - d.oreb + d.tov + 0.44 * d.fta) / 2 AS poss, {both}
        FROM tg t LEFT JOIN ts o ON o.gid = t.gid AND o.team = t.team
                  LEFT JOIN ts d ON d.gid = t.gid AND d.team = t.opp""")


# ---------------------------------------------------------------- aggregation


def player_measures(t: sqlite3.Row, scoring: dict) -> dict:
    """The statistics columns from a row of totals."""
    n = t["n"]
    out = {"games": n, "starts": t["starter"], "minutes": t["min"], "dd": t["dd"], "td": t["td"]}
    for c in ("min pts reb ast fg3m stl blk tov oreb dreb pf fgm fga fg3a ftm fta").split():
        out[c + "_pg"] = ratio(t[c], n)
    for name, parts in {"pra": ("pts", "reb", "ast"), "pr": ("pts", "reb"), "pa": ("pts", "ast"),
                        "ra": ("reb", "ast"), "sb": ("stl", "blk"), "plus_minus": ("pm",)}.items():
        out[name + "_pg"] = ratio(sum(t[p] for p in parts), n)
    out.update(shooting(t, "", t["pts"]))
    for name, values in scoring.items():
        out[f"fp_{name}_pg"] = ratio(sum(v * t[s] for s, v in values.items()), n)
    return out


def shooting(t: sqlite3.Row, side: str, points) -> dict:
    fgm, fga, fg3m, fg3a, ftm, fta = (t[side + c] for c in "fgm fga fg3m fg3a ftm fta".split())
    if fga is None:
        return dict.fromkeys(("fg_pct", "fg3_pct", "ft_pct", "efg_pct", "ts_pct"))
    return {
        "fg_pct": ratio(fgm, fga), "fg3_pct": ratio(fg3m, fg3a), "ft_pct": ratio(ftm, fta),
        "efg_pct": ratio(fgm + 0.5 * fg3m, fga), "ts_pct": ratio(points, 2 * (fga + 0.44 * fta)),
    }


def side_measures(t: sqlite3.Row, own: str, other: str, points) -> dict:
    """Columns reb_pg to pts_off_tov_pg for one side."""
    n = t["box"]
    if not n:
        return dict.fromkeys(SIDE_STATS)
    out = {c + "_pg": ratio(t[own + c], n)
           for c in "oreb ast stl blk tov fg3m fg3a fta".split()}
    out["reb_pg"] = ratio(t[own + "oreb"] + t[own + "dreb"], n)
    out.update(shooting(t, own, points))
    out["tov_rate"] = ratio(t[own + "tov"], t["poss"])
    out["oreb_rate"] = ratio(t[own + "oreb"], t[own + "oreb"] + t[other + "dreb"])
    out["ft_rate"] = ratio(t[own + "ftm"], t[own + "fga"])
    for name, column in (("paint", "paint_pts_pg"), ("fastbreak", "fastbreak_pts_pg"),
                         ("offtov", "pts_off_tov_pg")):
        out[column] = ratio(t[own + name], t[f"n_{own}{name}"])
    return out


def team_measures(t: sqlite3.Row) -> dict:
    n, scored, allowed, poss = t["box"], t["pts"], t["opp_pts"], t["poss"]
    out = {
        "games": t["n"], "wins": t["wins"], "losses": t["n"] - t["wins"], "box_games": n,
        "pts_pg": ratio(scored, n), "opp_pts_pg": ratio(allowed, n),
        "margin_pg": ratio(scored - allowed, n), "pace": ratio(poss, t["mins"], 48),
        "off_rtg": ratio(scored, poss, 100), "def_rtg": ratio(allowed, poss, 100),
        "net_rtg": ratio(scored - allowed, poss, 100),
    }
    out.update(side_measures(t, "o_", "d_", scored))
    out.update({"opp_" + c: v for c, v in side_measures(t, "d_", "o_", allowed).items()})
    return out


def grouped(db: sqlite3.Connection, sums: str, table: str, keys: list[str], where: str = "1",
            having: str = "1") -> list[sqlite3.Row]:
    """Totals of `table` per key."""
    group = ", ".join(keys)
    return db.execute(f"SELECT {group}, {sums} FROM {table} WHERE {where} GROUP BY {group} "
                      f"HAVING {having}").fetchall()


PLAYER_SQL = "COUNT(*) AS n, " + ", ".join(f"SUM({c}) AS {c}" for c in PLAYER_SUMS)
TEAM_SQL = ", ".join([
    "COUNT(*) AS n, SUM(win) AS wins, SUM(box) AS box",
    *(f"SUM({c} * box) AS {c}" for c in ("pts", "opp_pts", "mins")), "SUM(poss) AS poss",
    *(f"SUM({s}{c}) AS {s}{c}" for s in ("o_", "d_") for c in TEAM_SUMS),
    *(f"COUNT({s}{c}) AS n_{s}{c}" for s in ("o_", "d_") for c in EXTRAS),
])


def positions(db: sqlite3.Connection, keys: list[str], where: str = "1") -> dict:
    """The most listed position per key; in a tie, the more recent one."""
    k = ", ".join(keys)
    query = f"""SELECT * FROM (
        SELECT {k}, pos, ROW_NUMBER() OVER (PARTITION BY {k}
               ORDER BY COUNT(*) DESC, MAX(seq) DESC) AS place
        FROM pg WHERE pos IS NOT NULL AND {where} GROUP BY {k}, pos) WHERE place = 1"""
    return {tuple(r)[:len(keys)]: r["pos"] for r in db.execute(query)}


def mix(now, latest, before) -> dict:
    """What to expect per game, from totals of this season, its last 10 games and last season."""
    if before and before["n"] < MIN_LAST_SEASON:
        before = None
    out = {}
    for c in MIX_STATS:
        value = ratio(before[c], before["n"]) if before else None
        if now:
            extra = LAST_SEASON_WEIGHT if before else 0
            average = (now[c] + extra * (value or 0)) / (now["n"] + extra)
            value = 0.7 * average + 0.3 * latest[c] / latest["n"]
        out["mix_" + c] = value
    return out


def split_filters() -> dict[str, str]:
    return {"SEASON": "1", **{s: f"recency <= {n}" for s, n in LAST_N.items()},
            "HOME": "site = 'HOME'", "AWAY": "site = 'AWAY'",
            "REST0": "rest = 0", "REST1": "rest = 1", "REST2PLUS": "rest >= 2"}


class Season:
    """One season's raw files, and the tables recalculated from them."""

    def __init__(self, season: int, raw_dir: Path, config_dir: Path,
                 schedule_only: bool = False, without_teams: bool = False):
        self.season = season
        self.scoring = read_scoring(config_dir)
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.teams = load_schedule(self.db, raw_dir / f"nba_schedule_{season}.csv",
                                   read_date_fixes(config_dir))
        self.teams[0] = "LEAGUE"
        if not schedule_only:
            load_players(self.db, raw_dir / f"player_box_{season}.csv", season,
                         read_id_fixes(config_dir), read_line_fixes(config_dir))
        if not schedule_only and not without_teams:
            load_teams(self.db, raw_dir / f"team_box_{season}.csv", season)

    def close(self) -> None:
        self.db.close()

    def names(self) -> dict[int, str]:
        """Each player's spelling in the latest game played."""
        return dict(self.db.execute("SELECT pid, name FROM pg WHERE recency = 1").fetchall())

    def latest_teams(self) -> dict[int, int]:
        return dict(self.db.execute("SELECT pid, team FROM pg WHERE recency = 1").fetchall())

    def _row(self, **columns) -> dict:
        row = {"season": self.season, "season_label": label(self.season), **columns}
        if "year_month" in row:
            row["month"] = int(row["year_month"][5:])
        return row

    def players(self, monthly: bool) -> list[dict]:
        period = ["kind", "ym"] if monthly else ["kind"]
        single, total = [*period, "pid", "team"], [*period, "pid"]
        traded = grouped(self.db, PLAYER_SQL, "pg", total, having="COUNT(DISTINCT team) > 1")
        combined = {tuple(t[k] for k in total) for t in traded}
        out = []
        for rows, keys in ((grouped(self.db, PLAYER_SQL, "pg", single), single), (traded, total)):
            listed = positions(self.db, keys)
            for t in rows:
                is_tot = keys is total
                row = self._row(season_type=t["kind"], player_id=t["pid"],
                                position=listed.get(tuple(t[k] for k in keys)),
                                team_id=0 if is_tot else t["team"],
                                team="TOT" if is_tot else self.teams[t["team"]],
                                is_total=int(is_tot or tuple(t[k] for k in total) not in combined),
                                **({"year_month": t["ym"]} if monthly else {}))
                out.append({**row, **player_measures(t, self.scoring)})
        return out

    def player_form(self) -> list[dict]:
        latest = {r["pid"]: r for r in
                  self.db.execute("SELECT pid, team, date FROM pg WHERE recency = 1")}
        out = []
        for split, where in split_filters().items():
            listed = positions(self.db, ["pid"], where)
            for t in grouped(self.db, PLAYER_SQL, "pg", ["pid"], where):
                last = latest[t["pid"]]
                out.append({**self._row(player_id=t["pid"], position=listed.get((t["pid"],)),
                                        team_id=last["team"], team=self.teams[last["team"]],
                                        last_game_date=last["date"], split=split),
                            **player_measures(t, self.scoring)})
        return out

    def team_table(self, monthly: bool) -> list[dict]:
        period = ["kind", "ym"] if monthly else ["kind"]
        out = []
        for keys in ([*period, "team"], period):
            for t in grouped(self.db, TEAM_SQL, "tb", keys):
                team = t["team"] if "team" in keys else 0
                row = self._row(season_type=t["kind"], team_id=team, team=self.teams[team],
                                **({"year_month": t["ym"]} if monthly else {}))
                out.append({**row, **team_measures(t)})
        return out

    def team_form(self) -> list[dict]:
        latest = dict(self.db.execute("SELECT team, date FROM tg WHERE recency = 1").fetchall())
        return [{**self._row(team_id=t["team"], team=self.teams[t["team"]], split=split,
                             last_game_date=latest[t["team"]]), **team_measures(t)}
                for split, where in split_filters().items()
                for t in grouped(self.db, TEAM_SQL, "tb", ["team"], where)]

    def defense(self) -> list[dict]:
        """Each team's opponents by position: all three groups wherever it has a box score."""
        out = []
        for keys in (["kind", "opp"], ["kind"]):
            games = {tuple(r)[:-1]: r["n"] for r in grouped(
                self.db, "COUNT(DISTINCT gid || ' ' || opp) AS n", "pg", keys)}
            totals = {tuple(t[k] for k in (*keys, "pos")): t for t in grouped(
                self.db, PLAYER_SQL, "pg", [*keys, "pos"], "pos IS NOT NULL")}
            zeros = self.db.execute(
                "SELECT 0 AS n, " + ", ".join(f"0 AS {c}" for c in PLAYER_SUMS)).fetchone()
            for key, n in games.items():
                team = key[1] if len(key) > 1 else 0
                for position in "GFC":
                    t = dict(totals.get((*key, position), zeros)) | {"n": n}
                    measures = {**player_measures(t, self.scoring), "box_games": n}
                    out.append({**self._row(season_type=key[0], team_id=team,
                                            team=self.teams[team], position=position),
                                **{c: v for c, v in measures.items()
                                   if c in DEFENSE_STATS + DEFENSE_EXTRA
                                   or c.startswith("fp_")}})
        return out

    def team_games(self) -> list[dict]:
        """A team's own totals are blank in a game that lacks the statistics of either team."""
        plain = ", ".join(f"o_{c} AS {c}" for c in BOX)
        return [{"season": self.season, "season_type": t["kind"], "game_id": t["gid"],
                 "game_date": t["date"], "team_id": t["team"], "team": self.teams[t["team"]],
                 "home_away": t["site"] or "NEUTRAL", "opponent_id": t["opp"],
                 "opponent": self.teams[t["opp"]], "team_score": t["pts"],
                 "opponent_score": t["opp_pts"], **{c: t[c] for c in TEAM_GAME_COLS[11:]}}
                for t in self.db.execute(f"""
                    SELECT *, CASE box WHEN 1 THEN mins END AS minutes, o_oreb + o_dreb AS reb,
                           {plain}, o_paint AS paint_pts, o_fastbreak AS fastbreak_pts,
                           o_offtov AS pts_off_tov
                    FROM tb ORDER BY date, CAST(gid AS INTEGER), team""")]

    def _team_state(self, team: int) -> dict:
        """Regular-season record and last-10 form; form is blank before the first game."""
        won, played = self.db.execute(
            "SELECT COALESCE(SUM(win), 0), COUNT(*) FROM tg WHERE team = ? AND kind = 'REG'",
            (team,)).fetchone()
        state = {"wins": won, "losses": played - won,
                 "last10_wins": None, "last10_games": None, "last10_net_rtg": None}
        if self.db.execute("SELECT COUNT(*) FROM tg WHERE team = ?", (team,)).fetchone()[0]:
            t = grouped(self.db, TEAM_SQL, "tb", ["team"], f"team = {team} AND recency <= 10")[0]
            state |= {"last10_wins": t["wins"], "last10_games": t["n"],
                      "last10_net_rtg": team_measures(t)["net_rtg"]}
        return state

    def upcoming(self, today: dt.date) -> list[dict]:
        window = (today.isoformat(), (today + dt.timedelta(days=6)).isoformat())
        rest = {(r["gid"], r["team"]): r["rest"] for r in self.db.execute(
            "SELECT gid, team, MAX(0, CAST(julianday(date) - julianday(LAG(date) OVER "
            "(PARTITION BY team ORDER BY seq)) AS INTEGER) - 1) AS rest FROM slate")}
        out = []
        for g in self.db.execute("SELECT * FROM games WHERE final = 0 AND date BETWEEN ? AND ?",
                                 window).fetchall():
            row = {"game_id": g["gid"], "game_date": g["date"], "tipoff_et": g["tip"],
                   "season_type": g["kind"], "neutral_site": g["neutral"]}
            for side in ("home", "away"):
                team = g[side]
                row |= {f"{side}_team_id": team, f"{side}_team": self.teams[team],
                        f"{side}_rest_days": rest[g["gid"], team]}
                row |= {f"{side}_{c}": v for c, v in self._team_state(team).items()}
            out.append(row)
        return out

    def player_games(self) -> list[dict]:
        out = []
        for r in self.db.execute("""
                SELECT p.*, p.pm AS plus_minus, t.pts AS scored, t.opp_pts AS allowed,
                       ROW_NUMBER() OVER (PARTITION BY p.pid ORDER BY p.seq) AS game_no
                FROM pg p JOIN tg t ON t.gid = p.gid AND t.team = p.team
                ORDER BY p.date, p.gid, p.team, p.pid"""):
            row = {"season": self.season, "season_type": r["kind"], "game_id": r["gid"],
                   "game_date": r["date"], "game_no": r["game_no"], "player_id": r["pid"],
                   "position": r["pos"], "team_id": r["team"], "team": self.teams[r["team"]],
                   "home_away": r["site"] or "NEUTRAL", "opponent_id": r["opp"],
                   "opponent": self.teams[r["opp"]], "team_score": r["scored"],
                   "opponent_score": r["allowed"], "starter": r["starter"]}
            row |= {c: r[c] for c in GAME_STATS}
            row |= {f"fp_{name}": float(sum(v * r[s] for s, v in values.items()))
                    for name, values in self.scoring.items()}
            out.append(row)
        return out

    def schedule(self) -> list[dict]:
        return [{"season": self.season, "season_type": g["kind"], "game_id": g["gid"],
                 "game_date": g["date"], "tipoff_et": g["tip"], "neutral_site": g["neutral"],
                 "home_team_id": g["home"], "home_team": self.teams[g["home"]],
                 "away_team_id": g["away"], "away_team": self.teams[g["away"]],
                 "final": g["final"], "home_score": g["hs"], "away_score": g["aws"]}
                for g in self.db.execute("SELECT * FROM games ORDER BY date, tip, gid")]

    def regular_totals(self, last: int = 1000) -> dict[int, sqlite3.Row]:
        """Each player's totals over the latest regular-season games."""
        games = """(SELECT *, ROW_NUMBER() OVER (PARTITION BY pid ORDER BY seq DESC) AS place
                    FROM pg WHERE kind = 'REG')"""
        return {t["pid"]: t
                for t in grouped(self.db, PLAYER_SQL, games, ["pid"], f"place <= {last}")}

    def fantasy(self, before: Season | None, roster: dict[int, tuple] | None,
                coming: bool = False) -> list[dict]:
        """`before` is last season; without a roster each player has the latest game's team.

        `coming`: schedule.csv already holds the next season, so nobody is missing games.
        """
        now, latest = self.regular_totals(), self.regular_totals(10)
        old = before.regular_totals() if before else {}
        teams = self.latest_teams()
        dates = dict(self.db.execute(
            "SELECT pid, MAX(date) FROM pg WHERE kind = 'REG' GROUP BY pid").fetchall())
        played = self.db.execute("SELECT DISTINCT team, date FROM tg WHERE kind = 'REG' "
                                 "AND gid IN (SELECT gid FROM pg)").fetchall()
        listed = positions(self.db, ["pid"])
        if roster is None:
            roster = {pid: (team, None, None) for pid, team in teams.items()}
        out = []
        for pid in sorted(teams.keys() | roster.keys()):
            team, name, position = roster.get(pid, (None, None, None))
            date = dates.get(pid)
            missed = sum(t == team and d > (date or "") for t, d in played)
            out.append({"season": self.season, "player_id": pid, "player": name,
                        "position": listed.get((pid,)) if pid in teams else position,
                        "team_id": team, "team": self.teams.get(team),
                        "games": now[pid]["n"] if pid in now else 0, "last_game_date": date,
                        "missed": missed if team and not coming else None,
                        "last_season_games": old[pid]["n"] if pid in old else 0,
                        **mix(now.get(pid), latest.get(pid), old.get(pid))})
        return out


def history(data_dir: Path, seasons: list[int]) -> list[dict]:
    """player_history.csv, from the published player_games, fantasy_players and teams files."""
    current = max(seasons)
    names = {int(r["player_id"]): r["player"] for r in read_csv(data_dir / "fantasy_players.csv")}
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE teams (id INTEGER PRIMARY KEY, team)")
    db.executemany("INSERT INTO teams VALUES (?,?)",
                   read_columns(data_dir / "teams.csv", ["team_id", "team"]))
    given = HISTORY_STATS[1:-2]  # double-doubles and triple-doubles are counted here
    db.execute(f"CREATE TABLE listed (ago, site, pid, opp, {', '.join(given)})")
    columns = ["home_away", "player_id", "opponent_id", *given]
    for season in seasons:
        path = data_dir / "player_games" / f"player_games_{season}.csv"
        lines = ((site, *map(int, numbers)) for site, *numbers in read_columns(path, columns))
        db.executemany(f"INSERT INTO listed VALUES (?,?,?,?{',?' * len(given)})",
                       ((current - season, *line) for line in lines if line[1] in names))
    db.execute("""
        CREATE TABLE lines AS SELECT *, 1 AS games, tens >= 2 AS dd, tens >= 3 AS td FROM (
            SELECT *, (pts > 9) + (reb > 9) + (ast > 9) + (stl > 9) + (blk > 9) AS tens
            FROM listed)""")
    sums = ", ".join(f"SUM({c} * (ago BETWEEN {first} AND {last})) AS {part}_{c}"
                     for part, (first, last) in HISTORY_PARTS.items() for c in HISTORY_STATS)
    rows = db.execute(f"""
        SELECT pid, split, {sums} FROM (
            SELECT 0 AS place, 'ALL' AS split, * FROM lines
            UNION ALL SELECT 1, site, * FROM lines WHERE site = 'HOME'
            UNION ALL SELECT 2, site, * FROM lines WHERE site = 'AWAY'
            UNION ALL SELECT 3, team, lines.* FROM lines LEFT JOIN teams ON id = opp)
        GROUP BY pid, place, split HAVING now_games + past9_games > 0
        ORDER BY pid, place, split""").fetchall()
    db.close()
    return [{"season": current, "player_id": r["pid"], "player": names[r["pid"]],
             **{c: r[c] for c in HISTORY_COLS[3:]}} for r in rows]


# ---------------------------------------------------------------- comparison


def difference(column: str, published: str, expected) -> str | None:
    """Why a published cell does not match, or None when it does."""
    if expected is None:
        return None if published == "" else f"is {published!r}, expected blank"
    if isinstance(expected, str):
        return None if published == expected else f"is {published!r}, expected {expected!r}"
    try:
        value = float(published)
    except ValueError:
        return f"is {published!r}, expected {expected:.6g}"
    if isinstance(expected, int):
        return None if value == expected else f"is {published!r}, expected {expected}"
    places = 3 if column.startswith("mix_") else 4 if column.endswith(("_pct", "_rate")) else 2
    allowed = 0.5 * 10 ** -places + 1e-9
    if column.startswith("margin") or "net_rtg" in column:
        allowed *= 2  # may be the difference of two rounded figures
    if not abs(value - expected) <= allowed:
        return f"is {published!r}, expected {expected:.{places + 1}f}"
    if len(published.partition(".")[2]) > places:
        return f"is {published!r}, not rounded to {places} decimals"
    return None


def choose(keys: list[tuple], table: str, sample: int, rng: random.Random) -> list[tuple]:
    """Up to `sample` keys, a quarter of them kept for combined (TOT and LEAGUE) rows."""
    if len(keys) <= sample:
        return keys
    combined = []
    if "team_id" in KEYS[table]:
        place = KEYS[table].index("team_id")
        combined = [k for k in keys if k[place] == "0"]
    chosen = rng.sample(combined, min(len(combined), -(-sample // 4)))
    rest = sorted(set(keys) - set(chosen))
    return chosen + rng.sample(rest, sample - len(chosen))


def compare(table: str, path: Path, expected: list[dict], season: int | None, scoring: list[str],
            names: dict[int, str], sample: int, rng: random.Random) -> list[str]:
    """Check the columns, the row keys and a sample of the rows of one published table."""
    where = path.name if season is None or str(season) in path.name else f"{path.name} {season}"
    if not path.is_file():
        return [f"{where}: the file is missing"]
    with open(path, encoding="utf-8-sig", newline="") as handle:
        header = next(csv.reader(handle), [])
    columns = table_columns(table, scoring)
    problems = []
    if len(header) != len(set(header)):
        problems.append(f"{where}: a column name appears twice")
    if missing := [c for c in columns if c not in header]:
        problems.append(f"{where}: columns missing: {', '.join(missing)}")
    if extra := [c for c in header if c not in columns]:
        problems.append(f"{where}: columns this check does not know: {extra}")
    keys = KEYS[table]
    if any(k not in header for k in keys):
        return problems

    published: dict[tuple, dict] = {}
    repeated = set()
    for row in read_csv(path):
        if None in row:
            problems.append(f"{where}: a row has more cells than the header: {row[None]}")
        if season is not None and table != "player_months" and row["season"] != str(season):
            continue
        key = tuple(row[k] or "" for k in keys)
        if key in published:
            repeated.add(key)
        published[key] = row
    wanted = {tuple(str(r[k]) for k in keys): r for r in expected}
    for text, group in (("repeated", repeated), ("missing", wanted.keys() - published.keys()),
                        ("not expected", published.keys() - wanted.keys())):
        if group:
            examples = "; ".join(repr(" ".join(k)) for k in sorted(group)[:5])
            problems.append(f"{where}: {len(group)} rows {text}, such as {examples}")
    if table in SORTED:
        found, stated = [k for k in published if k in wanted], [k for k in wanted if k in published]
        if wrong := next((f"{' '.join(a)}, expected {' '.join(b)}"
                          for a, b in zip(found, stated) if a != b), None):
            problems.append(f"{where}: rows not in the stated order, first at {wrong}")

    shown = [c for c in columns if c in header]
    for key in choose(sorted(wanted.keys() & published.keys()), table, sample, rng):
        want = dict(wanted[key])
        if want.get("player_id") in names:
            want["player"] = names[want["player_id"]]
        for column in shown:
            if column in want:
                if reason := difference(column, published[key][column] or "", want[column]):
                    problems.append(f"{where}: {' '.join(key)}: {column} {reason}")
    return problems


def shortened(problems: list[str]) -> list[str]:
    if len(problems) > MAX_MESSAGES:
        hidden = len(problems) - MAX_MESSAGES
        problems = [*problems[:MAX_MESSAGES], f"... and {hidden} more problems"]
    return problems


def verify_history(data_dir: Path, seasons: list[int]) -> list[str]:
    """Recalculate player_history.csv; return the disagreements found.

    To be called once, with all seasons of the update. It relies on the player_games files, so
    it proves nothing unless verify() has compared those of the same seasons.
    """
    data_dir = Path(data_dir)
    try:
        expected = history(data_dir, seasons)
    except READ_ERRORS as error:
        return [f"player_history.csv could not be recalculated: {type(error).__name__}: {error}"]
    return shortened(compare("player_history", data_dir / "player_history.csv", expected, None, [],
                             {}, len(expected), random.Random(0)))


def verify(raw_dir: Path, data_dir: Path, config_dir: Path, seasons: list[int],
           today: dt.date, sample: int = 200, seed: int = 0) -> list[str]:
    """Recalculate the published tables for `seasons`; return the disagreements found.

    player_history.csv is not among them: see verify_history().
    """
    raw_dir, data_dir, config_dir = Path(raw_dir), Path(data_dir), Path(config_dir)
    rng = random.Random(seed)
    problems: list[str] = []
    try:
        covered = {int(r["season"]) for r in read_csv(data_dir / "seasons.csv")}
        current = max(covered)
        scoring = list(read_scoring(config_dir))
    except READ_ERRORS as error:
        return [f"The second method could not start: {type(error).__name__}: {error}"]

    def load(season: int, **options) -> Season | None:
        try:
            return Season(season, raw_dir, config_dir, **options)
        except READ_ERRORS as error:
            problems.append(f"{season}: the raw files could not be read: "
                            f"{type(error).__name__}: {error}")
            return None

    for season in sorted(set(seasons), reverse=True):
        if not (book := load(season)):
            continue
        tables = {
            "player_seasons": book.players(False), "player_months": book.players(True),
            "player_games": book.player_games(),
            "team_seasons": book.team_table(False), "team_months": book.team_table(True),
            "team_games": book.team_games(), "defense_by_position": book.defense(),
        }
        if season == current:
            tables |= {"player_form": book.player_form(), "team_form": book.team_form(),
                       "upcoming_games": book.upcoming(today), "schedule": book.schedule()}
            rosters, before, coming = [season], None, False
            # The coming season's file is there from the summer until its first game is final.
            if (raw_dir / f"nba_schedule_{season + 1}.csv").is_file():
                if following := load(season + 1, schedule_only=True):
                    tables["upcoming_games"] += following.upcoming(today)
                    if games := following.schedule():
                        tables["schedule"], coming = games, True
                        rosters = [season + 1, season]
                    following.close()
            if season - 1 in covered:
                before = load(season - 1, without_teams=True)
            if before or season - 1 not in covered:
                roster = read_roster(raw_dir, rosters, config_dir, book.latest_teams())
                tables["fantasy_players"] = book.fantasy(before, roster, coming)
            if before:
                before.close()
        names = read_names(data_dir / "player_seasons.csv", book)
        for table, expected in tables.items():
            path = data_dir / f"{table}.csv"
            if table in ("player_months", "player_games"):
                path = data_dir / table / f"{table}_{season}.csv"
            problems += compare(table, path, expected, None if table in ONE_SEASON else season,
                                scoring, names, sample, rng)
        book.close()
    return shortened(problems)
