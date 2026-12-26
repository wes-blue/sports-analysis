"""Second method: recalculate the published tables from the raw files by a separate route.

Written from 00-Governance/TABLES.md alone and sharing no code with the main pipeline, so
that a mistake in either one shows up as a disagreement. Each season is loaded into an
in-memory SQLite database and the tables are rebuilt with SQL.
"""

from __future__ import annotations

import csv
import datetime as dt
import random
import sqlite3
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
UPCOMING_COLS = [
    *"game_id game_date tipoff_et season_type neutral_site".split(),
    *"home_team_id home_team away_team_id away_team".split(),
    *"home_wins home_losses away_wins away_losses".split(),
    *(f"{s}_last10_{c}" for s in ("home", "away") for c in ("wins", "games", "net_rtg")),
    "home_rest_days", "away_rest_days",
]
KEYS = {
    "player_seasons": ["season", "season_type", "player_id", "team_id"],
    "player_months": ["season", "season_type", "year_month", "player_id", "team_id"],
    "player_form": ["season", "player_id", "split"],
    "team_seasons": ["season", "season_type", "team_id"],
    "team_months": ["season", "season_type", "year_month", "team_id"],
    "team_form": ["season", "team_id", "split"],
    "defense_by_position": ["season", "season_type", "team_id", "position"],
    "upcoming_games": ["game_id"],
}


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
        "defense_by_position": [*season_type, *team, "position", *DEFENSE_STATS, *fantasy],
        "upcoming_games": UPCOMING_COLS,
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


def split_filters() -> dict[str, str]:
    return {"SEASON": "1", **{s: f"recency <= {n}" for s, n in LAST_N.items()},
            "HOME": "site = 'HOME'", "AWAY": "site = 'AWAY'",
            "REST0": "rest = 0", "REST1": "rest = 1", "REST2PLUS": "rest >= 2"}


class Season:
    """One season's raw files, and the tables recalculated from them."""

    def __init__(self, season: int, raw_dir: Path, config_dir: Path,
                 schedule_only: bool = False):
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
            load_teams(self.db, raw_dir / f"team_box_{season}.csv", season)

    def close(self) -> None:
        self.db.close()

    def names(self) -> dict[int, str]:
        """Each player's spelling in the latest game played."""
        return dict(self.db.execute("SELECT pid, name FROM pg WHERE recency = 1").fetchall())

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
                                   if c in DEFENSE_STATS or c.startswith("fp_")}})
        return out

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
    places = 4 if column.endswith(("_pct", "_rate")) else 2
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

    for key in choose(sorted(wanted.keys() & published.keys()), table, sample, rng):
        want = dict(wanted[key])
        if want.get("player_id") in names:
            want["player"] = names[want["player_id"]]
        for column in columns:
            if column in header and column in want:
                if reason := difference(column, published[key][column] or "", want[column]):
                    problems.append(f"{where}: {' '.join(key)}: {column} {reason}")
    return problems


def verify(raw_dir: Path, data_dir: Path, config_dir: Path, seasons: list[int],
           today: dt.date, sample: int = 200, seed: int = 0) -> list[str]:
    """Recalculate the published tables for `seasons`; return the disagreements found."""
    raw_dir, data_dir, config_dir = Path(raw_dir), Path(data_dir), Path(config_dir)
    rng = random.Random(seed)
    problems: list[str] = []
    try:
        current = max(int(r["season"]) for r in read_csv(data_dir / "seasons.csv"))
        scoring = list(read_scoring(config_dir))
    except READ_ERRORS as error:
        return [f"The second method could not start: {type(error).__name__}: {error}"]

    names: dict[int, str] = {}
    # The current season comes first: it supplies the player names for the others.
    for season in sorted(set(seasons), key=lambda s: (s != current, -s)):
        try:
            book = Season(season, raw_dir, config_dir)
        except READ_ERRORS as error:
            problems.append(f"{season}: the raw files could not be read: "
                            f"{type(error).__name__}: {error}")
            continue
        months = data_dir / "player_months" / f"player_months_{season}.csv"
        tables = [
            ("player_seasons", data_dir / "player_seasons.csv", book.players(False)),
            ("player_months", months, book.players(True)),
            ("team_seasons", data_dir / "team_seasons.csv", book.team_table(False)),
            ("team_months", data_dir / "team_months.csv", book.team_table(True)),
            ("defense_by_position", data_dir / "defense_by_position.csv", book.defense()),
        ]
        whole_file = {"player_form", "team_form", "upcoming_games"}
        if season == current:
            names = book.names()
            upcoming = book.upcoming(today)
            if (raw_dir / f"nba_schedule_{season + 1}.csv").is_file():
                try:
                    following = Season(season + 1, raw_dir, config_dir, schedule_only=True)
                    upcoming += following.upcoming(today)
                    following.close()
                except READ_ERRORS as error:
                    problems.append(f"{season + 1}: the schedule could not be read: "
                                    f"{type(error).__name__}: {error}")
            tables += [
                ("player_form", data_dir / "player_form.csv", book.player_form()),
                ("team_form", data_dir / "team_form.csv", book.team_form()),
                ("upcoming_games", data_dir / "upcoming_games.csv", upcoming),
            ]
        for table, path, expected in tables:
            problems += compare(table, path, expected, None if table in whole_file else season,
                                scoring, names, sample, rng)
        book.close()

    if len(problems) > MAX_MESSAGES:
        hidden = len(problems) - MAX_MESSAGES
        problems = [*problems[:MAX_MESSAGES], f"... and {hidden} more problems"]
    return problems
