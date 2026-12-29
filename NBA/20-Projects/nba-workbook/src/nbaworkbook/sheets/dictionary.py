"""The Dictionary sheet: what every column of the data sheets means. Every column is listed by its full name, so that a
search finds it. The sheets beside it come from the queries, and an entry whose columns are on no sheet is left out.
"""

from __future__ import annotations

from fnmatch import fnmatchcase as fnmatch

from ..queries import OWN, Query
from .style import GROUP, LINE, NAVY, RED_TAB, Page, Sheet, band

# Short names for sheets that belong together
SETS = {
    "Player averages": ("PlayerSeasons", "PlayerMonths", "PlayerForm"),
    "Single games": ("GameLog", "PlayerGames"),
    "Team averages": ("TeamSeasons", "TeamMonths", "TeamForm"),
}
# Columns, meaning. The columns of one entry are on the same sheets. {set} stands for each published scoring, and "..." for
# the rest of a name.
ENTRIES = [
    ("How to read the names", [
        ("..._pg", "Per game, such as pts_pg. On DefenseByPosition: what the opposing players at that position had together"),
        ("..._pct, ..._rate", "A share, such as fg_pct: shots made divided by shots attempted"),
        ("opp_...", "The same for the team's opponents: what the team allows"),
        ("now_..., past3_..., past5_..., past9_...", "A total this season, or in the 3, 5 or 9 seasons before it together"),
        ("mix_...", "What to expect in a game"),
        ("fp_...", "Fantasy points, one column per scoring"),
    ]),
    ("Season and dates", [
        ("season", "The year the season ends: 2027 is 2026-27"),
        ("season_label", "The season written out: 2026-27"),
        ("season_type", "REG regular season, CUP the NBA Cup final, PLAYIN play-in, POST playoffs"),
        ("year_month, month", "The calendar month: 2026-12, and 12"),
        ("game_date", "The day of the game, in US Eastern time"),
        ("last_game_date", "The day of the latest game: of the player, the team or the season"),
        ("split", "The games counted, such as LAST10, HOME, REST0 (back-to-back) or REST1 (one day off). PlayerHistory: also a team, for games against it"),
    ]),
    ("Players and teams", [
        ("player_id, player", "The source's number for the player, and the name"),
        ("position", "G guard, F forward, C center, as the source lists the player"),
        ("team_id", "The source's number for the team. 0: a traded player's teams together, or the league"),
        ("team", "The team's short name. TOT: a traded player's teams together. LEAGUE: all teams together"),
        ("team_name", "The team's full name"),
        ("is_total", "1 on one row per player, season and season type (PlayerMonths: and month). Filter on 1 to count a traded player once"),
        ("key", "The player_id and the split in one text, for look-ups"),
    ]),
    ("Games", [
        ("games", "Games played"),
        ("starts, minutes", "Games started, and all minutes together"),
        ("wins, losses", "Games won and lost"),
        ("box_games", "Games with statistics. The averages divide by these"),
        ("missed, last_season_games", "Games in a row that the player's team has played without the player, and games played last season"),
        ("game_id", "The source's number for the game"),
        ("game_no", "The player's first game of the season is 1"),
        ("game_order", "Counts up by date over all rows, so the highest number is the latest game"),
        ("home_away", "HOME, AWAY or NEUTRAL. The games of summer 2020 were all in Orlando, but still say HOME and AWAY"),
        ("opponent", "The other team's short name"),
        ("opponent_id, team_score, opponent_score", "The other team's number, and the points of both teams"),
        ("result", "W won, L lost"),
        ("starter", "1 when the player started the game"),
        ("tipoff_et, neutral_site", "Start of the game in US Eastern time, and 1 when neither team is at home"),
        ("home_team_id, home_team, away_team_id, away_team", "Both teams: number and short name"),
        ("final, home_score, away_score", "1 when the game is over, and both teams' points"),
        ("home_wins, home_losses, away_wins, away_losses", "Both teams' regular-season record before the game"),
        ("home_last10_wins, home_last10_games, away_last10_wins, away_last10_games", "Wins in the last 10 games, and the number of these games: under 10 early in the season"),
        ("home_last10_net_rtg, away_last10_net_rtg", "Net rating (see net_rtg) in the last 10 games"),
        ("home_rest_days, away_rest_days", "Full days off before the game. 0 is a back-to-back"),
        ("game", "The game as the list on the Matchup sheet shows it"),
    ]),
    ("Statistics of one game", [
        ("min, pts, reb, ast, stl, blk, tov", "Minutes, points, rebounds, assists, steals, blocks, turnovers"),
        ("fgm, fga, fg3m, fg3a, ftm, fta", "Shots made and attempted, three-pointers made and attempted, free throws made and attempted"),
        ("oreb, dreb, pf", "Offensive rebounds, defensive rebounds, personal fouls"),
        ("pra, pr, pa, ra, sb", "Points + rebounds + assists, points + rebounds, points + assists, rebounds + assists, steals + blocks"),
        ("plus_minus", "Points scored minus points allowed while the player was on court"),
        ("eff", "Efficiency: points + rebounds + assists + steals + blocks - missed shots - missed free throws - turnovers"),
        ("fp_{set}", "Fantasy points with the scoring in the name"),
        (f"fp_{OWN}", "Fantasy points with the points typed on the Fantasy sheet"),
    ]),
    ("Statistics per game", [
        ("min_pg", "Minutes"),
        ("pts_pg, reb_pg, ast_pg, stl_pg, blk_pg, tov_pg", "Points, rebounds, assists, steals, blocks, turnovers"),
        ("fg3m_pg, fg3a_pg, fta_pg, oreb_pg", "Three-pointers made and attempted, free throws attempted, offensive rebounds"),
        ("fgm_pg, fga_pg, ftm_pg, dreb_pg, pf_pg", "Shots made and attempted, free throws made, defensive rebounds, personal fouls"),
        ("pra_pg", "Points + rebounds + assists"),
        ("pr_pg, pa_pg, ra_pg, sb_pg", "Points + rebounds, points + assists, rebounds + assists, steals + blocks"),
        ("plus_minus_pg", "Points scored minus points allowed while the player was on court"),
        ("eff_pg", "Efficiency: points + rebounds + assists + steals + blocks - missed shots - missed free throws - turnovers"),
        ("fp_{set}_pg", "Fantasy points with the scoring in the name"),
        (f"fp_{OWN}_pg", "Fantasy points with the points typed on the Fantasy sheet"),
        ("dd, td", "Double-doubles and triple-doubles: the number of games, not per game. In GameLog 1 or 0"),
    ]),
    ("Shooting", [
        ("fg_pct, fg3_pct", "Shots from the field, and three-pointers"),
        ("ft_pct", "Free throws"),
        ("efg_pct, ts_pct", "Effective field goal %: a three counts one and a half times. True shooting %: also counts free throws"),
    ]),
    ("Team statistics", [
        ("margin_pg", "Points scored minus points allowed, per game"),
        ("pace", "Possessions in 48 minutes, estimated"),
        ("off_rtg, def_rtg, net_rtg", "Points scored and allowed in 100 possessions, and the difference"),
        ("tov_rate, oreb_rate, ft_rate", "Turnovers per possession, share of its own missed shots that the team rebounds, free throws made per shot"),
        ("paint_pts_pg, fastbreak_pts_pg, pts_off_tov_pg", "Points in the paint, on fast breaks and after turnovers, per game. Blank in 2017-18"),
    ]),
    ("What the team allows", [
        ("opp_pts_pg, opp_reb_pg, opp_oreb_pg, opp_ast_pg, opp_stl_pg, opp_blk_pg, opp_tov_pg, opp_fg3m_pg, opp_fg3a_pg, opp_fta_pg", "The same as without opp_, for the opponents, per game"),
        ("opp_fg_pct, opp_fg3_pct, opp_ft_pct, opp_efg_pct, opp_ts_pct, opp_tov_rate, opp_oreb_rate, opp_ft_rate", "The opponents' shooting and rates"),
        ("opp_paint_pts_pg, opp_fastbreak_pts_pg, opp_pts_off_tov_pg", "The opponents' points in the paint, on fast breaks and after turnovers, per game"),
    ]),
    ("Totals and expectations for one player", [
        ("now_games, now_min, now_pts, now_reb, now_ast, now_fg3m, now_stl, now_blk, now_tov", "Games and totals this season"),
        *((", ".join(f"past{n}_{s}" for s in "games min pts reb ast fg3m stl blk tov".split()), f"Games and totals in the {n} seasons before this one, together") for n in (3, 5, 9)),
        ("mix_min, mix_pts, mix_reb, mix_ast, mix_fg3m, mix_stl, mix_blk, mix_tov, mix_oreb, mix_dreb, mix_pf, mix_fgm, mix_fga, mix_fg3a, mix_ftm, mix_fta, mix_dd, mix_td",
         "What to expect in a game: 70% season average, 30% last 10 games. Last season counts as 10 more games of the season average"),
    ]),
    ("About the data", [
        ("stat, meaning", "A statistic that gives fantasy points, and what it is"),
        ("{set}", "The points for each, in that scoring"),
        (OWN, "The points typed on the Fantasy sheet, as used at the last refresh"),
        ("is_current, first_game_date", "1 for the current season, and the day of the season's first game"),
        ("player_months_file, player_box_url", "Our file with the months of that season, and the source's file with its games"),
        ("updated_utc, data_through", "When the data last changed (UTC), and the last day with games in it"),
        ("current_season, pipeline_version", "The current season, and the version of the program that made the data"),
        ("checks_passed, known_gaps", "How many checks the data passed, and how many errors of the source are known"),
        ("kind, url, last_modified, bytes, sha256", "A file of the source: what it holds, its address, its date, its size, and a code that changes with the file"),
        ("teams, problem, effect", "An error of the source: the game, what is wrong, and what that does to the numbers"),
    ]),
]
WIDTHS = (2, 54, 90, 54)
TOP = 4


def listed(queries: list[Query]) -> list[tuple[str, list[tuple[list[str], str, list[str]]]]]:
    """The groups with their entries: names, meaning, sheets."""
    sets = [c[3:-3] for q in queries if q.name == "PlayerSeasons" for c in q.columns if c.startswith("fp_") and OWN not in c]
    groups = []
    for title, entries in ENTRIES:
        found = []
        for text, meaning in entries:
            names = [name.replace("{set}", s) for name in text.split(", ") for s in (sets if "{set}" in name else [""])]
            if on := [q.name for q in queries if any(fnmatch(c, name.replace("...", "?*")) for name in names for c in q.columns)]:
                found.append((names, meaning, on))
        groups.append((title, found))
    return groups


def short(names: list[str], everything: list[str]) -> str:
    """The sheets in few words: "All but ..." where only a few are missing."""
    def join(left: list[str]) -> str:
        words = []
        for name in left:
            word = next((k for k, group in SETS.items() if name in group and set(group) <= set(left)), name)
            if word not in words:
                words.append(word)
        return ", ".join(words)
    without = [n for n in everything if n not in names]
    return "All but " + join(without) if len(without) <= 6 else join(names)


def write(page: Page) -> None:
    ws, queries = page.ws, page.book.queries
    for c, width in enumerate(WIDTHS):
        ws.set_column(c, c, width)
    page.title("Dictionary", 3)
    page.write(2, 1, "What the columns of the data sheets mean. To find one, press Ctrl+F and type its name.", page.fmt(bold=True))
    page.write(3, 1, "On the right:  " + ".  ".join(f"{name}: {', '.join(sheets)}" for name, sheets in SETS.items()) + ".", page.note)
    page.heading(TOP, ["Column", "Meaning", "Sheets"], align="left")
    ws.freeze_panes(TOP + 1, 0)
    ws.repeat_rows(TOP)

    row = TOP

    def group(title: str) -> None:
        nonlocal row
        row += 1
        for c in range(1, 4):
            page.write(row, c, title if c == 1 else None, page.fmt(bg_color=GROUP, bold=True, top=1, top_color=NAVY, bottom=1, bottom_color=LINE))

    def line(i: int, *texts: str) -> None:
        nonlocal row
        row += 1
        for c, text in enumerate(texts, start=1):
            page.write(row, c, text, page.fmt(text_wrap=True, valign="top", bold=c == 1, **band(i)))
        ws.set_row(row, 15 * max(_lines(text, width) for text, width in zip(texts, WIDTHS[1:])))

    for title, entries in listed(queries):
        group(title)
        for i, (names, meaning, sheets) in enumerate(entries):
            line(i, ", ".join(names), meaning, short(sheets, [q.name for q in queries]))


def _lines(text: str, width: int) -> int:
    """How many lines a text takes. Letters are a little narrower than the digits that a column's width counts."""
    lines, used = 1, 0
    for word in text.split(" "):
        if used and used + len(word) > 1.08 * width:
            lines, used = lines + 1, 0
        used += len(word) + 1
    return lines


SHEET = Sheet("Dictionary", "What every column of the data sheets means.", write, tab=RED_TAB)
