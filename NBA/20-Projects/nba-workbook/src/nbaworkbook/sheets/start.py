"""The Start sheet: how to refresh, the settings, what each sheet is for, and where the data comes from."""

from __future__ import annotations

from .. import VERSION
from ..queries import OWN
from . import fantasy, props
from .style import BLUE, LINE, NAVY, NO_DATA, RED_TAB, Page, Sheet

REPO = "https://github.com/wes-blue/sports-analysis"
SOURCE = "https://github.com/sportsdataverse/sportsdataverse-data"
REFRESH = [
    "If Excel shows a yellow bar, click Enable Editing, then Enable Content.",
    "On the Data tab, click Refresh All. The first time takes longest.",
    "If Excel asks how to connect, choose Anonymous and Connect.",
    "If Excel asks about privacy levels, choose Public for each entry and click Save. Everything the workbook reads is public.",
]
ABOUT = [
    "Data: SportsDataverse (sportsdataverse.org), originally from ESPN, licensed under CC BY 4.0.",
    "This project modified the data: it corrects known errors, leaves out some games, and calculates the averages, ratings and fantasy points.",
    "Pace and ratings are estimates from the box score. Compare them with each other, not with other sites.",
    "A non-commercial project, not affiliated with or endorsed by the NBA, ESPN or SportsDataverse.",
]
LINKS = [
    (SOURCE, f"Source files: {SOURCE.removeprefix('https://')}"),
    ("https://creativecommons.org/licenses/by/4.0/", "Licence of the data: CC BY 4.0"),
    ("internal:'Dictionary'!B4", "What every short name, mark and column means"),
    (f"{REPO}/blob/main/NBA/00-Governance/TABLES.md", "More about every table and column (web page)"),
    (f"{REPO}/tree/main/NBA", "Project page"),
]


def _status() -> str:
    """Formula: whether games are missing. Only games in the schedule count, so a break is not late. A game of the last
    day with data can still be without a score, when the update came before its end."""
    late, yesterday = (f'COUNTIFS(Schedule[final],0,Schedule[game_date],">="&INDEX(Status[data_through],1),Schedule[game_date],"{when}"&TODAY()-1)' for when in "<=")
    return (f'=IF(OR(COUNT(Status[data_through])=0,COUNT(Schedule[game_date])=0),"",IF({late}>0,"▲ "&IF({late}=1,"1 finished game is",{late}&" finished games are")'
            f'&" missing. Click Data > Refresh All.",IF({yesterday}>0,"Yesterday\'s games are not in yet ("&{yesterday}&"). They usually arrive during the day. Then click Data > Refresh All.",'
            'IF(TODAY()-MAX(Schedule[game_date])>3,"No games after "&TEXT(MAX(Schedule[game_date]),"mmm d")&" are known. Click Data > Refresh All to look for new ones.",'
            '"Up to date: every game before today is in."))))')


def write(page: Page) -> None:
    ws, bold, left = page.ws, page.fmt(bold=True), page.fmt(align="left")
    line = {"bottom": 1, "bottom_color": LINE}
    text, label = page.fmt(valign="top", **line), page.fmt(bold=True, valign="top", **line)
    link = page.fmt(font_color=BLUE, underline=1)
    for c, width in enumerate((2, 32, 26, 90)):
        ws.set_column(c, c, width)
    page.title("NBA Analysis", 3)

    page.write(2, 1, "Games through", bold)
    page.write(2, 2, (f'=IF(COUNT(Status[data_through])=0,"{NO_DATA}",INDEX(Status[data_through],1))', NO_DATA),
               page.fmt(num_format="ddd, mmm d, yyyy", align="left", bold=True))
    page.write(3, 1, "Data updated", bold)
    page.write(3, 2, ('=IFERROR(SUBSTITUTE(LEFT(INDEX(Status[updated_utc],1),16),"T"," ")&IF(COUNT(Status[data_through])=0,""," UTC"),"")', ""), left)
    page.write(4, 1, "Workbook version", bold)
    page.write(4, 2, VERSION, left)

    page.write(5, 1, "Data status", bold)
    page.write(5, 2, (_status(), ""), bold, last=3)
    page.mark((5, 2, 5, 3), '=LEFT($C$6,10)="Up to date"', True)
    page.mark((5, 2, 5, 3), '=LEFT($C$6,1)="▲"', False)

    row = 7
    page.heading(row, ["Refresh", "", ""])
    for i, step in enumerate(REFRESH, start=1):
        page.write(row + i, 1, f"{i}.  {step}", text, last=3)

    row += len(REFRESH) + 2
    page.heading(row, ["Settings", "", ""])
    for i, (setting, name, value, source, message, note) in enumerate([
        ("Game-by-game season", "GameLogSeason", "Current season", "=SeasonList", "Pick a season from the list.",
         "Fills the game list on the Player sheet. After a change, click Refresh All."),
        ("Seasons of single games to load", "HistorySeasons", 5, [3, 5, 10], "Pick 3, 5 or 10.",
         "For Props and Trends. More seasons make Refresh All slower. Click Refresh All after a change."),
    ], start=1):
        page.write(row + i, 1, setting, bold)
        page.pick(name, row + i, 2, value, source, message)
        page.write(row + i, 3, note, page.fmt(indent=1))
    page.write(row + 3, 1, "Fantasy scoring", bold)         # only shown here: it is picked where the points are typed
    ws.write_url(row + 3, 2, f"internal:'Fantasy'!{fantasy.COUNTS_AT}", link, page.book.scoring[0], "Go to the choice on the Fantasy sheet")
    page.write(row + 3, 2, ("=ScoringName", page.book.scoring[0]), link)
    own = f"To count with the points you type, pick {OWN} on the Fantasy sheet, cell {fantasy.COUNTS_AT}."
    page.write(row + 3, 3, (f'=CHOOSE(1+ScoringState,"{own}","Your own points, typed on the Fantasy sheet, count on every sheet.",'
                            f'"The points you typed on the Fantasy sheet do not count now. Pick {OWN} there, in cell {fantasy.COUNTS_AT}.",'
                            '"You typed new points on the Fantasy sheet. Click Refresh All to use them on every sheet.")', own), page.fmt(indent=1))

    row += 5
    page.heading(row, ["Sheets", "", ""])
    for sheet in page.book.sheets:
        if sheet.about:
            row += 1
            ws.write_url(row, 1, f"internal:'{sheet.name}'!B4", page.fmt(font_color=BLUE, underline=1, valign="top", **line), sheet.name)
            page.write(row, 2, sheet.about, text, last=3)
    page.write(row + 1, 1, "Other sheets", label)
    page.write(row + 1, 2, "The data, one table per sheet. Use them for your own PivotTables.", text, last=3)
    page.write(row + 2, 1, "New version of this workbook", label)
    page.write(row + 2, 2, f"Copy Props {props.COPY} and Fantasy {fantasy.COPY} to the same place, with Paste Special > Values. Then pick the settings and Fantasy {fantasy.COUNTS_AT} again.", text, last=3)
    page.write(row + 3, 1, "Tab colors", label)
    ws.merge_range(row + 3, 2, row + 3, 3, "", text)
    ws.write_rich_string(row + 3, 2, *(part for color, meaning in (
        (NAVY, " Navy: this sheet.    "), (BLUE, " Blue: analysis. Change the yellow cells.    "), (RED_TAB, " Red: information. Not meant to be edited."))
        for part in (page.fmt(font_color=color), "■", meaning)), text)

    row += 5
    page.heading(row, ["About the data", "", ""])
    for about in ABOUT:
        row += 1
        page.write(row, 1, about, text, last=3)
    for url, shown in LINKS:
        row += 1
        ws.write_url(row, 1, url, link, shown)


SHEET = Sheet("Start", "", write, tab=NAVY)
