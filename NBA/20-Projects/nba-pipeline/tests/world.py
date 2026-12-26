"""A small invented league, written in the same format as the source files. No real data."""

from __future__ import annotations

import csv
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from nbapipe import settings

TEAMS = [str(i) for i in range(1, 31)]
POSITIONS = ["PG", "SG", "SF", "PF", "C", "G", "F", "C"]
BENCH = ["G", "F", "C"]          # on the roster of every team, but never in a game


class World:
    """One season. `games`, `players`, `teams` and `rosters` are source rows that a test can change before write()."""

    def __init__(self, season: int, days: int = 4, start: date | None = None, scheduled_days: int = 0):
        self.season = season
        self.games: list[dict] = []
        self.players: list[dict] = []
        self.teams: list[dict] = []
        self.rosters = [self.roster_row(team, str(int(team) * 100 + i), position)
                        for team in TEAMS for i, position in enumerate(POSITIONS + BENCH)]
        start = start or date(season - 1, 10, 20)
        for d in range(days + scheduled_days):
            for g in range(15):
                home, away = TEAMS[g], TEAMS[15 + (g + d) % 15]
                if d % 2:
                    home, away = away, home
                self.add_game(start + timedelta(days=2 * d), home, away, final=d < days)

    def add_game(self, day: date, home: str, away: str, final: bool = True, code: str = "2",
                 abbreviation: str = "STD", neutral: bool = False, periods: int = 4) -> str:
        gid = str(self.season * 100000 + len(self.games) + 1)
        tipoff = datetime.combine(day, time(19, 30), ZoneInfo("America/New_York"))
        scores = {}
        if final:
            for bonus, team in ((3, home), (0, away)):
                scores[team] = self._box(gid, team, bonus, periods)
        self.games.append({
            "game_id": gid, "season_type": code, "type_abbreviation": abbreviation,
            "status_type_name": "STATUS_FINAL" if final else "STATUS_SCHEDULED",
            "status_type_completed": str(final).lower(), "status_type_state": "post" if final else "pre",
            "date": tipoff.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "notes_headline": "",
            "status_period": f"{periods}.0" if final else "0", "neutral_site": str(neutral).lower(),
            "time_valid": "true", "game_date": day.isoformat(),
            "game_date_time": tipoff.strftime("%Y-%m-%dT%H:%M:%S.%f%z"),
            "home_id": home, "home_abbreviation": f"T{home}", "home_display_name": f"Team {home}",
            "home_score": str(scores.get(home, 0)), "away_id": away, "away_abbreviation": f"T{away}",
            "away_display_name": f"Team {away}", "away_score": str(scores.get(away, 0)),
        })
        return gid

    def _box(self, gid: str, team: str, bonus: int, periods: int) -> int:
        lines = []
        for i, position in enumerate(POSITIONS):
            vary = (int(gid) + int(team) + i) % 5
            lines.append(self.line(
                gid, team, str(int(team) * 100 + i), position,
                minutes=30 + (25 * (periods - 4)) // 8 + (1 if i == 0 and periods > 4 else 0),
                fgm=4 + vary, fga=10 + vary, fg3m=1, fg3a=3, ftm=2 + (bonus if i == 0 else 0), fta=6,
                oreb=1, dreb=3 + vary, ast=2 + vary, stl=1, blk=i % 2, tov=2, pf=2, starter=i < 5))
        self.players += lines
        self.teams.append(self.team_line(gid, team, lines))
        return sum(int(p["points"]) for p in lines)

    @staticmethod
    def line(gid, team, pid, position, minutes, fgm=0, fga=0, fg3m=0, fg3a=0, ftm=0, fta=0, oreb=0, dreb=0,
             ast=0, stl=0, blk=0, tov=0, pf=0, pm=1, starter=False, name=None, reason="COACH'S DECISION") -> dict:
        return {
            "game_id": gid, "game_date": "", "athlete_id": pid, "athlete_display_name": name or f"Player {pid}", "team_id": team,
            "minutes": str(minutes), "field_goals_made": str(fgm), "field_goals_attempted": str(fga),
            "three_point_field_goals_made": str(fg3m), "three_point_field_goals_attempted": str(fg3a),
            "free_throws_made": str(ftm), "free_throws_attempted": str(fta), "offensive_rebounds": str(oreb),
            "defensive_rebounds": str(dreb), "rebounds": str(oreb + dreb), "assists": str(ast),
            "steals": str(stl), "blocks": str(blk), "turnovers": str(tov), "fouls": str(pf),
            "plus_minus": f"{pm:+d}", "points": str(2 * fgm + fg3m + ftm), "starter": str(starter).lower(),
            "did_not_play": "false", "reason": reason, "athlete_position_abbreviation": position,
        }

    @staticmethod
    def team_line(gid, team, lines) -> dict:
        columns = ("field_goals_made field_goals_attempted three_point_field_goals_made "
                   "three_point_field_goals_attempted free_throws_made free_throws_attempted "
                   "offensive_rebounds defensive_rebounds assists steals blocks turnovers").split()
        return {"game_id": gid, "game_date": "", "team_id": team, **{c: str(sum(int(p[c]) for p in lines)) for c in columns},
                "points_in_paint": "40", "fast_break_points": "10", "turnover_points": "12"}

    @staticmethod
    def roster_row(team, pid, position, name=None) -> dict:
        return {"team_id": team, "athlete_id": pid, "display_name": name or f"Player {pid}",
                "position_abbreviation": position}

    # -- helpers for tests -----------------------------------------------------------------------

    def game(self, index: int = 0) -> dict:
        return self.games[index]

    def player_rows(self, gid: str, team: str | None = None) -> list[dict]:
        return [p for p in self.players if p["game_id"] == gid and team in (None, p["team_id"])]

    def team_row(self, gid: str, team: str) -> dict:
        return next(t for t in self.teams if t["game_id"] == gid and t["team_id"] == team)

    def write(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        for kind, rows in (("nba_schedule", self.games), ("player_box", self.players), ("team_box", self.teams),
                           ("rosters", self.rosters)):
            with (folder / settings.source_name(kind, self.season)).open("w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, list(rows[0]) if rows else settings.REQUIRED_COLUMNS[kind])
                writer.writeheader()
                writer.writerows(rows)
