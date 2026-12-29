"""The data sheets: one empty table per query, which Refresh All fills.

The bands come from the table style, and the marks for a new player or team from conditional formats, so both follow
when a sheet is sorted or filtered. SUBTOTAL(103, cell) is 1 when that row is visible.
"""

from __future__ import annotations

from datetime import date, datetime

from xlsxwriter.utility import xl_col_to_name

from ..queries import DATES, TEXT, WHOLE, Query
from .stats import is_share
from .style import BLUE, GROUP, NAVY, NOTE, RED_TAB, Page

LAST_ROW = 1048575
# What starts a new block of rows. "first": tint its first row; "line": only a line above it
BLOCKS = {
    "PlayerForm": ("first", ["player_id"]), "PlayerSeasons": ("first", ["player_id"]), "PlayerMonths": ("first", ["player_id"]),
    "PlayerHistory": ("first", ["player_id"]),
    "TeamForm": ("first", ["team_id"]), "TeamGames": ("line", ["game_date"]), "GameLog": ("line", ["game_id", "team_id"]),
    "DefenseByPosition": ("line", ["team_id"]), "UpcomingGames": ("line", ["game_date"]),
    "Schedule": ("line", ["game_date"]),
}
LEAGUE_ROWS = ("TeamSeasons", "TeamMonths")
FREEZE = ("player", "team", "team_name")    # the last column that stays in view: the first of these that exists
POINTS_TABLE = "Scoring"                    # its numbers can have any number of decimals
CENTERED = set("""season season_label season_type year_month month is_total is_current position team_id team home_away
    opponent_id opponent result starter dd td neutral_site home_team_id home_team away_team_id away_team tipoff_et
    checks_passed current_season final""".split()) | DATES
WIDTHS = {"player": 25, "team_name": 25, "game": 31, "player_months_file": 41, "url": 125, "player_box_url": 125, "sha256": 72,
          "last_modified": 30, "updated_utc": 22, "problem": 30, "effect": 64, "teams": 12, "kind": 20, "opponent": 13, "split": 13, "key": 14, "bytes": 13, "meaning": 45}


def look(column: str, table: str) -> dict:
    if column in CENTERED:
        return {"align": "center"} | ({"num_format": "yyyy-mm-dd"} if column in DATES else {})
    if column in TEXT:
        return {}
    if table == POINTS_TABLE:
        return {"num_format": "General"}
    return {"num_format": "#,##0_)" if column in WHOLE else "0.0%_)" if is_share(column) else "0.0_)"}


def write(page: Page, q: Query, rows: list[list]) -> None:
    ws, columns = page.ws, []
    for i, c in enumerate(q.columns):
        style = look(c, q.name)
        # Room for the filter button, which would cover a header on the right
        head = page.fmt(bg_color=BLUE, font_color="white", bold=True, **({"align": "left"} if c in TEXT else {"align": "right", "indent": 2}))
        ws.set_column(i, i, WIDTHS.get(c, max(9, len(c) + 4)), page.fmt(**style))
        columns.append({"header": c, "header_format": head, **({"format": page.fmt(**style)} if style else {})})
    for r, row in enumerate(rows, start=1):
        for c, value in enumerate(row):
            if value is None:
                continue
            cell = page.fmt(**look(q.columns[c], q.name))
            if isinstance(value, date):
                ws.write_datetime(r, c, datetime(value.year, value.month, value.day), cell)
            elif isinstance(value, str):
                ws.write_string(r, c, value, cell)
            else:
                ws.write_number(r, c, value, cell)
    ws.add_table(0, 0, max(1, len(rows)), len(q.columns) - 1, {"name": q.name, "style": "Table Style Medium 2", "columns": columns})
    ws.freeze_panes(1, next((q.columns.index(c) + 1 for c in FREEZE if c in q.columns), 0))
    ws.set_tab_color(RED_TAB)
    _blocks(page, q)


def _blocks(page: Page, q: Query) -> None:
    whole = (1, 0, LAST_ROW, len(q.columns) - 1)
    if q.name in LEAGUE_ROWS:
        page.rule(whole, f'=${xl_col_to_name(q.columns.index("team"))}2="LEAGUE"', bg_color=GROUP, bold=True, top=1, top_color=NAVY)
        return
    if q.name not in BLOCKS:
        return
    kind, keys = BLOCKS[q.name]
    key, *_ = letters = [f"${xl_col_to_name(q.columns.index(k))}" for k in keys]
    if kind == "line":
        change = ",".join(f"{x}2<>{x}1" for x in letters)
        page.rule(whole, f'=AND({key}2<>"",OR({change}),SUBTOTAL(103,{key}1)=1)', top=1, top_color=NAVY)
        return
    page.rule(whole, f"=AND({key}2<>{key}1,{key}2={key}3,SUBTOTAL(103,{key}3)=1)", bg_color=GROUP, bold=True, top=1, top_color=NAVY)
    # The names a row repeats from the row above step back
    names = next(i for i, c in enumerate(q.columns) if c in ("last_game_date", "is_total", "games", "split"))
    page.rule((1, 0, LAST_ROW, names - 1), f"=AND({key}2={key}1,A2=A1,SUBTOTAL(103,{key}1)=1)", font_color=NOTE)
