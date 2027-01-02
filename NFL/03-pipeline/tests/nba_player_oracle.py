"""What ``Player Form`` must show, worked out from the tables without its formulas."""

from __future__ import annotations

from datetime import date

from nba_matchup_oracle import early
from screens_oracle import NAMES

FEW, NO_DATA = 5, "No data yet. Click Data > Refresh All."
POSITION = {"QB": ("Quarterback", "quarterbacks"), "RB": ("Running back", "running backs"), "WR": ("Wide receiver", "wide receivers"), "TE": ("Tight end", "tight ends"), "K": ("Kicker", "kickers"),
            "DST": ("Defense and special teams", "D/STs")}
ROUND = {"WC": "Wild card", "DIV": "Divisional", "CON": "Conf. final", "SB": "Super Bowl"}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
LETTERS = "DEFGHIJKLMNOPQR"
RECEIVER = "Targets,Catches,Rec yds,Rec TD,Carries,Rush yds,Rush TD,Touches,Total yds,Total TD,Fum. lost,Catch%,Yds/catch,Yds/target,FPTS"
LABELS = {
    "QB": "Comp.,Attempts,Pass yds,Pass TD,INT,Carries,Rush yds,Rush TD,Total yds,Total TD,Fum. lost,Comp%,Yds/att,Yds/carry,FPTS", "WR": RECEIVER, "TE": RECEIVER,
    "RB": "Carries,Rush yds,Rush TD,Targets,Catches,Rec yds,Rec TD,Touches,Total yds,Total TD,Fum. lost,Yds/carry,Catch%,Yds/catch,FPTS",
    "K": "FG made,FG tried,FG missed,XP made,XP tried,XP missed,,,Points,,,FG%,XP%,,FPTS", "DST": "Sacks,INT,Fum. rec.,Takeaways,Pts allow.,Yds allow.,,,,,,,,,FPTS"}


def total(g: dict, label: str, position: str) -> tuple[float, float | None]:
    """For one game or one row of a defense: what counts, and the attempts behind it (None: count games). KeyError: not in this table."""
    passer = position == "QB"
    simple = {"Comp.": "completions", "Attempts": "attempts", "Pass yds": "passing_yards", "Pass TD": "passing_tds", "Carries": "carries", "Rush yds": "rushing_yards", "Rush TD": "rushing_tds",
              "Targets": "targets", "Catches": "receptions", "Rec yds": "receiving_yards", "Rec TD": "receiving_tds", "Fum. lost": "fumbles_lost_total", "FPTS": "fantasy_points", "FG made": "fg_made",
              "FG missed": "fg_missed", "XP made": "pat_made", "XP missed": "pat_missed", "Sacks": "dst_sacks", "Fum. rec.": "dst_fumble_recoveries", "Pts allow.": "dst_points_allowed", "Yds allow.": "dst_yards_allowed",
              "INT": "dst_interceptions" if position == "DST" else "passing_interceptions"}
    if label in simple:
        return g[simple[label]] or 0, None
    match label:
        case "Touches": return g["carries"] + g["receptions"], None
        case "Total yds": return g["rushing_yards"] + g["passing_yards" if passer else "receiving_yards"], None
        case "Total TD": return g["rushing_tds"] + g["passing_tds" if passer else "receiving_tds"], None
        case "FG tried": return g["fg_made"] + g["fg_missed"], None
        case "XP tried": return g["pat_made"] + g["pat_missed"], None
        case "Points": return 3 * g["fg_made"] + g["pat_made"], None
        case "Takeaways": return g["dst_interceptions"] + g["dst_fumble_recoveries"], None
        case "Comp%": return 100 * g["completions"], g["attempts"]
        case "Yds/att": return g["passing_yards"], g["attempts"]
        case "Yds/carry": return g["rushing_yards"], g["carries"]
        case "Catch%": return 100 * g["receptions"], g["targets"]
        case "Yds/catch": return g["receiving_yards"], g["receptions"]
        case "Yds/target": return g["receiving_yards"], g["targets"]
        case "FG%": return 100 * g["fg_made"], g["fg_made"] + g["fg_missed"]
        case "XP%": return 100 * g["pat_made"], g["pat_made"] + g["pat_missed"]
    raise ValueError(label)


SINGLE = ("Comp.", "Attempts", "Pass yds", "Pass TD", "INT", "Carries", "Rush yds", "Rush TD", "Targets", "Catches", "Rec yds", "Rec TD", "FG made", "XP made", "FPTS")      # one column of the table


def average(games: list[dict], label: str, position: str) -> float | None:
    if not label or not games:
        return None
    parts = [total(g, label, position) for g in games]
    below = len(games) if parts[0][1] is None else sum(b for _, b in parts)
    return sum(a for a, _ in parts) / below if below else None


class Players:
    def __init__(self, data: dict[str, list[list]], columns: dict[str, list[str]], today: date) -> None:
        rows = {t: [dict(zip(columns[t], r)) for r in data[t]] for t in ("PlayerGames", "TeamGames", "DefenseRanks", "Upcoming", "About")}
        self.today, self.upcoming = today, rows["Upcoming"]
        self.season = rows["About"][0]["data_season"] if rows["About"] else None
        self.early = early(self.season, rows["About"][0]["data_week"] if rows["About"] else 0, rows["TeamGames"])
        self.first = min((g["season"] for g in rows["TeamGames"]), default=None)
        self.team_games = {(g["team"], g["season"], g["week"]): g for g in rows["TeamGames"]}
        opening: dict[tuple, int] = {}
        for t, s, w in self.team_games:
            opening[t, s] = min(w, opening.get((t, s), 99))
        self.opening = opening
        self.defense: dict[str, dict[str, dict]] = {}
        for r in rows["DefenseRanks"]:
            if r["season"] == self.season and r["setting"] == "all":
                self.defense.setdefault(r["position"], {})[r["defense"]] = r
        by_id: dict[str, list[dict]] = {}
        for p in rows["PlayerGames"]:
            by_id.setdefault(p["player_id"], []).append(p)
        same: dict[str, int] = {}
        for games in by_id.values():
            games.sort(key=lambda g: (-g["season"], -g["week"]))
            same[games[0]["player"]] = same.get(games[0]["player"], 0) + 1
        self.games = {g[0]["player"] + (f" ({g[0]['position']})" if same[g[0]["player"]] > 1 else ""): g for g in by_id.values()}

    def when(self, g: dict) -> str:
        t = self.team_games[g["team"], g["season"], g["week"]]
        return f"{g['season']} {ROUND.get(t['game_type'], 'week ' + str(g['week']))}, {MONTHS[t['gameday'].month - 1]} {t['gameday'].day}"

    def rest(self, g: dict) -> int:
        return 0 if g["week"] == self.opening[g["team"], g["season"]] else self.team_games[g["team"], g["season"], g["week"]]["rest_days"]

    def counted(self, name: str) -> dict[str, list[dict]]:
        games = self.games[name]
        season = [g for g in games if g["season"] == games[0]["season"]]
        return {"Season, all games": season, "Last 5": games[:5], "Last 3": games[:3], "Home": [g for g in season if g["venue"] == "Home"], "Away": [g for g in season if g["venue"] == "Away"],
                "Short": [g for g in season if 0 < self.rest(g) <= 5], "Long": [g for g in season if self.rest(g) >= 9]}

    def next_game(self, name: str) -> dict | None:
        latest = self.games[name][0]
        return next((u for u in self.upcoming if latest["team"] in (u["home"], u["away"])), None) if latest["season"] == self.season else None

    def tab(self, player: object = "Josh Allen", type: str = "Regular season", stat: str = "Pass yds", number: object = 250) -> dict[str, object]:
        """Cell: value of every formula cell."""
        hit = next((n for n in self.games if isinstance(player, str) and n.lower() == player.lower()), None) if self.season else None
        out: dict[str, object] = {}
        games = self.games[hit] if hit else []
        position = games[0]["position"] if hit else "QB"
        labels = LABELS[position].split(",")
        latest = games[0]["season"] if hit else None
        put = lambda row, values: out.update({f"{a}{row}": v for a, v in zip(LETTERS, values)})
        for row in (8, 19, 26, 42):
            put(row, labels)
        put(3, [x in ("Fum. lost", "FG missed", "XP missed", "Pts allow.", "Yds allow.") or x == "INT" and position == "QB" for x in labels])
        counted = self.counted(hit) if hit else {}
        season = counted.get("Season, all games", [])
        out["B6"] = (NO_DATA if not self.season else "Pick a player." if not player else "This name is not in the list." if not hit else
                     f"Few games in {latest}: {len(season)}. The averages say little yet." if len(season) < FEW else "")
        coming = self.next_game(hit) if hit else None
        out["H4"] = out["H5"] = ""
        if hit:
            team = f"{games[0]['team']} {NAMES[games[0]['team']]}"
            out["H4"] = f"{POSITION[position][0]}, {'' if latest == self.season else 'last team '}{team}. Latest game: {self.when(games[0])}." + ("" if latest == self.season else f" No games in {self.season}.")
            if coming:
                foe = coming["away"] if coming["home"] == games[0]["team"] else coming["home"]
                how = "on a neutral field against" if coming["neutral"] == 1 else "against" if coming["home"] == games[0]["team"] else "at"
                late = " The date has passed; the result is not in this copy." if coming["gameday"] and coming["gameday"] < self.today else ""
                out["H5"] = f"Next game: {coming['kickoff']}{' ET' if coming['gametime'] else ''} {how} {foe}.{late}"
            elif latest == self.season:
                out["H5"] = "No coming game in this copy."
        # The latest season
        out["B8"] = f"{latest} season, per game" if hit else "This season, per game"
        for row, key in enumerate(("Season, all games", "Last 5", "Last 3", "Home", "Away", "Short", "Long"), 9):
            out[f"C{row}"] = len(counted[key]) if hit else ""
            put(row, [average(counted.get(key, []), x, position) for x in labels])
        out["B18"] = self.early
        # The next opponent
        ranks = self.defense.get(position, {})
        out["B19"] = f"What {foe} allows to {POSITION[position][1]}" if coming else "Next opponent"
        mine = ranks.get(foe) if coming else None
        out["C20"] = mine["games"] if mine else ""

        def allowed(row: dict | None, tail: str = "") -> list[float | None]:
            if row is None:
                return [None] * 15
            values = []
            sums = {k: round(v * row["games"]) if isinstance(v, (int, float)) else v for k, v in row.items()}       # whole numbers, so that equal is equal
            for x in labels:
                try:
                    if x and x not in SINGLE and not tail:
                        a, b = total(sums, x, position)
                        b = row["games"] if b is None else b
                        values.append(a / b if b else None)
                        continue
                    a, b = total({k: row[k + tail] for k in row if k + tail in row}, x, position) if x else (None, None)
                    values.append(None if a is None or b == 0 else a / (b or 1))
                except KeyError:
                    values.append(None)
            return values
        put(20, allowed(mine))
        put(21, allowed(mine, "_league"))
        everyone = [allowed(r) for r in ranks.values()]
        put(22, [None if v is None else 1 + sum(o[j] is not None and round(o[j], 9) > round(v, 9) for o in everyone) for j, v in enumerate(allowed(mine))])
        # The seasons
        for i in range(10):
            year = self.season - i if self.season and self.season - i >= self.first else None
            found = [g for g in games if g["season"] == year and g["season_type"] == ("POST" if type == "Playoffs" else "REG")]
            out[f"B{27 + i}"] = str(year or "") + (f"  {found[0]['team']}{' (2+ teams)' if len({g['team'] for g in found}) > 1 else ''}" if found else "")
            out[f"C{27 + i}"] = len(found) or ""
            put(27 + i, [average(found, x, position) for x in labels])
        out["B37"] = "Grey and slanted: fewer than 5 games.  A season without a number: no games." + (
            "  New kickoff rule in 2025: D/ST fantasy points are about half higher since then." if position == "DST" else "")
        # How often
        out["O39"] = f"{latest} season" if hit else "Season"
        wrong = not stat or stat not in labels
        can = bool(hit) and not wrong and isinstance(number, (int, float))
        for a, b, rows in (("I", "J", games[:5]), ("K", "L", games[:10]), ("M", "N", games[:20]), ("O", "P", season)):
            hits = [average([g], stat, position) for g in rows] if can else []
            n = sum(v is not None and round(v, 9) >= number for v in hits)
            out[f"{a}40"], out[f"{b}40"] = (f"{n} of {len(rows)}", n / len(rows)) if can else ("", "")
        out["Q40"] = "" if not hit or can else f"Pick a statistic of {POSITION[position][1]}." if wrong else "Type a number."
        # The games
        out["B42"] = "Latest games" + (" (the last 20)" if len(games) > 20 else "")
        for i in range(20):
            g = games[i] if i < len(games) else None
            place = {"Home": "vs", "Away": "at"}.get(g["venue"], "neutral,") if g else ""
            out[f"B{43 + i}"] = f"{self.when(g)}  {place} {g['opponent']}" if g else ""
            out[f"C{43 + i}"] = (self.team_games[g["team"], g["season"], g["week"]]["result"] or "") if g else ""
            put(43 + i, [average([g], x, position) if g else None for x in labels])
        return out
