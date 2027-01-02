"""What the sheet Compare must show, worked out from the four matchup CSV files with plain Python.

Written from the rulings (roadmap 3.006, Build B) and the accepted preview, not from the formulas: it reads the CSV files
itself and imports nothing from ``nflpipe``. ``expected`` returns a value for every cell of Compare that holds a formula.
``World`` writes small made-up CSV files for the states that the published data does not have.
"""

from __future__ import annotations

import csv
import zlib
from pathlib import Path
from typing import NamedTuple

FILES = {"Upcoming": "upcoming.csv", "TeamGames": "team_games.csv", "TeamSeason": "team_season.csv",
         "TopPlayersVsOpp": "top_players_vs_opp.csv"}
BUCKETS = ("qb", "rb", "wr", "te", "k", "dst", "off", "total")
POSITIONS = ("QB", "RB", "WR", "TE", "K")
ROUND = {"WC": "Wild card", "DIV": "Divisional round", "CON": "Conference championship", "SB": "Super Bowl"}
SEASON_ROWS, MEETING_ROWS = 12, 24


class Pick(NamedTuple):
    game: str = ""
    team_a: str = ""
    team_b: str = ""
    home: str = ""


def read(folder: Path, table: str) -> list[dict[str, str]]:
    with open(folder / FILES[table], encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def mean(rows, column: str):
    values = [float(r[column]) for r in rows if r[column] != ""]
    return sum(values) / len(values) if values else "-"


def record(rows) -> str:
    return "-".join(str(sum(r["result"] == x for r in rows)) for x in "WLT")


def whole(text: str):
    return int(text) if text != "" else ""


def expected(folder: Path, pick: Pick) -> dict[str, object]:
    upcoming, games, seasons, players = (read(folder, t) for t in FILES)
    out: dict[str, object] = {}
    manual = bool(pick.team_a and pick.team_b)
    game = next((u for u in upcoming if u["label"] == pick.game), None) if pick.game else None
    if manual:
        a, b = pick.team_a, pick.team_b
        venue = {"Team A": "Home", "Team B": "Away", "Neutral site": "Neutral", "": "Unknown"}[pick.home]
    elif game:
        a, b, venue = game["home"], game["away"], "Neutral" if game["neutral"] == "1" else "Home"
    else:
        a = b = venue = ""
    loaded = [bool(games), bool(seasons), bool(players)]
    ready = all(loaded)
    ok = ready and a != "" and b != "" and a != b
    years = [int(g["season"]) for g in games]
    latest, first = (max(years), min(years)) if ready else (0, 0)
    na, nb = (a, b) if ok else ("A", "B")

    # the pickers
    note = ""
    if game:
        when = f', listed for {game["game_date"]}' + (f' {game["game_time"]} ET' if game["game_time"] else "") + "; may change"
        note = f'Week {game["week"]}' + (when if game["game_date"] else ", no date listed yet")
    out["G6"] = note
    for row in (9, 14, 27):
        out[f"C{row}"], out[f"G{row}"] = a, b
    words = {"Home": ("HOME", "AWAY"), "Away": ("AWAY", "HOME"), "Neutral": ("NEUTRAL SITE",) * 2,
             "Unknown": ("HOME TEAM NOT SET",) * 2, "": ("", "")}[venue]
    out["C10"], out["G10"] = words

    # the status line: the first that applies
    if not ready:
        if any(loaded):
            status = "Some tables are not loaded: click Data > Refresh All and wait until it has finished."
        elif upcoming:
            status = ("The points tables are not loaded. If a refresh is running, wait. If Excel showed an error, click Data > Refresh All again. "
                      "If nothing changes, the tables are empty at the source.")
        else:
            status = "No data yet: click Data > Refresh All and wait (about 2 minutes the first time), then pick a game."
    elif pick.team_a and not pick.team_b:
        status = "Team A is filled but Team B is empty: pick Team B, or clear Team A to use the game."
    elif pick.team_b and not pick.team_a:
        status = "Team B is filled but Team A is empty: pick Team A, or clear Team B to use the game."
    elif pick.game and not game and not manual:
        status = "The picked game is no longer in the list of upcoming games: pick a game again, or pick two teams."
    elif not a:
        status = "Pick an upcoming game, or two teams." if upcoming else "No upcoming games on file: pick two teams."
    elif a == b:
        status = "Pick two different teams."
    else:
        week = max(int(g["week"]) for g in games if int(g["season"]) == latest)
        status = (f"Data through {latest} week {week}. Orange = fewer than 5 games (2 for players, 3 for head-to-head rows). "
                  "Green = better team in the row.")
    out["B11"] = status

    # A. groups of games, then seasons
    mine = {t: sorted((g for g in games if g["team"] == t), key=lambda g: -int(g["team_game_no"])) for t in (a, b)} if ok else {}
    groups = [("All games", lambda gs: gs)] + [(v, lambda gs, v=v: [g for g in gs if g["venue"] == v]) for v in ("Home", "Away", "Neutral")]
    groups += [(f"Last {n} games played, incl. playoffs, across seasons", lambda gs, n=n: gs[:n]) for n in (3, 5)]
    groups += [(f"Season {latest} (latest)" if ready else "Latest season", lambda gs: [g for g in gs if int(g["season"]) == latest]),
               (f"Seasons before {latest}" if ready else "Seasons before the latest", lambda gs: [g for g in gs if int(g["season"]) < latest])]

    def four(row: int, col: str, rows) -> None:
        """Games, offense scored, offense allowed, D/ST scored."""
        c = ord(col)
        for k, v in enumerate(["", "", "", ""] if rows is None else [len(rows)] + [mean(rows, m) for m in ("ff_off", "ffa_off", "ff_dst")]):
            out[f"{chr(c + k)}{row}"] = v

    for col, team in (("C", a), ("G", b)):
        out[f"{col}16"] = record(mine[team]) if ok else ""
        for i, (label, choose) in enumerate(groups):
            out[f"B{17 + i}"] = label
            four(17 + i, col, choose(mine[team]) if ok else None)
    start = max(first, latest - SEASON_ROWS + 1)
    for i in range(SEASON_ROWS):
        year = start + i if ok and start + i <= latest else ""
        out[f"B{29 + i}"] = year
        for col, team in (("C", a), ("G", b)):
            four(29 + i, col, [g for g in mine[team] if int(g["season"]) == year] if year else None)

    # B. head to head
    out["B62"] = f"B. Head to head since {first}" if ready else "B. Head to head"
    for col, text in zip("DEFGHIJ", (f"{na} W-L-T", f"{na} real points", f"{nb} real points", f"{na} offense", f"{nb} offense", f"{na} D/ST", f"{nb} D/ST")):
        out[f"{col}63"] = text
    met = [g for g in mine[a] if g["opponent"] == b] if ok else []
    for row, label, v in ((64, "", None), (65, " at home", "Home"), (66, " away", "Away"), (67, " at a neutral site", "Neutral")):
        if label:
            out[f"B{row}"] = na + label
        some = [g for g in met if v in (None, g["venue"])]
        values = [len(some), record(some)] + [mean(some, m) for m in ("points_for", "points_against", "ff_off", "ffa_off", "ff_dst", "ffa_dst")]
        for col, v2 in zip("CDEFGHIJ", values):
            out[f"{col}{row}"] = v2 if ok else ""
    open_games = sum(g["points_for"] == "" for g in met)
    out["B68"] = ("" if not ok else f"No meetings on file ({first} to now)." if not met else
                  f"Only {len(met)} meeting(s) on file: a very small sample." if len(met) < 3 else f"{len(met)} meetings on file, newest first below.")
    out["B69"] = (f"{open_games} meeting(s) without a final score yet: not counted in W-L-T and average real points. The D/ST points of such a "
                  "game are not complete.") if open_games else ""
    for col, text in zip("CDEFGHIJ", (f"{na} at", f"{na} result", f"Score {na}-{nb}", f"Margin for {na}" if ok else "Margin (A)", f"{na} offense",
                                      f"{na} D/ST", f"{nb} offense", f"{nb} D/ST")):
        out[f"{col}70"] = text
    for i in range(MEETING_ROWS):
        values = [""] * 9
        if i < len(met):
            g = met[i]
            final = g["points_for"] != ""
            values = [f'{g["game_date"]}   ' + ROUND.get(g["game_type"], f'Week {g["week"]}'), g["venue"], g["result"] if final else "no score yet",
                      f'{g["points_for"]}-{g["points_against"]}' if final else "no score yet",
                      int(g["points_for"]) - int(g["points_against"]) if final else "-"]
            values += [float(g[m]) for m in ("ff_off", "ff_dst", "ffa_off", "ffa_dst")]
        for col, v in zip("BCDEFGHIJ", values):
            out[f"{col}{71 + i}"] = v
    out["B95"] = (f"{len(met) - MEETING_ROWS} older meeting(s) not shown: the list has room for the latest {MEETING_ROWS}. "
                  "The averages above count them all.") if len(met) > MEETING_ROWS else ""

    # C. offense against defense, in the latest season with a row for both teams and the league
    table = {(int(s["season"]), s["team"]): s for s in seasons}
    year = max((y for y, t in table if ok and all((y, x) in table for x in (a, b, "LEAGUE"))), default=0)
    tail = "offense v defense by position (regular season, per game)"
    out["B97"] = (f"C. Latest season: {tail}" if not ok else
                  "C. No season on file in which both teams have a regular-season game" if not year else
                  f"C. Season {year}, the latest one with games of both teams: {tail}" if year < latest else f"C. Season {year}: {tail}")
    out["B100"] = f"Games played in {year}" if year else "Games played"
    sa, sb, league = (table[year, t] if year else None for t in (a, b, "LEAGUE"))
    regular = {t: [g for g in mine.get(t, ()) if g["season_type"] == "REG" and int(g["season"]) == year] for t in (a, b)}
    out["C100"], out["G100"] = (whole(s["games"]) if s else "" for s in (sa, sb))
    for col, x, y, own, other, t, u in (("C", na, nb, sa, sb, a, b), ("G", nb, na, sb, sa, b, a)):
        out[f"{col}98"] = f"{x} offense v {y} defense"
        c = [chr(ord(col) + k) for k in range(4)]
        out[f"{c[0]}99"], out[f"{c[1]}99"], out[f"{c[3]}99"] = f"{x} scores", f"{y} allows", f"{y} rank (1 = allows the most)"
        for i, bucket in enumerate(("qb", "rb", "wr", "te", "k", "off", "dst")):
            values = [""] * 4
            if year:
                values = [float(own[f"ff_{bucket}_avg"]), float(other[f"ffa_{bucket}_avg"]), float(league[f"ff_{bucket}_avg"]),
                          int(other[f"ffa_{bucket}_rank"])]
                if bucket in ("off", "dst"):                                # from the games, so that they equal block A (B27)
                    values[:2] = mean(regular[t], f"ff_{bucket}"), mean(regular[u], f"ffa_{bucket}")
            for cc, v in zip(c, values):
                out[f"{cc}{101 + i}"] = v

    # D. players
    out["B110"] = "D. Players in these meetings (optional): top 3 per position by total FF_ESPN_League points" + (f", {first} to now" if ready else "")
    top = {(p["team"], p["opponent"], p["position_group"], int(p["rank"])): p for p in players}
    for col, x, y, side in (("C", a, b, "A"), ("G", b, a, "B")):
        out[f"{col}111"] = f"{x} players (on {x}, v {y})" if ok else f"Team {side} players"
        c = ord(col)
        for i, (position, rank) in enumerate((p, r) for p in POSITIONS for r in (1, 2, 3)):
            p = top.get((x, y, position, rank)) if ok else None
            out[f"{col}{113 + i}"] = p["player_display_name"] if p else ""
            out[f"{chr(c + 2)}{113 + i}"] = int(p["games"]) if p else ""
            out[f"{chr(c + 3)}{113 + i}"] = float(p["ff_avg"]) if p else ""
    return out


# ---------------------------------------------------------------- made-up tables
class Game(NamedTuple):
    season: int
    week: int
    away: str
    home: str
    score: tuple[int, int] | None = (20, 17)    # away, home; None: no final score yet
    neutral: bool = False
    kind: str = "REG"


def points(*what) -> float:
    """A made-up number of points, always the same for the same game, team and position."""
    return (zlib.crc32("|".join(map(str, what)).encode()) % 6000) / 100


class World:
    """Four CSV files made from a list of games. ``headers`` are the published ones."""

    def __init__(self, folder: Path, headers: dict[str, list[str]], games: list[Game] = (), upcoming: list[dict] = (),
                 leave_out: tuple[str, ...] = (), no_league: tuple[int, ...] = ()) -> None:
        self.folder = folder
        folder.mkdir(parents=True)
        rows = {"TeamGames": self.team_games(sorted(games, key=lambda g: (g.season, g.week)))}
        rows["TeamSeason"] = [r for r in self.team_season(rows["TeamGames"]) if r["team"] != "LEAGUE" or r["season"] not in no_league]
        rows["TopPlayersVsOpp"] = self.players(rows["TeamGames"])
        rows["Upcoming"] = [{"season": 2027, "season_type": "REG", "game_type": "REG", "neutral": 0, "game_id": u["label"], **u} for u in upcoming]
        for table, name in FILES.items():
            with open(folder / name, "w", encoding="utf-8", newline="") as fh:
                w = csv.DictWriter(fh, headers[table], lineterminator="\n")
                w.writeheader()
                if table not in leave_out:
                    w.writerows(rows[table])

    @staticmethod
    def team_games(games) -> list[dict]:
        rows, count = [], {}
        for g in games:
            pts = {t: {b: points(g.season, g.week, t, b) for b in BUCKETS[:6]} for t in (g.away, g.home)}
            for p in pts.values():
                p["off"] = round(sum(p[b] for b in BUCKETS[:5]), 2)
                p["total"] = round(p["off"] + p["dst"], 2)
            for k, (team, opp) in enumerate(((g.away, g.home), (g.home, g.away))):
                n = count[team] = count.get(team, 0) + 1
                s = count[team, g.season] = count.get((team, g.season), 0) + 1
                row = {"game_id": f"{g.season}_{g.week:02}_{g.away}_{g.home}", "season": g.season, "season_type": "REG" if g.kind == "REG" else "POST",
                       "game_type": g.kind, "week": g.week, "game_date": f"{g.season}-10-{g.week:02}", "team": team, "opponent": opp,
                       "venue": "Neutral" if g.neutral else ("Away", "Home")[k], "team_game_no": n, "season_game_no": s}
                if g.score:
                    own, other = g.score[k], g.score[1 - k]
                    row |= {"points_for": own, "points_against": other, "result": "W" if own > other else "L" if own < other else "T"}
                row |= {f"ff_{b}": pts[team][b] for b in BUCKETS} | {f"ffa_{b}": pts[opp][b] for b in BUCKETS}
                rows.append(row)
        return rows

    @staticmethod
    def team_season(team_games) -> list[dict]:
        rows = []
        regular = [r for r in team_games if r["season_type"] == "REG"]
        for season in sorted({r["season"] for r in regular}):
            these = [r for r in regular if r["season"] == season]
            block = []
            for team in sorted({r["team"] for r in these}) + ["LEAGUE"]:
                own = [r for r in these if team in (r["team"], "LEAGUE")]
                block.append({"season": season, "team": team, "games": len(own)} | {
                    f"{side}_{b}_avg": round(sum(r[f"{side}_{b}"] for r in own) / len(own), 2) for side in ("ff", "ffa") for b in BUCKETS})
            for name in [c for c in block[0] if c.endswith("_avg")]:
                for r in block[:-1]:
                    r[name.replace("_avg", "_rank")] = 1 + sum(x[name] > r[name] for x in block[:-1])
            rows += block
        return rows

    @staticmethod
    def players(team_games) -> list[dict]:
        rows = []
        for team, opp in sorted({(r["team"], r["opponent"]) for r in team_games}):
            met = sum((r["team"], r["opponent"]) == (team, opp) for r in team_games)
            for position in sorted(POSITIONS):
                for rank in range(1, 6 if position in ("RB", "WR") else 3):       # fewer than three QB, TE and K
                    n = max(1, met - rank)
                    avg = round(points(team, opp, position) / rank - (3 if position == "K" else 0), 2)      # may be below zero
                    rows.append({"team": team, "opponent": opp, "position_group": position, "rank": rank, "player_id": f"00-{len(rows):07}",
                                 "player_display_name": f"{team} {position} O'Name & Co {rank}", "games": n, "ff_sum": round(avg * n, 2), "ff_avg": avg,
                                 "key": f"{team}|{opp}|{position}|{rank}"})
        return rows
