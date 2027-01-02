"""The hidden Lists sheet: lists for the yellow cells, and helper cells with names that the other sheets use."""

from __future__ import annotations

import re

from xlsxwriter.utility import xl_range_abs, xl_rowcol_to_cell

from .stats import PLAYER_STATS, PLAYER_TRENDS, SEASONS, TEAM_TRENDS, is_share
from .style import FIRST, RED_TAB, Column, Page, Value

NAMES = {"PlayerList": "=Players[player]", "TeamList": "=Teams[team_name]", "GameList": "=UpcomingGames[game]",
         "SeasonLabelList": "=Seasons[season_label]"}


def shared_columns(scoring: list[str]) -> list[Column]:
    def keys(stats) -> list[str]:
        return [k or "=ScoringKey" for _, k, *_ in stats]

    key = f"fp_{scoring[0]}_pg"
    fp = 'INDEX(PlayerSeasons[#Headers],MATCH("fp_*",PlayerSeasons[#Headers],0)+{})'
    sets = [f'=IFERROR(IF(LEFT({fp.format(i)},3)="fp_",MID({fp.format(i)},4,LEN({fp.format(i)})-6),""),"")' for i in range(8)]
    labels = [f'=IFERROR(INDEX(Seasons[season_label],{i})&"","")' for i in range(1, SEASONS + 1)]
    return [
        Column("Player statistics", [s[0] for s in PLAYER_TRENDS], "PlayerStatList"),
        Column("Player keys", keys(PLAYER_TRENDS), "PlayerStatKeys", key),
        Column("Team statistics", [s[0] for s in TEAM_TRENDS], "TeamStatList"),
        Column("Team keys", keys(TEAM_TRENDS), "TeamStatKeys", key),
        Column("Game log seasons", ["Current season", *labels], "SeasonList"),
        Column("Scoring sets", sets, "ScoringList", (scoring + [""] * 8)[:8]),
        Column("Game statistics", [s[0] for s in PLAYER_STATS if not is_share(s[1])], "GameStatList"),
    ]


def shared_values(scoring: list[str]) -> list[Value]:
    return [
        Value("CurrentSeason", '=IFERROR(INDEX(Seasons[season],MATCH(1,Seasons[is_current],0)),"")'),
        Value("SeasonLabel", '=IFERROR(INDEX(Seasons[season_label],MATCH(1,Seasons[is_current],0)),"This season")', "This season"),
        Value("GamesThrough", '=IF(COUNT(Status[data_through])=0,"","Games through "&TEXT(INDEX(Status[data_through],1),"mmm d, yyyy"))'),
        Value("TeamsPlayed", '=COUNTIFS(TeamSeasons[season],CurrentSeason,TeamSeasons[season_type],"REG",TeamSeasons[team],"<>LEAGUE")', 0),
        # Empty: looks for 0, because the unused cells of the list hold an empty text as well
        Value("ScoringName", '=IF(COUNTIF(ScoringList,IF(ScoringPick="",0,ScoringPick))>0,ScoringPick,INDEX(ScoringList,1))', scoring[0]),
        Value("ScoringKey", '="fp_"&ScoringName&"_pg"', f"fp_{scoring[0]}_pg"),
    ]


def write(page: Page, columns: list[Column], values: list[Value]) -> None:
    """The columns side by side, then the named values below each other. Tells the book where each column is."""
    bold, heads = page.fmt(bold=True), [column.head for column in columns]
    page.write(0, 0, "Helper lists for the other sheets. Nothing to change here.", bold)
    for col, column in enumerate(columns):
        page.write(1, col, column.head, bold)
        shown = column.shown if isinstance(column.shown, list) else [column.shown] * len(column.cells)
        for i, text in enumerate(column.cells):
            if isinstance(text, int):
                page.write(FIRST + i, col, text)
                continue
            text = re.sub(r"{(above|here)(?::(.+?))?}", lambda m: xl_rowcol_to_cell(FIRST + i - (m[1] == "above"), heads.index(m[2]) if m[2] else col), text)
            page.write(FIRST + i, col, (text, shown[i]) if text.startswith(("=", "{=")) else text)
        page.book.areas[column.head] = (FIRST, col, FIRST + len(column.cells) - 1, col)
        if column.name:
            page.book.wb.define_name(column.name, f"=Lists!{xl_range_abs(*page.book.areas[column.head])}")
    col = len(columns) + 1
    for i, value in enumerate(values, start=FIRST):
        page.write(i, col, value.name)
        page.write(i, col + 1, (value.formula, value.shown))
        page.name(value.name, i, col + 1)
        page.book.areas[value.name] = (i, col + 1, i, col + 1)
    for name, column in NAMES.items():
        page.book.wb.define_name(name, column)
    page.ws.set_column(0, col + 1, 30)
    page.ws.set_tab_color(RED_TAB)
    page.ws.hide()
