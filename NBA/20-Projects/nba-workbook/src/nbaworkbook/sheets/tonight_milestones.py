"""The Tonight Milestones sheet: the list of Tonight, and on the right of each player ten steps such as 20+, with how often the
player reached them. The step that the average reaches is green, a safer one has a dashed border.

The list comes from tonight.py, the rules of the steps from milestones.py. Here is what joins them. In PlayerGames the games of a
player stand together, the newest first. So the Lists sheet walks from player to player instead of searching 100,000 rows for
each of them: see _block. This depends on the data alone, so a click in a yellow cell does not repeat it. All counting is done in
the player's own rows: from FIRST_GAME, the newest one, down to TO.
"""

from __future__ import annotations

from xlsxwriter.utility import xl_rowcol_to_cell

from .fantasy import POOL
from .milestones import (CHOICES, FAINT, FEWER, GREEN_LOOK, GROUPS, LAST_GAMES, POINTS, SAFE_LOOK, SHORT, SIZES, SORTED, USUAL, VERSUS, first_step, games, green_step,
                         middle, reached, safer_step, step_text, usual_unit)
from .style import BLUE, LINE, NAVY, Column, Page, Sheet, Value, band
from .tonight import DEFAULT, FIRST, HEAD, LAST, PLAYED, RANK, ROSTER, ROWS, SIDE, ListPage, draw, helpers, unknown

MOST, FEW = 10, 5                           # steps shown. The statistics with small numbers have 5
SEASONS = 3                                 # against the opponent: this season and the two before it
SAME = "Same as Sort by"
AGAINST = f"Against the opponent, last {SEASONS} seasons"
NO_GREEN = "No green: the average is under the first step."
MISSING = "The single games are not loaded yet. Click Data > Refresh All."
WIDTH = 11.3
IDS = "PlayerGames[player_id]"
NEAR = 2000                                 # rows of PlayerGames: more games than anybody plays in ten seasons

# The columns behind those of the list: the steps, then hidden ones. BLOCK: the place of the player in TmBlocks. FIRST_GAME is a row
# of PlayerGames. RECENT: the games of the last 3 seasons, MET: those of them against the opponent, RIVAL. MEANS: the five
# averages. COUNTED: the games that count, down to the row TO, against WHO ("*": any team)
STEPS = range(RANK + 1, RANK + 1 + MOST)
BLOCK, FIRST_GAME, SEASON_GAMES, RECENT, RIVAL, MET = range(PLAYED + MOST + 1, PLAYED + MOST + 7)
MEANS = range(MET + 1, MET + 1 + len(CHOICES))
COUNTED, TO, WHO, UNIT, GREEN, HITS, SAFE, START = range(MEANS[-1] + 1, MEANS[-1] + 9)


def _at(name: str, n: object) -> str:
    return f"INDEX({name},{n})"


def _among(statistics: list[str]) -> str:
    return "ISNUMBER(MATCH(TmStepsStat,{" + ",".join(f'"{s}"' for s in statistics) + "},0))"


def _next_block() -> str:
    """Formula: the first row of the next player, from the cell above, which has that of this one. Below the last player: nothing."""
    row = "{above}"
    near = f"{_at(IDS, row)}:{_at(IDS, f'MIN(ROWS({IDS}),{row}+{NEAR})')}"
    return f'IF(N({row})=0,"",IF({row}>ROWS({IDS}),"",{row}+COUNTIF({near},{_at(IDS, row)})))'


def _block(k: int) -> dict[str, str]:
    """The games of player k in PlayerGames, in the order of that table. TmBlocks has the first row of each player, and behind the
    last one the row below the table."""
    first, player, last = _at("TmBlocks", k), _at("TmBlockIDs", k), f'{_at("TmBlocks", k + 1)}-1'
    orders = games("game_order", first, last)

    def since(season: str) -> str:
        return f'IF({player}="",0,COUNTIF({games("season", first, last)},">="&{season}))'
    return {
        "TmBlockIDs": f'IF(N({_at("TmBlocks", k + 1)})=0,"",{_at(IDS, first)})',
        # 1: all games of the player stand here, the newest first and the oldest last. 0: no, so somebody sorted the sheet
        "TmBlockFine": f'IF({player}="",1,IF(AND(COUNTIF(TmBlockIDs,{player})=1,{_at("PlayerGames[game_order]", first)}=MAX({orders}),{_at("PlayerGames[game_order]", last)}=MIN({orders})),1,0))',
        "TmSeasonGames": since("CurrentSeason"),
        "TmRecentGames": since("TmSince"),          # in the seasons that count against the opponent
    }


def _place(n: int) -> str:
    """Player n of FantasyPlayers: the place in TmBlocks, 0 without a game."""
    return f'=IF({n}>COUNTA(FantasyPlayers[player_id]),0,IFERROR(MATCH({_at("FantasyPlayers[player_id]", n)},TmBlockIDs,0),0))'


_blocks = [_block(k) for k in range(1, POOL + 1)]
_values, _columns = helpers("Tm")
COLUMNS = (
    *_columns,
    Column("TmStepsList", [SAME, *SHORT], "TmStepsList"),
    Column("TmStepsKeys", ["", *(key for _, key, _ in GROUPS)], "TmStepsKeys"),         # blank: the chosen fantasy scoring
    Column("TmChoices", [*CHOICES], "TmChoices"),
    Column("TmBlocks", ['=IF(TmLoaded,1,"")', *["=" + _next_block()] * POOL], "TmBlocks"),
    *(Column(name, ["=" + row[name] for row in _blocks], name, {"TmBlockIDs": "", "TmBlockFine": 1}.get(name, 0)) for name in _blocks[0]),
    Column("TmPlaces", [_place(n) for n in range(1, POOL + 1)], "TmPlaces", 0),
)
_usual = SHORT.index(DEFAULT) + 2           # the place in TmStepsList
VALUES = (
    *_values,
    # The place of the statistic in TmStepsList. The first place is "Same as Sort by". 0: the statistic of Sort by has no steps
    Value("TmStepsAsked", '=IF(TmStepsPick="",1,IFERROR(MATCH(TmStepsPick,TmStepsList,0),1))', 1),
    Value("TmStepsFound", "=IF(TmStepsAsked>1,TmStepsAsked,IFERROR(MATCH(TmStat,TmStepsList,0),0))", _usual),
    Value("TmStepsRow", "=MAX(2,TmStepsFound)", _usual),
    Value("TmStepsStat", "=INDEX(TmStepsList,TmStepsRow)", DEFAULT),
    Value("TmStepsColumn", '=IF(TmGameCount=0,"",IFERROR(MATCH(IF(INDEX(TmStepsKeys,TmStepsRow)="","fp_"&ScoringName,INDEX(TmStepsKeys,TmStepsRow)),PlayerGames[#Headers],0),""))'),
    Value("TmStepsShown", f"=IF({_among([s for s, (*_, shown) in zip(SHORT, GROUPS) if shown == FEW])},{FEW},{MOST})", MOST),
    Value("TmStepsPoints", f"={_among([s for s, (_, key, _) in zip(SHORT, GROUPS) if key in POINTS])}", True),
    Value("TmLoaded", f"=COUNTA({IDS})>0", False),
    # Whether PlayerGames is there, and as published: the walk from player to player ends below the table, and every player is met once
    Value("TmTidy", f"=AND(TmLoaded,MAX(TmBlocks)=ROWS({IDS})+1,COUNTIF(TmBlockFine,0)=0)", False),
    Value("TmStepsReady", '=AND(TmTidy,TmStepsColumn<>"")', False),
    Value("TmBy", f'=IF(TmByPick="",{USUAL},IFERROR(MATCH(TmByPick,TmChoices,0),{USUAL}))', USUAL),
    Value("TmSince", f"=IF(N(CurrentSeason)=0,0,CurrentSeason-{SEASONS - 1})", 0),
)
PROBLEMS = (
    unknown("TmStepsPick", "TmStepsList", SAME, f"Steps for: not in the list. The {SAME[0].lower()}{SAME[1:]} is used."),
    'IF(TmStepsFound=0,TmStat&" has no steps. Those for PTS are shown: pick another statistic in Steps for.  ","")',
    unknown("TmByPick", "TmChoices", CHOICES[USUAL - 1], f"Highlight by: not in the list. {CHOICES[USUAL - 1]} is used."),
    f'IF(TmTidy,"",IF(TmLoaded,"{SORTED}","{MISSING}")&"  ")',
)


def write(page: Page) -> None:
    page = ListPage(page, "Tm", MOST)
    draw(page, PROBLEMS)
    page.ws.set_column(STEPS[0], STEPS[-1], WIDTH)
    page.ws.set_column(BLOCK, START, None, None, {"hidden": True})
    page.ws.set_zoom(80)                    # so that a full HD screen shows every column
    _above(page)
    _steps(page)
    _marks(page)


def _above(page: ListPage) -> None:
    """The yellow cells for the steps, what the colors and lines mean, and the headings."""
    left, bold, center = STEPS[0], page.fmt(bold=True), {"align": "center", "valign": "vcenter"}
    for label, name, c, value, source, message in (("Steps for", "TmStepsPick", left, SAME, "=TmStepsList", "Pick a statistic from the list."),
                                                   ("Highlight by", "TmByPick", left + 3, CHOICES[USUAL - 1], "=TmChoices", "Pick one of the five averages from the list.")):
        page.write(2, c, label, bold)
        page.pick(name, 3, c, value, source, message, last=c + 1)
    example = "20+  7/10:  20 or more in 7 of 10 games.  Only 20+: no such game."
    page.write(4, left, (f'="{example}"&IF(TmStepsPoints,"  {SIZES}.","")', f"{example}  {SIZES}."), page.fmt())
    page.write(5, left, "20+  7/10", page.fmt(**center, **GREEN_LOOK))
    page.write(5, left + 1, "the step that the average reaches", page.fmt(indent=1))
    page.write(5, left + 4, "15+  9/10", page.fmt(**center, **SAFE_LOOK))
    page.write(5, left + 5, "safer: reached more often than green, in at least 60% of the games", page.fmt(indent=1))
    # With the texts for turnovers and fantasy points there is no room for NO_GREEN
    rest = "Light grey: not reached in any of these games.  History, not a forecast."
    scoring = 'SUBSTITUTE(ScoringName,"_"," ")'
    page.write(6, left, (f'=IF(TmStepsStat="TOV","{FEWER}  ",IF(TmStepsStat="{DEFAULT}","Scoring: "&{scoring}&", picked on the Fantasy sheet.  ","{NO_GREEN}  "))&"{rest}"',
                         f"Scoring: {page.book.scoring[0].replace('_', ' ')}, picked on the Fantasy sheet.  {rest}"), page.note)
    look = {"font_color": "white", "bold": True, **center, "left": 1, "left_color": "#FFFFFF"}
    page.write(HEAD, left, ('=TmStepsStat&": steps, and in how many games each was reached"', f"{DEFAULT}: steps, and in how many games each was reached"), page.fmt(**look, bg_color=NAVY), STEPS[-1])
    page.write(HEAD + 1, left, (f'=IF(TmBy={VERSUS},"{AGAINST}",INDEX(TmChoices,TmBy))', CHOICES[USUAL - 1]), page.fmt(**look, bg_color=BLUE), STEPS[-1])


def _steps(page: ListPage) -> None:
    for i in range(ROWS):
        r = FIRST + i

        def cell(c: int) -> str:
            return f"${xl_rowcol_to_cell(r, c)}"
        roster, side = cell(page.at(ROSTER)), cell(page.at(SIDE))
        block, first, season, recent, rival, met, n, to, who, unit, green, hits, safe, start = map(cell, (BLOCK, FIRST_GAME, SEASON_GAMES, RECENT, RIVAL, MET, COUNTED, TO, WHO, UNIT, GREEN, HITS, SAFE, START))
        means, versus = f"{cell(MEANS[0])}:{cell(MEANS[-1])}", f"TmBy={VERSUS}"

        def values(last: str) -> str:
            return games("", first, last, "TmStepsColumn")

        def opponents(last: str) -> str:
            return games("opponent", first, last)

        def times(number: str) -> str:
            return reached(values(to), number, opponents(to), who)
        latest, counts = f"{first}+{recent}-1", (season, *(f"MIN({most},{season})" for most in LAST_GAMES), met)
        cells = {
            **{c: f"IF({block}=0,0,{_at(name, block)})" for c, name in ((FIRST_GAME, "TmBlocks"), (SEASON_GAMES, "TmSeasonGames"), (RECENT, "TmRecentGames"))},
            RIVAL: f'IFERROR({_at("Teams[team]", _at("TmOpponentRows", side))},"")',
            MET: f"IF({recent}=0,0,COUNTIF({opponents(latest)},{rival}))",
            **{c: f'IF({count}=0,"",SUM({values(f"{first}+{count}-1")})/{count})' for c, count in zip(MEANS, counts[:-1])},
            MEANS[-1]: f'IF({met}=0,"",SUMIFS({values(latest)},{opponents(latest)},{rival})/{met})',
            COUNTED: f'CHOOSE(TmBy,{",".join(counts)})', TO: f"{first}+IF({versus},{recent},{n})-1", WHO: f'IF({versus},{rival},"*")',
            UNIT: f"IF(TmStepsPoints,{usual_unit(means)},1)",
            GREEN: green_step(means, "TmBy", n, unit), HITS: f"IF({green}=0,0,{times(f'{green}*{unit}')})",
            SAFE: safer_step("TmBy", n, unit, green, hits, values(to), opponents(to), rival),
            START: first_step(green, safe, f"IF(TmStepsShown={MOST},{middle(means, unit)},1)", "2-TmStepsShown"),
        }
        page.write(r, BLOCK, (f'=IF({roster}="","",IF(TmStepsReady,{_at("TmPlaces", roster)},""))', ""))
        for c, formula in cells.items():
            page.write(r, c, (f'=IF({block}="","",{formula})', ""))
        for j, c in enumerate(STEPS):
            blank, number = f'{block}=""' if j < FEW else f'OR({block}="",TmStepsShown={FEW})', f"({start}+{j})*{unit}"
            page.write(r, c, (f'=IF({blank},"",{step_text(number, n, times(number))})', ""), page.fmt(**band(i), align="center", **({"left": 1, "left_color": LINE} if j == 0 else {})))


def _marks(page: ListPage) -> None:
    """The green step, the safer one, and those never reached. Each case has a rule of its own, below those for the headings from
    tonight.py: LibreOffice uses only the first one that fits."""
    green, safe, start = (f"N(${xl_rowcol_to_cell(FIRST, c)})" for c in (GREEN, SAFE, START))
    for j, c in enumerate(STEPS):
        for step, look in ((green, GREEN_LOOK), (safe, SAFE_LOOK)):
            page.rule((FIRST, c, LAST, c), f"=AND({step}>0,{step}={start}+{j})", **look)
    page.rule((FIRST, STEPS[0], LAST, STEPS[-1]), f'=ISNUMBER(FIND("  0/",{xl_rowcol_to_cell(FIRST, STEPS[0])}))', font_color=FAINT)


SHEET = Sheet("Tonight Milestones", "The list of Tonight, and for each player how often they reached steps such as 20+ points: the step of the average, and a safer one.",
              write, VALUES, COLUMNS)
