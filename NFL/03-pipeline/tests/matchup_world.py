"""A richer miniature world for the matchup tables, layered on ``miniverse`` without changing it.

    def test_something(project, upstream):
        world = MatchupWorld(project, upstream).apply()
        assert project.run() == 0

What it adds to the plain miniature data (seasons P and C, teams KC and LV):

* config: the league ``ESPN_League``, a copy of ``Custom`` (weights and bonus bands). No fixture changes;
* schedule: dates, kickoff times and venues for the four existing games (P's Super Bowl is neutral); in season C
  a final BUF-MIA 20-20 neutral tie in week 2 and unscored games in weeks 3 and 4;
* statistics in season C: team rows, players and a play for BUF and MIA, and an LV back in week 2, without whom
  KC at LV would have only a team-defense row for LV and be half loaded.

So ``team_games`` holds five games: P week 1, P's Super Bowl, C week 1, and in C week 2 the tie and KC at LV, which
has statistics but no final score yet. ``upcoming`` lists KC at LV (the open week) and the two games of week 3.

Everything is plain data that a test may change before ``apply()`` or between two runs:

* ``world.games``    list of schedule rows (dicts, see GAMES_HEADER); ``world.game(game_id)`` finds one;
* ``world.players``  season -> list of player rows (``miniverse.player_rows`` dicts, optionally with ``name``);
* ``world.teams``    season -> list of stats_team rows (dicts, all values text);
* ``world.plays``    season -> game ids that get one more harmless play. Every finished game needs at least one play,
  otherwise the G-DST gate holds the run;
* ``world.schedule_columns``  the columns written to games.csv, to drop or add one.

``apply()`` puts only the files whose bytes changed and gives each a newer Last-Modified, so a ``--seasons current``
run sees a changed old season as drifted. The years follow the calendar: never pin a digest of this data.

Season P is compared with baselines and the golden rows, so add games and players to season C only, and leave QB1 in
week 1 of either season alone.
"""

from __future__ import annotations

import csv
import gzip
import io

import miniverse
from miniverse import C, K1, NFL_METRICS, P, PLAYER_HEADER, QB1, RB1, WR1, csv_text, fantasy

from nflpipe.derive import TEAM_STAT_COLUMNS

LEAGUE = "ESPN_League"
SOURCE_LEAGUE = "Custom"
MATCHUP_FILES = ["matchup/team_games.csv", "matchup/team_season.csv", "matchup/top_players_vs_opp.csv",
                 "matchup/upcoming.csv"]
NEW_FILES = ["checks/matchup_gates.csv", *MATCHUP_FILES]

QB2, WR2, K2 = "00-0000011", "00-0000012", "00-0000013"      # BUF
QB3, TE3, FB3 = "00-0000021", "00-0000022", "00-0000023"      # MIA
CB3 = "00-0000024"                                            # MIA, in no bucket
PEOPLE = {**miniverse.PEOPLE,
          QB2: ("B. Uffalo", "QB", "QB"), WR2: ("W. Ing", "WR", "WR"), K2: ("K. Ick", "K", "SPEC"),
          QB3: ("M. Iami", "QB", "QB"), TE3: ("T. End", "TE", "TE"), FB3: ("F. Ullback", "FB", "RB"),
          CB3: ("C. Orner", "CB", "DB")}

GAMES_HEADER = miniverse.GAMES_HEADER + ["gameday", "gametime", "location"]

P_WEEK_1, P_SUPER_BOWL = f"{P}_01_KC_LV", f"{P}_02_LV_KC"
WEEK_1, OPEN_GAME, TIE = f"{C}_01_LV_KC", f"{C}_02_KC_LV", f"{C}_02_BUF_MIA"
WEEK_3 = [f"{C}_03_BUF_KC", f"{C}_03_MIA_LV"]
WEEK_4 = [f"{C}_04_KC_MIA", f"{C}_04_LV_BUF"]
STALE_GAME = f"{C}_01_BUF_MIA"
PLACEHOLDER_GAME = f"{C}_03_KC_TBD"

SCHEDULES = "schedules/games.csv"


def schedule_row(game_id: str, season: int, game_type: str, week: int, away: str, home: str, gameday: str,
                 gametime: str = "13:00", location: str = "Home", away_score="", home_score="") -> dict:
    return dict(game_id=game_id, season=season, game_type=game_type, week=week, away_team=away, away_score=away_score,
                home_team=home, home_score=home_score, gameday=gameday, gametime=gametime, location=location)


def team_row(season: int, week: int, season_type: str, game_id: str, team: str, opponent: str, **stats) -> dict:
    """One stats_team row; statistics that are not given are 0."""
    return {"season": season, "week": week, "season_type": season_type, "game_id": game_id, "team": team,
            "opponent_team": opponent, **dict.fromkeys(TEAM_STAT_COLUMNS, 0), **stats}


def player(pid: str, week: int, team: str, opp: str, st: str = "REG", **stats) -> dict:
    """One player row in the form of ``miniverse.player_rows``."""
    return dict(pid=pid, week=week, st=st, team=team, opp=opp, **stats)


def add_league(project, league: str = LEAGUE) -> None:
    """Add an active league with the rules of ``Custom`` to the project's config."""
    path = project.config / "leagues.csv"
    path.write_bytes(path.read_bytes() + f"{league},Copy of {SOURCE_LEAGUE},Yes,,\n".encode())

    path = project.config / "scoring_weights.csv"
    header, *rows = csv.reader(io.StringIO(path.read_text(encoding="utf-8"), newline=""))
    source = header.index(SOURCE_LEAGUE)
    path.write_bytes(csv_text(header[:source + 1] + [league] + header[source + 1:],
                              [r[:source + 1] + [r[source]] + r[source + 1:] for r in rows]))

    path = project.config / "bonus_rules.csv"
    header, *rows = csv.reader(io.StringIO(path.read_text(encoding="utf-8"), newline=""))
    path.write_bytes(csv_text(header, rows + [[league] + r[1:] for r in rows if r[0] == SOURCE_LEAGUE]))


def set_weight(project, metric: str, value, league: str = LEAGUE) -> None:
    """Change one scoring weight of a league."""
    def change(header, rows):
        return [[str(value) if header[i] == league and r[0] == metric else v for i, v in enumerate(r)] for r in rows]
    miniverse.rewrite(project.config / "scoring_weights.csv", change)


class MatchupWorld:
    """The world as editable data. ``league=False`` leaves the config without ``ESPN_League``."""

    def __init__(self, project, upstream, league: bool = True):
        self.project, self.upstream = project, upstream
        self.schedule_columns = list(GAMES_HEADER)
        self.games = [
            schedule_row(P_WEEK_1, P, "REG", 1, "KC", "OAK", f"{P}-09-07", "20:20", "Home", 20, 17),
            schedule_row(P_SUPER_BOWL, P, "SB", 2, "OAK", "KC", f"{P + 1}-02-08", "18:30", "Neutral", 3, 30),
            schedule_row(WEEK_1, C, "REG", 1, "OAK", "KC", f"{C}-09-10", "13:00", "Home", 10, 24),
            schedule_row(OPEN_GAME, C, "REG", 2, "KC", "OAK", f"{C}-09-18", "20:15"),
            schedule_row(TIE, C, "REG", 2, "BUF", "MIA", f"{C}-09-17", "09:30", "Neutral", 20, 20),
            schedule_row(WEEK_3[0], C, "REG", 3, "BUF", "KC", f"{C}-09-24", "16:25"),
            schedule_row(WEEK_3[1], C, "REG", 3, "MIA", "OAK", f"{C}-09-24", "13:00"),
            schedule_row(WEEK_4[0], C, "REG", 4, "KC", "MIA", f"{C}-10-01", "09:30", "Neutral"),
            schedule_row(WEEK_4[1], C, "REG", 4, "OAK", "BUF", f"{C}-10-01"),
        ]
        self.players = {P: miniverse.player_rows(P), C: miniverse.player_rows(C) + [
            player(RB1, 2, "LV", "KC", rushing_yards=45),
            player(QB2, 2, "BUF", "MIA", passing_yards=212, passing_tds=1),
            player(WR2, 2, "BUF", "MIA", receptions=5, receiving_yards=88, receiving_tds=1),
            player(K2, 2, "BUF", "MIA", fg_made=2),
            player(QB3, 2, "MIA", "BUF", passing_yards=187),
            player(TE3, 2, "MIA", "BUF", receptions=3, receiving_yards=31),
            player(FB3, 2, "MIA", "BUF", rushing_yards=17, rushing_tds=1),
            player(CB3, 2, "MIA", "BUF", receptions=1, receiving_yards=9),
        ]}
        self.teams = {season: list(csv.DictReader(io.StringIO(miniverse.team_file(season).decode(), newline="")))
                      for season in (P, C)}
        self.teams[C] += [
            team_row(C, 2, "REG", TIE, "BUF", "MIA", def_sacks=2, def_tackles_solo=21, passing_yards=212),
            team_row(C, 2, "REG", TIE, "MIA", "BUF", def_sacks=1, def_tackles_solo=18, passing_yards=187,
                     rushing_yards=17),
        ]
        self.plays = {P: [], C: [TIE]}
        self._version = 0
        if league:
            add_league(project)

    # ---- finding and writing ----

    def game(self, game_id: str) -> dict:
        return next(g for g in self.games if g["game_id"] == game_id)

    def finish(self, game_id: str, away_score: int, home_score: int) -> "MatchupWorld":
        """Give a game its final score and the play that G-DST asks for."""
        game = self.game(game_id)
        game.update(away_score=away_score, home_score=home_score)
        if game_id not in self.plays[game["season"]]:
            self.plays[game["season"]].append(game_id)
        return self

    def files(self) -> dict[str, bytes]:
        """Every upstream file of this world."""
        out = {SCHEDULES: self.schedule_file()}
        for season in (P, C):
            out[f"stats_player/stats_player_week_{season}.csv"] = self.player_file(season)
            out[f"stats_team/stats_team_week_{season}.csv"] = self.team_file(season)
            out[f"pbp/play_by_play_{season}.csv.gz"] = self.pbp_file(season)
        return out

    def apply(self) -> "MatchupWorld":
        """Publish the changed files upstream, each with a newer Last-Modified."""
        self._version += 1
        for relative, data in self.files().items():
            if self.upstream.files.get(relative, (None, ""))[0] != data:
                self.upstream.put(relative, data, f"{C}-05-01T{self._version // 60:02d}:{self._version % 60:02d}:00Z")
        return self

    def schedule_file(self) -> bytes:
        return csv_text(self.schedule_columns, [[g.get(c, "") for c in self.schedule_columns] for g in self.games])

    def schedule_rows(self) -> list[dict[str, str]]:
        """The schedule as ``ingest.read_games`` returns it, for tests that call a function directly."""
        return [{c: str(g.get(c, "")) for c in GAMES_HEADER} for g in self.games]

    def player_file(self, season: int) -> bytes:
        rows = []
        for r in self.players[season]:
            name, position, group = PEOPLE.get(r["pid"], ("", "", ""))
            name, position, group = (r.get("name", name), r.get("position", position),
                                     r.get("position_group", group))
            rows.append([r["pid"], name, name, position, group, "", season, r["week"], r["st"], r["team"], r["opp"]]
                        + [r.get(m, 0) for m in NFL_METRICS] + list(fantasy(r)))
        return csv_text(PLAYER_HEADER, rows)

    def team_file(self, season: int) -> bytes:
        header = ["season", "week", "season_type", "game_id", "team", "opponent_team"] + TEAM_STAT_COLUMNS
        return csv_text(header, [[r[c] for c in header] for r in self.teams[season]])

    def pbp_file(self, season: int) -> bytes:
        extra = []
        for game_id in self.plays[season]:
            g = self.game(game_id)
            offense, defense = (current_code(g[side]) for side in ("away_team", "home_team"))
            extra.append([game_id, season, g["week"], "REG" if g["game_type"] == "REG" else "POST", 0, 0, 0, "", "", "",
                          3, "run", offense, defense])
        text = gzip.decompress(miniverse.pbp_file(season))
        return gzip.compress(text + b"".join(csv_text(row, []) for row in extra), mtime=0)

    # ---- switches (call apply() afterwards) ----

    def half_load(self, form: str = "one_team", game_id: str = TIE) -> "MatchupWorld":
        """Take part of a season-C game's statistics away.

        ``one_team``: the home team has no rows at all (1 of 2 teams loaded);
        ``no_players``: both teams have only their team-defense row (0 of 2);
        ``no_defense``: both teams have only their player rows (0 of 2; the season's row counts still agree).
        """
        game = self.game(game_id)
        teams = [current_code(game["away_team"]), current_code(game["home_team"])]
        no_players = {"one_team": teams[1:], "no_players": teams, "no_defense": []}[form]
        no_defense = {"one_team": teams[1:], "no_players": [], "no_defense": teams}[form]
        week, season = game["week"], game["season"]
        self.players[season] = [r for r in self.players[season] if r["week"] != week or r["team"] not in no_players]
        self.teams[season] = [r for r in self.teams[season]
                              if int(r["week"]) != week or r["team"] not in no_defense]
        return self

    def add_stale_game(self) -> "MatchupWorld":
        """A cancelled week-1 game that never gets a score; its week and date lie before the last scored game."""
        self.games.append(schedule_row(STALE_GAME, C, "REG", 1, "BUF", "MIA", f"{C}-09-10"))
        return self

    def add_placeholder(self, game_type: str = "WC") -> "MatchupWorld":
        """An open week-3 game with a team that is not known yet: normal in the playoffs, a finding for ``REG``."""
        self.games.append(schedule_row(PLACEHOLDER_GAME, C, game_type, 3, "KC", "TBD", f"{C}-09-25"))
        return self

    def off_season(self) -> "MatchupWorld":
        """Every remaining game is over: KC at LV gets its score, games without statistics leave the schedule."""
        self.finish(OPEN_GAME, 21, 14)
        self.games = [g for g in self.games if g["away_score"] != ""]
        return self


def current_code(code: str) -> str:
    """The current team code: the miniature schedule still says OAK, the statistics say LV."""
    return {"OAK": "LV"}.get(code, code)


__all__ = ["C", "CB3", "FB3", "GAMES_HEADER", "K1", "K2", "LEAGUE", "MATCHUP_FILES", "MatchupWorld", "NEW_FILES",
           "OPEN_GAME", "P", "PLACEHOLDER_GAME", "P_SUPER_BOWL", "P_WEEK_1", "QB1", "QB2", "QB3", "RB1", "SCHEDULES",
           "STALE_GAME", "TE3", "TIE", "WEEK_1", "WEEK_3", "WEEK_4", "WR1", "WR2", "add_league", "player",
           "schedule_row", "set_weight", "team_row"]
