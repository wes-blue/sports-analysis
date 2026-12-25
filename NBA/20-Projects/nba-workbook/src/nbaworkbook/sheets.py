"""The four analysis sheets, the hidden Lists sheet and the empty data sheets, written with XlsxWriter.

Formulas are classic ones only (AVERAGEIFS, COUNTIFS, INDEX, MATCH, LARGE), so Excel 2019 can calculate them.
They look columns up by header, so a scoring set that is added or renamed does not break them. Every formula
carries the text it shows before the first refresh.
"""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import xlsxwriter
from xlsxwriter.utility import xl_col_to_name, xl_rowcol_to_cell

from . import VERSION
from .queries import DATES, TEXT, Query

NO_DATA = "No data yet. Click Data > Refresh All."
TYPE_A_NAME = "Pick a name from the list, or type the full name. Microsoft 365 shortens the list while you type."
REPO = "https://github.com/wes-blue/sports-analysis"

# label, key in the tables. "" is the chosen fantasy scoring.
PLAYER_STATS = [
    ("MIN", "min_pg"), ("PTS", "pts_pg"), ("REB", "reb_pg"), ("AST", "ast_pg"), ("3PM", "fg3m_pg"),
    ("P+R+A", "pra_pg"), ("P+R", "pr_pg"), ("P+A", "pa_pg"), ("R+A", "ra_pg"), ("STL", "stl_pg"), ("BLK", "blk_pg"),
    ("S+B", "sb_pg"), ("TOV", "tov_pg"), ("FG%", "fg_pct"), ("3P%", "fg3_pct"), ("FT%", "ft_pct"),
    ("TS%", "ts_pct"), ("FPTS", ""),
]
PLAYER_TRENDS = [
    ("Points", "pts_pg"), ("Rebounds", "reb_pg"), ("Assists", "ast_pg"), ("Three-pointers made", "fg3m_pg"),
    ("Points + rebounds + assists", "pra_pg"), ("Points + rebounds", "pr_pg"), ("Points + assists", "pa_pg"),
    ("Rebounds + assists", "ra_pg"), ("Steals", "stl_pg"), ("Blocks", "blk_pg"), ("Steals + blocks", "sb_pg"),
    ("Turnovers", "tov_pg"), ("Fantasy points", ""), ("Minutes", "min_pg"), ("Games played", "games"),
    ("Field goals attempted", "fga_pg"), ("Three-pointers attempted", "fg3a_pg"), ("Free throws attempted", "fta_pg"),
    ("Field goal %", "fg_pct"), ("Three-point %", "fg3_pct"), ("Free throw %", "ft_pct"),
    ("Effective field goal %", "efg_pct"), ("True shooting %", "ts_pct"), ("Plus/minus", "plus_minus_pg"),
    ("Double-doubles", "dd"), ("Triple-doubles", "td"),
]
# label, key, which end ranks first (1 = highest, -1 = lowest), coloured (pace and volume are neither good nor bad)
TEAM_STATS = [
    ("Points scored", "pts_pg", 1, 1), ("Points allowed", "opp_pts_pg", -1, 1), ("Margin", "margin_pg", 1, 1),
    ("Pace", "pace", 1, 0), ("Offensive rating", "off_rtg", 1, 1), ("Defensive rating", "def_rtg", -1, 1),
    ("Net rating", "net_rtg", 1, 1), ("Effective field goal %", "efg_pct", 1, 1),
    ("Effective field goal % allowed", "opp_efg_pct", -1, 1), ("Three-pointers made", "fg3m_pg", 1, 1),
    ("Three-pointers attempted", "fg3a_pg", 1, 0), ("Three-pointers allowed", "opp_fg3m_pg", -1, 1),
    ("Rebounds", "reb_pg", 1, 1), ("Rebounds allowed", "opp_reb_pg", -1, 1),
    ("Offensive rebound %", "oreb_rate", 1, 1), ("Assists", "ast_pg", 1, 1), ("Assists allowed", "opp_ast_pg", -1, 1),
    ("Turnover %", "tov_rate", -1, 1), ("Turnover % forced", "opp_tov_rate", 1, 1), ("Steals", "stl_pg", 1, 1),
    ("Blocks", "blk_pg", 1, 1), ("Free throws per shot", "ft_rate", 1, 1),
    ("Points in the paint", "paint_pts_pg", 1, 1), ("Points in the paint allowed", "opp_paint_pts_pg", -1, 1),
    ("Fast-break points", "fastbreak_pts_pg", 1, 1), ("Fast-break points allowed", "opp_fastbreak_pts_pg", -1, 1),
    ("Points off turnovers", "pts_off_tov_pg", 1, 1),
]
# The names both lists share come first and are the same, so switching between players and teams keeps the statistic
TEAM_TRENDS = [
    ("Points", "pts_pg"), ("Rebounds", "reb_pg"), ("Assists", "ast_pg"), ("Three-pointers made", "fg3m_pg"),
    ("Steals", "stl_pg"), ("Blocks", "blk_pg"), ("Turnovers", "tov_pg"), ("Three-pointers attempted", "fg3a_pg"),
    ("Free throws attempted", "fta_pg"), ("Field goal %", "fg_pct"), ("Three-point %", "fg3_pct"),
    ("Free throw %", "ft_pct"), ("Effective field goal %", "efg_pct"), ("True shooting %", "ts_pct"),
    ("Wins", "wins"), ("Losses", "losses"), ("Points allowed", "opp_pts_pg"), ("Margin", "margin_pg"),
    ("Pace", "pace"), ("Offensive rating", "off_rtg"), ("Defensive rating", "def_rtg"), ("Net rating", "net_rtg"),
    ("Effective field goal % allowed", "opp_efg_pct"), ("Three-pointers allowed", "opp_fg3m_pg"),
    ("Offensive rebound %", "oreb_rate"), ("Turnover %", "tov_rate"), ("Turnover % forced", "opp_tov_rate"),
    ("Points in the paint", "paint_pts_pg"), ("Fast-break points", "fastbreak_pts_pg"),
    ("Points off turnovers", "pts_off_tov_pg"),
]
DEFENSE_STATS = [
    ("PTS", "pts_pg"), ("REB", "reb_pg"), ("AST", "ast_pg"), ("3PM", "fg3m_pg"), ("P+R+A", "pra_pg"),
    ("STL", "stl_pg"), ("BLK", "blk_pg"), ("TOV", "tov_pg"), ("FG%", "fg_pct"), ("3P%", "fg3_pct"), ("FPTS", ""),
]
SPLITS = [
    ("SEASON", "Season, all games"), ("LAST20", "Last 20"), ("LAST10", "Last 10"), ("LAST5", "Last 5"),
    ("HOME", "Home"), ("AWAY", "Away"), ("REST0", "Back-to-back"), ("REST1", "1 day of rest"),
    ("REST2PLUS", "2+ days of rest"),
]
MONTHS = [(10, "October"), (11, "November"), (12, "December"), (1, "January"), (2, "February"), (3, "March"),
          (4, "April"), (5, "May"), (6, "June"), (7, "July"), (8, "August"), (9, "September")]
SEASONS = 10
GAMES_SHOWN = 20
NAVY, BLUE, PALE, INPUT, GREEN, RED, GREY = "#1D2B4F", "#2F5D9B", "#EAF0F8", "#FFF6D6", "#CFEBD6", "#F8D3CF", "#6B7280"


def is_share(key: str) -> bool:
    return key.endswith(("_pct", "_rate"))


class Book:
    def __init__(self, path: Path, queries: list[Query], rows: dict[str, list[list]] | None = None,
                 picks: dict[str, object] | None = None) -> None:
        """`rows` and `picks` are for the tests: data for the tables, and other values for the yellow cells."""
        self.wb = xlsxwriter.Workbook(str(path))
        self.wb.set_properties({"title": f"NBA-Analysis {VERSION}", "author": "NBA-Analysis", "company": "",
                                "comments": "Data: SportsDataverse, CC BY 4.0", "created": datetime(2026, 1, 1)})
        self.queries, self.rows, self.picks, self._formats = queries, rows or {}, picks or {}, {}
        self.scoring = [c[3:-3] for q in queries if q.name == "PlayerSeasons" for c in q.columns if c.startswith("fp_")]
        self.start, self.player, self.matchup, self.trends = (
            self.wb.add_worksheet(n) for n in ("Start", "Player", "Matchup", "Trends"))
        data = [(q, self.wb.add_worksheet(q.name)) for q in queries]
        self.lists = self.wb.add_worksheet("Lists")
        for q, ws in data:
            self._data_sheet(ws, q)
        self._lists_sheet()
        self._start_sheet()
        self._player_sheet()
        self._matchup_sheet()
        self._trends_sheet()
        for ws in (self.start, self.player, self.matchup, self.trends):
            ws.hide_gridlines(2)
            ws.set_tab_color(BLUE)
            ws.set_landscape()
            ws.fit_to_pages(1, 0)
        self.lists.hide()
        self.start.activate()
        self.wb.close()

    # ---- small helpers
    def fmt(self, **options):
        key = tuple(sorted(options.items()))
        if key not in self._formats:
            self._formats[key] = self.wb.add_format({"font_name": "Calibri", "font_size": 11, **options})
        return self._formats[key]

    def num(self, share: bool = False, **more):
        return self.fmt(num_format="0.0%" if share else "0.0", align="center", **more)

    def name(self, name: str, ws, row: int, col: int) -> None:
        self.wb.define_name(name, f"={ws.get_name()}!{xl_rowcol_to_cell(row, col, True, True)}")

    def title(self, ws, text: str, wide: int) -> None:
        ws.set_row(0, 30)
        for c in range(1, wide + 1):
            ws.write_blank(0, c, None, self.fmt(bg_color=NAVY))
        ws.write_string(0, 1, text, self.fmt(bg_color=NAVY, font_color="white", bold=True, font_size=18, valign="vcenter"))

    def heading(self, ws, row: int, labels: list[str], first: int = 1) -> None:
        for i, text in enumerate(labels):
            ws.write_string(row, first + i, text, self.fmt(bg_color=BLUE, font_color="white", bold=True,
                                                           align="left" if i == 0 else "center"))

    def pick(self, ws, name: str, row: int, col: int, value, source, message: str, last: int | None = None) -> None:
        """A yellow cell with a list, known to the formulas by its name."""
        self.name(name, ws, row, col)
        value = self.picks.get(name, value)
        cell = self.fmt(bg_color=INPUT, border=1, border_color="#C9B458", bold=True, num_format="@", align="left")
        if last is not None:
            ws.merge_range(row, col, row, last, value, cell)
        else:
            ws.write(row, col, value, cell)
        ws.data_validation(row, col, row, col, {"validate": "list", "source": source, "ignore_blank": True,
                                                "error_title": "Not in the list", "error_message": message})

    def key(self, ws, row: int, col: int, key: str) -> None:
        """The column to look up, in a hidden row. An empty key means the chosen fantasy scoring."""
        if key:
            ws.write_string(row, col, key)
        else:
            ws.write_formula(row, col, "=ScoringKey", None, f"fp_{self.scoring[0]}_pg")

    def shade(self, ws, area: str, criteria: str, color: str) -> None:
        ws.conditional_format(area, {"type": "formula", "criteria": criteria, "format": self.wb.add_format({"bg_color": color})})

    # ---- data sheets
    def _data_sheet(self, ws, q: Query) -> None:
        rows = self.rows.get(q.name, [])
        for i, c in enumerate(q.columns):
            width = {"player": 24, "team_name": 24, "game": 32}.get(c, 13 if c in TEXT or c in DATES else 11)
            ws.set_column(i, i, width, self.fmt(num_format="yyyy-mm-dd") if c in DATES else None)
        for r, row in enumerate(rows, start=1):
            for c, value in enumerate(row):
                if value is None:
                    continue
                if isinstance(value, date):
                    ws.write_datetime(r, c, datetime(value.year, value.month, value.day), self.fmt(num_format="yyyy-mm-dd"))
                elif isinstance(value, str):
                    ws.write_string(r, c, value)
                else:
                    ws.write_number(r, c, value)
        ws.add_table(0, 0, max(1, len(rows)), len(q.columns) - 1, {
            "name": q.name, "style": "Table Style Light 9", "columns": [{"header": c} for c in q.columns]})
        ws.freeze_panes(1, 0)

    # ---- hidden helper sheet
    def _lists_sheet(self) -> None:
        ws = self.lists
        ws.write_string(0, 0, "Helper lists for the other sheets. Nothing to change here.", self.fmt(bold=True))

        def column(col: int, head: str, values: list, name: str = "", shown: str = "") -> None:
            ws.write_string(1, col, head, self.fmt(bold=True))
            for i, v in enumerate(values, start=2):
                (ws.write_formula(i, col, v, None, shown) if v.startswith("=") else ws.write_string(i, col, v))
            if name:
                letter = xl_col_to_name(col)
                self.wb.define_name(name, f"=Lists!${letter}$3:${letter}${len(values) + 2}")

        def keys(stats) -> list[str]:
            return [k or "=ScoringKey" for _, k, *_ in stats]

        column(0, "Player statistics", [s[0] for s in PLAYER_TRENDS], "PlayerStatList")
        column(1, "key", keys(PLAYER_TRENDS), "PlayerStatKeys", f"fp_{self.scoring[0]}_pg")
        column(2, "Team statistics", [s[0] for s in TEAM_TRENDS], "TeamStatList")
        column(3, "key", keys(TEAM_TRENDS), "TeamStatKeys")
        column(4, "Game log seasons", ["Current season", *(f'=IFERROR(INDEX(Seasons[season_label],{i})&"","")' for i in range(1, SEASONS + 1))], "SeasonList")
        fp = 'INDEX(PlayerSeasons[#Headers],MATCH("fp_*",PlayerSeasons[#Headers],0)+{})'
        column(5, "Scoring sets", [f'=IFERROR(IF(LEFT({fp.format(i)},3)="fp_",MID({fp.format(i)},4,LEN({fp.format(i)})-6),""),"")' for i in range(8)], "ScoringList")
        for i, name in enumerate(self.scoring[:8]):      # the stored text of the formulas just written
            ws.write_formula(i + 2, 5, f'=IFERROR(IF(LEFT({fp.format(i)},3)="fp_",MID({fp.format(i)},4,LEN({fp.format(i)})-6),""),"")', None, name)
        column(6, "Game statistics", [s[0] for s in PLAYER_STATS if not is_share(s[1])], "GameStatList")

        # One value per row, each with a name the other sheets use
        # The lowest game_order of the team, so that sorting the sheet changes nothing
        first_game = ('1000-SUMPRODUCT(LARGE(((UpcomingGames[home_team_id]=PlayerTeamID)+(UpcomingGames[away_team_id]=PlayerTeamID))'
                      '*(1000-UpcomingGames[game_order]),1))')
        values = [
            ("CurrentSeason", '=IFERROR(INDEX(Seasons[season],MATCH(1,Seasons[is_current],0)),"")'),
            ("SeasonLabel", '=IFERROR(INDEX(Seasons[season_label],MATCH(1,Seasons[is_current],0)),"This season")'),
            ("TeamsPlayed", '=COUNTIFS(TeamSeasons[season],CurrentSeason,TeamSeasons[season_type],"REG",TeamSeasons[team],"<>LEAGUE")'),
            ("ScoringKey", '="fp_"&IF(COUNTIF(ScoringList,ScoringPick)>0,ScoringPick,INDEX(ScoringList,1))&"_pg"'),
            ("PlayerID", '=IFERROR(INDEX(Players[player_id],MATCH(PlayerPick,Players[player],0)),"")'),
            ("PlayerRow", '=IFERROR(MATCH(PlayerID,PlayerForm[player_id],0),"")'),
            ("PlayerTeamID", '=IFERROR(INDEX(PlayerForm[team_id],PlayerRow),"")'),
            ("PlayerPosition", '=IFERROR(INDEX(PlayerForm[position],PlayerRow)&"",IFERROR(INDEX(PlayerSeasons[position],MATCH(PlayerID,PlayerSeasons[player_id],0))&"",""))'),
            ("PlayerGames", '=IF(PlayerID="",0,COUNTIFS(GameLog[player_id],PlayerID))'),
            ("NextGameRow", f'=IF(PlayerTeamID="","",IFERROR(MATCH({first_game},UpcomingGames[game_order],0),""))'),
            ("NextOpponentID", '=IFERROR(IF(INDEX(UpcomingGames[home_team_id],NextGameRow)=PlayerTeamID,INDEX(UpcomingGames[away_team_id],NextGameRow),INDEX(UpcomingGames[home_team_id],NextGameRow)),"")'),
            ("NextOpponent", '=IFERROR(INDEX(Teams[team],MATCH(NextOpponentID,Teams[team_id],0)),"")'),
            ("AwayPickID", '=IFERROR(INDEX(Teams[team_id],MATCH(AwayPick,Teams[team_name],0)),"")'),
            ("HomePickID", '=IFERROR(INDEX(Teams[team_id],MATCH(HomePick,Teams[team_name],0)),"")'),
            ("OwnPick", '=AND(AwayPickID<>"",HomePickID<>"",AwayPickID<>HomePickID)'),
            ("GameRow", '=IF(OwnPick,"",IFERROR(MATCH(GamePick,UpcomingGames[game],0),IFERROR(MATCH(MIN(UpcomingGames[game_order]),UpcomingGames[game_order],0),"")))'),
            ("AwayID", '=IF(OwnPick,AwayPickID,IFERROR(INDEX(UpcomingGames[away_team_id],GameRow)&"",""))'),
            ("HomeID", '=IF(OwnPick,HomePickID,IFERROR(INDEX(UpcomingGames[home_team_id],GameRow)&"",""))'),
            ("AwayName", '=IFERROR(INDEX(Teams[team_name],MATCH(AwayID,Teams[team_id],0)),"Away team")'),
            ("HomeName", '=IFERROR(INDEX(Teams[team_name],MATCH(HomeID,Teams[team_id],0)),"Home team")'),
            ("TrendTeams", '=TrendKind="Teams"'),
            ("TrendKey", '=IFERROR(IF(TrendTeams,INDEX(TeamStatKeys,MATCH(TrendStat,TeamStatList,0)),INDEX(PlayerStatKeys,MATCH(TrendStat,PlayerStatList,0))),"")'),
            ("TrendType", '=IF(TrendGames="Playoffs","POST","REG")'),
            ("TrendScale", '=IF(OR(RIGHT(TrendKey,4)="_pct",RIGHT(TrendKey,5)="_rate"),100,1)'),
            *((f"TrendID{i}", f'=IF(TrendTeams,IFERROR(INDEX(Teams[team_id],MATCH(TrendPick{i},Teams[team_name],0)),""),IFERROR(INDEX(Players[player_id],MATCH(TrendPick{i},Players[player],0)),""))') for i in (1, 2, 3)),
        ]
        shown = {"OwnPick": False, "TrendTeams": False, "PlayerGames": 0, "TeamsPlayed": 0, "SeasonLabel": "This season", "ScoringKey": f"fp_{self.scoring[0]}_pg", "TrendKey": "pts_pg", "TrendType": "REG", "TrendScale": 1,
                 "AwayName": "Away team", "HomeName": "Home team"}
        for i, (name, formula) in enumerate(values, start=2):
            ws.write_string(i, 8, name)
            ws.write_formula(i, 9, formula, None, shown.get(name, ""))
            self.name(name, ws, i, 9)
        # The chart's numbers: a missing season must be #N/A, or the line would drop to zero
        for i in range(SEASONS):
            ws.write_formula(i + 2, 11, f"=Trends!$B${TREND_ROW + 1 + i}", None, "")
            for k in range(3):
                cell = f"Trends!{'CDE'[k]}{TREND_ROW + 1 + i}"
                ws.write_formula(i + 2, 12 + k, f'=IF({cell}="",NA(),{cell})', None, "#N/A")
        self.wb.define_name("PlayerList", "=Players[player]")
        self.wb.define_name("TeamList", "=Teams[team_name]")
        self.wb.define_name("GameList", "=UpcomingGames[game]")
        ws.set_column(0, 12, 22)

    # ---- Start
    def _start_sheet(self) -> None:
        ws, text, beside = self.start, self.fmt(text_wrap=True, valign="top"), self.fmt(indent=1)
        ws.set_column(0, 0, 2)
        ws.set_column(1, 1, 24)
        ws.set_column(2, 2, 26)
        ws.set_column(3, 3, 80)
        self.title(ws, "NBA Analysis", 3)
        bold, left = self.fmt(bold=True), self.fmt(align="left")

        ws.write_string(2, 1, "Games through", bold)
        ws.write_formula(2, 2, f'=IF(COUNT(Status[data_through])=0,"{NO_DATA}",INDEX(Status[data_through],1))',
                         self.fmt(num_format="ddd, mmm d, yyyy", align="left", bold=True), NO_DATA)
        ws.write_string(3, 1, "Data updated", bold)
        ws.write_formula(3, 2, '=IFERROR(SUBSTITUTE(LEFT(INDEX(Status[updated_utc],1),16),"T"," ")&IF(COUNT(Status[data_through])=0,""," UTC"),"")', left, "")
        ws.write_string(4, 1, "Workbook version", bold)
        ws.write_string(4, 2, VERSION, left)

        self.heading(ws, 6, ["Refresh", "", ""])
        for i, line in enumerate([
            "If Excel shows a yellow bar, click Enable Editing, then Enable Content.",
            "On the Data tab, click Refresh All. The first time takes longest.",
            "If Excel asks how to connect, choose Anonymous and Connect. It can ask once for raw.githubusercontent.com and once for github.com.",
            "If Excel asks about privacy levels, choose Public for each entry and click Save. Everything the workbook reads is public.",
        ]):
            ws.merge_range(7 + i, 1, 7 + i, 3, f"{i + 1}.  {line}", text)

        self.heading(ws, 12, ["Settings", "", ""])
        ws.write_string(13, 1, "Game-by-game season", bold)
        self.pick(ws, "GameLogSeason", 13, 2, "Current season", "=SeasonList", "Pick a season from the list.")
        ws.write_string(13, 3, "Fills the game list on the Player sheet. After a change, click Refresh All.", beside)
        ws.write_string(14, 1, "Fantasy scoring", bold)
        self.pick(ws, "ScoringPick", 14, 2, self.scoring[0], "=ScoringList", "Pick a scoring from the list.")
        ws.write_string(14, 3, "The scoring sets in the project's scoring file. A change shows at once.", beside)

        self.heading(ws, 16, ["Sheets", "", ""])
        link = self.fmt(font_color=BLUE, underline=1)
        for i, (sheet, line) in enumerate([
            ("Player", "One player: recent form, next opponent, past seasons and the latest games."),
            ("Matchup", "Two teams side by side, and what each allows to guards, forwards and centers."),
            ("Trends", "Up to three players or teams compared over 10 seasons, and one of them month by month."),
        ]):
            ws.write_url(17 + i, 1, f"internal:'{sheet}'!B4", link, sheet)
            ws.merge_range(17 + i, 2, 17 + i, 3, line, text)
        ws.write_string(20, 1, "Other sheets", bold)
        ws.merge_range(20, 2, 20, 3, "The data, one table per sheet. Use them for your own PivotTables. Yellow cells are the ones to change.", text)

        self.heading(ws, 22, ["About the data", "", ""])
        for i, line in enumerate([
            "Data: SportsDataverse (sportsdataverse.org), originally from ESPN, under the licence below. This project calculates the averages and points.",
            "Pace and ratings are estimates from the box score. Compare them with each other, not with other sites.",
            "A non-commercial project, not affiliated with or endorsed by the NBA, ESPN or SportsDataverse.",
        ]):
            ws.merge_range(23 + i, 1, 23 + i, 3, line, text)
        ws.write_url(26, 1, f"{REPO}/blob/main/NBA/00-Governance/TABLES.md", link, "What every column means")
        ws.write_url(27, 1, f"{REPO}/tree/main/NBA", link, "Project page")
        ws.write_url(28, 1, "https://creativecommons.org/licenses/by/4.0/", link, "Licence of the data: CC BY 4.0")

    # ---- Player
    def _player_sheet(self) -> None:
        ws, last = self.player, 2 + len(PLAYER_STATS)
        self.title(ws, "Player", last)
        ws.set_column(0, 0, None, None, {"hidden": True})
        ws.set_column(1, 1, 27)
        ws.set_column(2, last, 7.3)
        key_row, note = 2, self.fmt(font_color=GREY, italic=True)
        ws.set_row(key_row, None, None, {"hidden": True})
        for i, (_, key) in enumerate(PLAYER_STATS):
            self.key(ws, key_row, 3 + i, key)
        labels = [s[0] for s in PLAYER_STATS]

        ws.write_string(3, 1, "Player", self.fmt(bold=True))
        self.pick(ws, "PlayerPick", 3, 2, "LeBron James", "=PlayerList", TYPE_A_NAME, last=6)
        ws.write_formula(3, 8, (
            f'=IF(COUNT(Status[data_through])=0,"{NO_DATA}",IF(PlayerID="","This name is not in the list.",'
            'IFERROR(INDEX({"Guard","Forward","Center"},MATCH(PlayerPosition,{"G","F","C"},0)),"Position unknown")'
            '&IF(PlayerRow="",". No games this season.",", "&INDEX(Teams[team_name],MATCH(PlayerTeamID,Teams[team_id],0))'
            '&". Latest game "&TEXT(INDEX(PlayerForm[last_game_date],PlayerRow),"mmm d")&".")))'), self.fmt(bold=True), NO_DATA)
        ws.write_formula(4, 8, (
            '=IF(NextGameRow="",IF(PlayerRow="","","No game in the next 7 days."),"Next game: "&TEXT(INDEX(UpcomingGames[game_date],NextGameRow),"ddd, mmm d")'
            '&IF(INDEX(UpcomingGames[home_team_id],NextGameRow)=PlayerTeamID," against "," at ")&NextOpponent&'
            'IFERROR(IF(INDEX(UpcomingGames[tipoff_et],NextGameRow)="","",", "&INDEX(UpcomingGames[tipoff_et],NextGameRow)&" ET"),"")&".")'), None, "")

        def table_cell(row: int, col: int, table: str, criteria: str, **style) -> None:
            head = f"{xl_col_to_name(col)}${key_row + 1}"
            formula = (f"=IFERROR(AVERAGEIFS(INDEX({table}[#Data],0,MATCH({head},{table}[#Headers],0)),{criteria}),\"\")")
            ws.write_formula(row, col, formula, self.num(is_share(PLAYER_STATS[col - 3][1]), **style), "")

        def games_cell(row: int, table: str, criteria: str, **style) -> None:
            ws.write_formula(row, 2, f'=IFERROR(AVERAGEIFS({table}[games],{criteria}),"")', self.fmt(align="center", **style), "")

        # This season
        row = 6
        self.heading(ws, row, ["", "Games", *labels])
        ws.write_formula(row, 1, '=SeasonLabel&", per game"', self.fmt(bg_color=BLUE, font_color="white", bold=True), "This season, per game")
        for i, (split, label) in enumerate(SPLITS):
            r, style = row + 1 + i, {"bg_color": PALE, "bold": True} if i == 0 else {}
            ws.write_string(r, 0, split)
            ws.write_string(r, 1, label, self.fmt(**style))
            where = f"PlayerForm[player_id],PlayerID,PlayerForm[split],$A{r + 1}"
            games_cell(r, "PlayerForm", where, **style)
            for c in range(3, last + 1):
                table_cell(r, c, "PlayerForm", where, **style)
        base = row + 2
        area = f"D{base + 1}:{xl_col_to_name(last)}{base + 8}"
        self.shade(ws, area, f"=AND(ISNUMBER(D{base + 1}),ISNUMBER(D${base}),D{base + 1}>=1.1*D${base},D{base + 1}>D${base})", GREEN)
        self.shade(ws, area, f"=AND(ISNUMBER(D{base + 1}),ISNUMBER(D${base}),D{base + 1}<=0.9*D${base},D{base + 1}<D${base})", RED)
        ws.write_string(row + 10, 1, "Green: at least 10% above the season average. Red: at least 10% below. Few games mean little.", note)

        # Next opponent
        row = 18
        self.heading(ws, row, ["Next opponent", "Games", *labels])
        ws.write_formula(row, 1, '=IF(NextOpponent="","Next opponent","What "&NextOpponent&" allows to "&IFERROR(INDEX({"guards","forwards","centers"},MATCH(PlayerPosition,{"G","F","C"},0)),"this position"))',
                         self.fmt(bg_color=BLUE, font_color="white", bold=True), "Next opponent")
        where = 'DefenseByPosition[season],CurrentSeason,DefenseByPosition[season_type],"REG",DefenseByPosition[position],PlayerPosition'
        for r, label in ((row + 1, "Allows per game"), (row + 2, "League average"), (row + 3, "Rank (1 = allows most)")):
            ws.write_string(r, 1, label)
        ws.write_formula(row + 1, 2, f'=IFERROR(AVERAGEIFS(DefenseByPosition[box_games],{where},DefenseByPosition[team_id],NextOpponentID),"")', self.fmt(align="center"), "")
        for i, (_, key) in enumerate(PLAYER_STATS):
            c = 3 + i
            if key and key not in dict((k, 1) for _, k in DEFENSE_STATS):
                continue
            table_cell(row + 1, c, "DefenseByPosition", f"{where},DefenseByPosition[team_id],NextOpponentID")
            table_cell(row + 2, c, "DefenseByPosition", f'{where},DefenseByPosition[team],IF(NextOpponentID="","-","LEAGUE")')
            letter = xl_col_to_name(c)
            ws.write_formula(row + 3, c, (
                f'=IF({letter}{row + 2}="","",COUNTIFS({where},DefenseByPosition[team],"<>LEAGUE",'
                f'INDEX(DefenseByPosition[#Data],0,MATCH({letter}${key_row + 1},DefenseByPosition[#Headers],0)),">"&{letter}{row + 2})+1)'),
                self.fmt(align="center", bold=True), "")
        self._rank_colors(ws, f"D{row + 4}:{xl_col_to_name(last)}{row + 4}")
        ws.write_string(row + 4, 1, "Regular season, all opposing players at the position together. Green: among the 5 that allow the most. Red: the 5 that allow the least.", note)

        # Past seasons
        row = 25
        ws.write_string(row - 1, 1, "Games counted below", self.fmt(bold=True))
        self.pick(ws, "PlayerGamesPick", row - 1, 2, "Regular season", ["Regular season", "Playoffs"], "Pick one of the two.", last=4)
        ws.write_formula(row - 1, 0, '=IF(PlayerGamesPick="Playoffs","POST","REG")', None, "REG")
        self.heading(ws, row, ["Season by season, per game", "Games", *labels])
        for i in range(SEASONS):
            r = row + 1 + i
            ws.write_formula(r, 0, f'=IFERROR(LARGE(Seasons[season],{i + 1}),"")', None, "")
            where = f"PlayerSeasons[player_id],PlayerID,PlayerSeasons[season],$A{r + 1},PlayerSeasons[season_type],$A${row},PlayerSeasons[is_total],1"
            team = (f"INDEX(PlayerSeasons[team],MATCH(1,INDEX((PlayerSeasons[player_id]=PlayerID)*(PlayerSeasons[season]=$A{r + 1})"
                    f"*(PlayerSeasons[season_type]=$A${row})*(PlayerSeasons[is_total]=1),0),0))")
            ws.write_formula(r, 1, f'=IF($A{r + 1}="","",INDEX(Seasons[season_label],MATCH($A{r + 1},Seasons[season],0))&IF(C{r + 1}="","","  "&SUBSTITUTE({team},"TOT","2+ teams")))', None, "")
            games_cell(r, "PlayerSeasons", where)
            for c in range(3, last + 1):
                table_cell(r, c, "PlayerSeasons", where)

        # Latest games of the loaded season
        row = 40
        lst = row + 2
        self.heading(ws, row, ["Latest games", "Result", *labels])
        ws.write_formula(row, 1, '=IFERROR("Latest games, "&INDEX(Seasons[season_label],MATCH(MAX(GameLog[season]),Seasons[season],0)),"Latest games")',
                         self.fmt(bg_color=BLUE, font_color="white", bold=True), "Latest games")
        for i in range(GAMES_SHOWN):
            r = lst - 1 + i
            ws.write_formula(r, 0, f'=IF({i + 1}>PlayerGames,"",SUMPRODUCT(LARGE((GameLog[player_id]=PlayerID)*GameLog[game_order],{i + 1})))', None, "")
            at = f"MATCH($A{r + 1},GameLog[game_order],0)"
            ws.write_formula(r, 1, f'=IF($A{r + 1}="","",TEXT(INDEX(GameLog[game_date],{at}),"ddd, mmm d")&IF(INDEX(GameLog[home_away],{at})="HOME","  vs ","  at ")&INDEX(GameLog[opponent],{at}))', None, "")
            ws.write_formula(r, 2, f'=IF($A{r + 1}="","",INDEX(GameLog[result],{at})&"")', self.fmt(align="center"), "")
            for i2, (_, key) in enumerate(PLAYER_STATS):
                c = 3 + i2
                head = f'SUBSTITUTE({xl_col_to_name(c)}${key_row + 1},"_pg","")'
                ws.write_formula(r, c, f'=IFERROR(AVERAGEIFS(INDEX(GameLog[#Data],0,MATCH({head},GameLog[#Headers],0)),GameLog[game_order],$A{r + 1}),"")',
                                 self.num(True) if is_share(key) else self.fmt(num_format="0.0" if not key else "0", align="center"), "")
        self.shade(ws, f"C{lst}:C{lst + GAMES_SHOWN - 1}", f'=C{lst}="W"', GREEN)
        self.shade(ws, f"C{lst}:C{lst + GAMES_SHOWN - 1}", f'=C{lst}="L"', RED)
        ws.write_formula(lst - 1 + GAMES_SHOWN, 1, (
            '=IF(COUNT(GameLog[season])=0,"",IF(AND(GameLogSeason<>"Current season",GameLogSeason<>INDEX(Seasons[season_label],MATCH(MAX(GameLog[season]),Seasons[season],0))),'
            '"You picked another season on the Start sheet. Click Data > Refresh All to load it.",IF(PlayerGames=0,"No games in the loaded season.","The season is picked on the Start sheet.")))'), note, "")

        # How often, from the same list
        row = 37
        bold = self.fmt(bold=True)
        self.heading(ws, row, ["How often did the player reach", "", "", "", "", "", "", "Last 5", "", "Last 10", "", "Last 20", "", "Season", ""])
        ws.write_string(row + 1, 1, "Pick a statistic and a number:", bold)
        self.pick(ws, "ReachStat", row + 1, 2, "PTS", "=GameStatList", "Pick a statistic from the list.")
        ws.write_number(row + 1, 4, self.picks.get("ReachNumber", 20), self.fmt(bg_color=INPUT, border=1, border_color="#C9B458", bold=True, align="center"))
        ws.data_validation(row + 1, 4, row + 1, 4, {"validate": "decimal", "criteria": ">=", "value": 0, "error_title": "Not a number", "error_message": "Type a number, such as 20 or 7.5."})
        ws.write_string(row + 1, 5, "or more", None)
        self.name("ReachNumber", ws, row + 1, 4)
        heads = f"$D${lst - 1}:${xl_col_to_name(last)}${lst - 1}"
        for c, n in ((8, 5), (10, 10), (12, 20)):
            block = f"$D${lst}:${xl_col_to_name(last)}${lst + n - 1}"
            count = f'COUNTIF(INDEX({block},0,MATCH(ReachStat,{heads},0)),">="&ReachNumber)'
            ws.write_formula(row + 1, c, f'=IF(PlayerGames=0,"",{count}&" of "&MIN({n},PlayerGames))', self.fmt(align="center", bold=True), "")
            ws.write_formula(row + 1, c + 1, f'=IF(PlayerGames=0,"",{count}/MIN({n},PlayerGames))', self.fmt(align="center", num_format="0%"), "")
        key = f'SUBSTITUTE(INDEX($D${key_row + 1}:${xl_col_to_name(last)}${key_row + 1},MATCH(ReachStat,{heads},0)),"_pg","")'
        count = f'COUNTIFS(GameLog[player_id],PlayerID,INDEX(GameLog[#Data],0,MATCH({key},GameLog[#Headers],0)),">="&ReachNumber)'
        ws.write_formula(row + 1, 14, f'=IF(PlayerGames=0,"",{count}&" of "&PlayerGames)', self.fmt(align="center", bold=True), "")
        ws.write_formula(row + 1, 15, f'=IF(PlayerGames=0,"",{count}/PlayerGames)', self.fmt(align="center", num_format="0%"), "")
        ws.freeze_panes(5, 2)

    def _rank_colors(self, ws, area: str) -> None:
        cell = area.split(":")[0]
        self.shade(ws, area, f"=AND(TeamsPlayed>=30,ISNUMBER({cell}),{cell}<=5)", GREEN)
        self.shade(ws, area, f"=AND(TeamsPlayed>=30,ISNUMBER({cell}),{cell}>=26)", RED)

    # ---- Matchup
    def _matchup_sheet(self) -> None:
        ws = self.matchup
        self.title(ws, "Matchup", 12)
        ws.set_column(0, 0, None, None, {"hidden": True})
        ws.set_column(1, 1, 34)
        ws.set_column(2, 12, 10.5)
        ws.set_row(2, None, None, {"hidden": True})
        bold, note, mid = self.fmt(bold=True), self.fmt(font_color=GREY, italic=True), self.fmt(align="center")
        ws.write_string(3, 1, "Upcoming game", bold)
        self.pick(ws, "GamePick", 3, 2, "", "=GameList", "Pick a game from the list, or clear the cell.", last=5)
        ws.write_string(3, 6, "Empty shows the next game.", note)
        ws.write_string(4, 1, "Or any two teams: away, home", bold)
        self.pick(ws, "AwayPick", 4, 2, "", "=TeamList", "Pick a team from the list, or clear the cell.", last=3)
        self.pick(ws, "HomePick", 4, 4, "", "=TeamList", "Pick a team from the list, or clear the cell.", last=5)
        ws.write_string(4, 6, "Both filled in: they replace the game. Clear them to go back.", note)
        ws.write_formula(6, 1, (
            f'=IF(COUNT(Status[data_through])=0,"{NO_DATA}",IF(AND(AwayPickID<>"",AwayPickID=HomePickID),"Pick two different teams.",'
            'IF(OwnPick,AwayName&" at "&HomeName&", your own pick",IF(GameRow="","No games in the next 7 days. Pick two teams.",'
            'TEXT(INDEX(UpcomingGames[game_date],GameRow),"ddd, mmm d")&IF(INDEX(UpcomingGames[tipoff_et],GameRow)="","",", "&INDEX(UpcomingGames[tipoff_et],GameRow)&" ET")'
            '&": "&AwayName&" at "&HomeName&IF(INDEX(UpcomingGames[neutral_site],GameRow)=1," (neutral site)","")'
            '&IF(AND(GamePick<>"",ISNA(MATCH(GamePick,UpcomingGames[game],0))),". The game you picked is no longer listed.","")))))'),
            self.fmt(bold=True, font_size=13), NO_DATA)

        head = self.fmt(bg_color=NAVY, font_color="white", bold=True, align="center")
        for first, name, text in ((2, "AwayName", "Away team"), (6, "HomeName", "Home team")):
            ws.merge_range(8, first, 8, first + 3, "", head)
            ws.write_formula(8, first, f"={name}", head, text)
        ws.write_blank(8, 1, None, head)
        ws.write_string(8, 10, "League", head)
        self.heading(ws, 9, ["", "Season", "Rank", "Last 10", "Away", "Season", "Rank", "Last 10", "Home", "Average"])

        ws.write_formula(9, 1, '=SeasonLabel&" regular season, per game"', self.fmt(bg_color=BLUE, font_color="white", bold=True), "This season regular season, per game")
        sides = ((2, "AwayID", "AWAY", "away"), (6, "HomeID", "HOME", "home"))
        ws.write_string(10, 1, "Wins and losses")
        ws.write_string(11, 1, "Days off before the game")
        for first, team, split, side in sides:
            season = f'TeamSeasons[team_id],{team},TeamSeasons[season],CurrentSeason,TeamSeasons[season_type],"REG"'
            ws.write_formula(10, first, f'=IF(COUNTIFS({season})=0,"",SUMIFS(TeamSeasons[wins],{season})&"-"&SUMIFS(TeamSeasons[losses],{season}))', mid, "")
            for c, s in ((first + 2, "LAST10"), (first + 3, split)):
                form = f'TeamForm[team_id],{team},TeamForm[split],"{s}"'
                ws.write_formula(10, c, f'=IF(COUNTIFS({form})=0,"",SUMIFS(TeamForm[wins],{form})&"-"&SUMIFS(TeamForm[losses],{form}))', mid, "")
            ws.write_formula(11, first, f'=IF(GameRow="","",IFERROR(INDEX(UpcomingGames[{side}_rest_days],GameRow)&"",""))', mid, "")
        top = 12
        for i, (label, key, direction, colored) in enumerate(TEAM_STATS):
            r, share = top + i, is_share(key)
            ws.write_string(r, 0, key)
            ws.write_string(r, 1, label)
            at = f"MATCH($A{r + 1},{{t}}[#Headers],0)"
            season_col = f"INDEX(TeamSeasons[#Data],0,{at.format(t='TeamSeasons')})"
            form_col = f"INDEX(TeamForm[#Data],0,{at.format(t='TeamForm')})"
            now = 'TeamSeasons[season],CurrentSeason,TeamSeasons[season_type],"REG"'
            for first, team, split, _ in sides:
                value = f"{xl_col_to_name(first)}{r + 1}"
                ws.write_formula(r, first, f'=IFERROR(AVERAGEIFS({season_col},TeamSeasons[team_id],{team},{now}),"")', self.num(share, bold=True), "")
                ws.write_formula(r, first + 1, f'=IF({value}="","",COUNTIFS({now},TeamSeasons[team],"<>LEAGUE",{season_col},"{">" if direction > 0 else "<"}"&{value})+1)', mid, "")
                for c, s in ((first + 2, "LAST10"), (first + 3, split)):
                    ws.write_formula(r, c, f'=IFERROR(AVERAGEIFS({form_col},TeamForm[team_id],{team},TeamForm[split],"{s}"),"")', self.num(share), "")
                if colored:
                    self._rank_colors(ws, f"{xl_col_to_name(first + 1)}{r + 1}:{xl_col_to_name(first + 1)}{r + 1}")
            ws.write_formula(r, 10, f'=IFERROR(AVERAGEIFS({season_col},TeamSeasons[team],"LEAGUE",{now}),"")', self.num(share, bg_color=PALE), "")
        end = top + len(TEAM_STATS)
        ws.write_string(end, 1, "Rank 1 is the best of 30 (for pace and three-pointers attempted: the highest). Green: top 5. Red: bottom 5, once all 30 have played. Last 10, away and home count all games this season.", note)

        # What each team allows, by position
        row = end + 3
        keys = row - 1
        ws.set_row(keys, None, None, {"hidden": True})
        self.heading(ws, row, ["Allowed per game, by position", *(s[0] for s in DEFENSE_STATS)])
        for i, (_, key) in enumerate(DEFENSE_STATS):
            self.key(ws, keys, 2 + i, key)
        r = row + 1
        for position, plural in (("G", "guards"), ("F", "forwards"), ("C", "centers")):
            where = f'DefenseByPosition[season],CurrentSeason,DefenseByPosition[season_type],"REG",DefenseByPosition[position],"{position}"'
            for name, team in (("AwayName", "AwayID"), ("HomeName", "HomeID"), ("", "")):
                if name:
                    ws.write_formula(r, 1, f'={name}&" to {plural}"', self.fmt(bold=True), f"{'Away' if name == 'AwayName' else 'Home'} team to {plural}")
                    ws.write_string(r + 1, 1, "    Rank (1 = allows most)")
                else:
                    ws.write_string(r, 1, f"League average to {plural}", self.fmt(bg_color=PALE))
                for i, (_, key) in enumerate(DEFENSE_STATS):
                    c = 2 + i
                    letter = xl_col_to_name(c)
                    col = f"INDEX(DefenseByPosition[#Data],0,MATCH({letter}${keys + 1},DefenseByPosition[#Headers],0))"
                    who = f"DefenseByPosition[team_id],{team}" if name else 'DefenseByPosition[team],"LEAGUE"'
                    ws.write_formula(r, c, f'=IFERROR(AVERAGEIFS({col},{where},{who}),"")', self.num(is_share(key), **({"bold": True} if name else {"bg_color": PALE})), "")
                    if name:
                        ws.write_formula(r + 1, c, f'=IF({letter}{r + 1}="","",COUNTIFS({where},DefenseByPosition[team],"<>LEAGUE",{col},">"&{letter}{r + 1})+1)', mid, "")
                if name:
                    self._rank_colors(ws, f"C{r + 2}:{xl_col_to_name(12)}{r + 2}")
                r += 2 if name else 1
        ws.write_string(r, 1, "All opposing players at the position together. Green: among the 5 that allow the most. Red: the 5 that allow the least.", note)
        ws.freeze_panes(7, 2)

    # ---- Trends
    def _trends_sheet(self) -> None:
        ws = self.trends
        self.title(ws, "Trends", 11)
        ws.set_column(0, 0, None, None, {"hidden": True})
        ws.set_column(1, 1, 24)
        ws.set_column(2, 11, 15)
        bold, note = self.fmt(bold=True), self.fmt(font_color=GREY, italic=True)
        rows = [
            ("Compare", "Players", "Players,Teams", "Pick one of the two.", "TrendKind"),
            ("Statistic", "Points", '=IF($C$4="Teams",TeamStatList,PlayerStatList)', "Pick a statistic from the list.", "TrendStat"),
            ("Games", "Regular season", "Regular season,Playoffs", "Pick one of the two.", "TrendGames"),
            ("First", "LeBron James", '=IF($C$4="Teams",TeamList,PlayerList)', TYPE_A_NAME, "TrendPick1"),
            ("Second", "Stephen Curry", '=IF($C$4="Teams",TeamList,PlayerList)', "Pick a name from the list, or clear the cell.", "TrendPick2"),
            ("Third", "Kevin Durant", '=IF($C$4="Teams",TeamList,PlayerList)', "Pick a name from the list, or clear the cell.", "TrendPick3"),
        ]
        for i, (label, value, source, message, name) in enumerate(rows):
            ws.write_string(3 + i, 1, label, bold)
            self.pick(ws, name, 3 + i, 2, value, source.split(",") if source[0] != "=" else source, message, last=3)
        wrong = "".join(f'IF(AND(TrendPick{i}<>"",TrendID{i}=""),TrendPick{i}&", ","")&' for i in (1, 2, 3))[:-1]
        ws.write_formula(9, 1, (
            f'=IF(COUNT(Status[data_through])=0,"{NO_DATA}",IF(TrendKey="","Pick a statistic for "&LOWER(TrendKind)&".",'
            f'IF({wrong}="","",{wrong}&"not in the list of "&LOWER(TrendKind)&". Pick again.")))'), self.fmt(bold=True, font_color="#B42318"), NO_DATA)

        blue = self.fmt(bg_color=BLUE, font_color="white", bold=True, align="center")
        head = TREND_ROW - 1
        totals = '{"games","dd","td","wins","losses"}'
        ws.write_formula(head, 1, f'=TrendStat&IF(OR(TrendKey="",TrendScale=100,ISNUMBER(MATCH(TrendKey,{totals},0)),ISNUMBER(MATCH(TrendKey,{{"pace","off_rtg","def_rtg","net_rtg"}},0))),""," per game")&", "&LOWER(TrendGames)',
                         self.fmt(bg_color=BLUE, font_color="white", bold=True, text_wrap=True, valign="vcenter"), "Points per game, regular season")
        ws.set_row(head, 32)
        for i in (1, 2, 3):
            ws.write_formula(head, 1 + i, f'=IF(TrendID{i}="","",TrendPick{i})', self.fmt(bg_color=BLUE, font_color="white", bold=True, align="center", valign="vcenter", text_wrap=True), "")
        ws.write_formula(head, 5, '=IF(TrendTeams,"League average","")', self.fmt(bg_color=BLUE, font_color="white", bold=True, align="center", valign="vcenter", text_wrap=True), "")

        def value(table: str, who: str, more: str) -> str:
            return (f"AVERAGEIFS(INDEX({table}[#Data],0,MATCH(TrendKey,{table}[#Headers],0)),{who},{table}[season_type],TrendType,{more})*TrendScale")

        one = self.fmt(num_format="0.0", align="center")
        for i in range(SEASONS):
            r = TREND_ROW + i
            ws.write_formula(r, 0, f'=IFERROR(LARGE(Seasons[season],{SEASONS - i}),"")', None, "")
            ws.write_formula(r, 1, f'=IFERROR(INDEX(Seasons[season_label],MATCH($A{r + 1},Seasons[season],0)),"")', bold, "")
            for k in (1, 2, 3):
                team = value("TeamSeasons", f"TeamSeasons[team_id],TrendID{k}", f"TeamSeasons[season],$A{r + 1}")
                player = value("PlayerSeasons", f"PlayerSeasons[player_id],TrendID{k}", f"PlayerSeasons[season],$A{r + 1},PlayerSeasons[is_total],1")
                ws.write_formula(r, 1 + k, f'=IFERROR(IF(TrendTeams,{team},{player}),"")', one, "")
            league = value("TeamSeasons", 'TeamSeasons[team],"LEAGUE"', f"TeamSeasons[season],$A{r + 1}")
            ws.write_formula(r, 5, f'=IF(OR(NOT(TrendTeams),TrendKey="wins",TrendKey="losses"),"",IFERROR({league},""))', one, "")
        ws.write_string(TREND_ROW + SEASONS, 1, "The newest season counts the games played so far.", note)

        chart = self.wb.add_chart({"type": "line"})
        for k, color in enumerate((BLUE, "#D9822B", "#3A9D5D")):
            chart.add_series({
                "name": ["Trends", head, 2 + k], "categories": ["Lists", 2, 11, 1 + SEASONS, 11],
                "values": ["Lists", 2, 12 + k, 1 + SEASONS, 12 + k],
                "line": {"color": color, "width": 2.5}, "marker": {"type": "circle", "size": 6, "fill": {"color": color}, "border": {"color": color}}})
        chart.set_title({"name": f"=Trends!$B${head + 1}", "name_font": {"size": 12}})
        chart.set_legend({"position": "bottom"})
        chart.set_y_axis({"major_gridlines": {"visible": True, "line": {"color": "#E5E7EB"}}, "num_format": "0.0"})
        chart.set_size({"width": 680, "height": 400})
        chart.show_na_as_empty_cell()       # package.py adds that empty means a gap
        ws.insert_chart(3, 6, chart)

        # One pick, month by month
        row = TREND_ROW + SEASONS + 2
        self.heading(ws, row, ["Month by month", *[""] * SEASONS])
        ws.write_formula(row, 1, '=IF(TrendID1="","Month by month",TrendPick1&" by month")', self.fmt(bg_color=BLUE, font_color="white", bold=True), "Month by month")
        for i in range(SEASONS):
            ws.write_formula(row, 2 + i, f"=$B{TREND_ROW + 1 + i}", blue, "")
        for m, (number, label) in enumerate(MONTHS):
            r = row + 1 + m
            ws.write_number(r, 0, number)
            ws.write_string(r, 1, label)
            for i in range(SEASONS):
                season = f"$A${TREND_ROW + 1 + i}"
                team = value("TeamMonths", "TeamMonths[team_id],TrendID1", f"TeamMonths[season],{season},TeamMonths[month],$A{r + 1}")
                player = value("PlayerMonths", "PlayerMonths[player_id],TrendID1", f"PlayerMonths[season],{season},PlayerMonths[month],$A{r + 1},PlayerMonths[is_total],1")
                ws.write_formula(r, 2 + i, f'=IFERROR(IF(TrendTeams,{team},{player}),"")', one, "")
        ws.conditional_format(row + 1, 2, row + len(MONTHS), 1 + SEASONS, {
            "type": "3_color_scale", "min_color": "#F8D3CF", "mid_color": "#FFFFFF", "max_color": "#CFEBD6"})
        ws.write_string(row + 1 + len(MONTHS), 1, "July to September were played only in 2019-20 and 2020-21. Totals such as games played count that month only.", note)
        ws.freeze_panes(1, 0)


TREND_ROW = 12      # first season row on the Trends sheet, counted from 0
