"""The Draft sheet, to keep open while a fantasy league drafts: who is taken, whose turn it is, and the best players left, in one
list from any NBA team and in one from the teams that nobody of mine plays for.

All calculations are on the hidden sheet DraftCalc. A pick comes every few seconds, so what a typed name changes is kept
apart from what it does not:

- Once per refresh: the look-ups in PlayerSeasons, and the parts of each player's name.
- Once per ranking: the score of each player of FantasyPlayers and the order. The ranked players stand there best first.
- With each name typed: whom that cell means, and those read out of the same range, see YELLOW (names.py, then the short names in
  _typed), and from there on only counting: who is gone, which teams I have, and the first players left.

A short name is compared with the parts of the names of FantasyPlayers. The players it fits are added up as one number, see
WEIGHT, which tells at once how many there are and, when one of them is meant, which one.
"""

from __future__ import annotations

from xlsxwriter.utility import xl_range_abs, xl_rowcol_to_cell

from .fantasy import IN_SLOT, LEAGUE, MINE, P_POS, P_SCORE, P_TEAM, POOL, POSITIONS, SLOTS, TAKEN, TEAMS, Block
from .style import AMBER, BAD, BAND, BLUE, GOOD, INPUT, INPUT_EDGE, LINE, LONG, NAVY, NO_DATA, NOTE, RED_TAB, WARNING, Page, Sheet, Typed, band
from .tonight import unknown

RANKINGS = ("FPTS per game, this season", "FPTS per game, last season", "FPTS per game, expected",
            "FPTS, missed games count as 0, this season", "FPTS, missed games count as 0, last season")
ROWS = 30                                       # of both lists, and of each column of names taken by others
OUT = 10                                        # games missed in a row from which a player is hidden
LEAST, TEAMS_IN, ROUNDS, MOST = 10, 10, 13, 1   # the yellow cells when the file is new
ENOUGH = 150, 10                                # so many players with so many games: the season can be ranked
KNOWN = 200                                     # a short name that fits several players means the one among the best 200
SELDOM = 0.6                                    # a smaller share of the games is red
FRESH = "#1E6B3A"                               # the bar of the second list

# The Draft sheet, counted from 0. The hidden columns behind the lists: number of the row, places of the players of both
# lists among the ranked ones, 1 for each yellow cell that is red, and which rows of My picks look white
TOP = 9
NUMBER, WHO, MY_POS, MY_TEAM, MY_FP = range(1, 6)
OTHERS, LIST1, LIST2 = 7, 14, 22
LAST = LIST2 + 7
ROW_NO, FIRST1, FIRST2, MY_RED, RED = range(LAST + 1, LAST + 6)
WHITE = RED + TAKEN // ROWS
WIDTHS = (1, 4, 20.5, 4, 6, 7, 1, *[14] * (TAKEN // ROWS), 0.8, 0.5, 5, 21.5, 4, 5.5, 9.3, 6.5, 8.3, 1, 5, 21.5, 4, 5.5, 9.3, 6.5, 8.3, 7.5)
# A name that is moved with the mouse, or cut and pasted, turns every formula that names the cell it lands on into #REF!. So
# each yellow cell is read out of a wider range, whose ends are cells that nobody moves: the column of My picks from its heading
# to the cell below, and the row of names taken by others with the empty columns beside it
YELLOW = [(f"Draft!{xl_range_abs(TOP - 1, WHO, TOP + MINE, WHO)}", i + 2) for i in range(MINE)] + [
    (f"Draft!{xl_range_abs(row, OTHERS - 1, row, OTHERS + TAKEN // ROWS)}", c + 2) for c in range(TAKEN // ROWS) for row in range(TOP, TOP + ROWS)]
BELOW = "Draft!" + xl_range_abs(TOP + ROWS, OTHERS - 1, TOP + ROWS + 999, OTHERS + TAKEN // ROWS)
TEAM_BAR = TOP + MINE + 1                       # MY TEAM SO FAR


def _block(col: int, rows: int, cols: int = 1, row: int = 2) -> Block:
    return Block(row, col, rows, cols, "DraftCalc")


# The DraftCalc sheet
SETTINGS, TURNS, CHOICES = _block(1, 40), _block(3, MINE), _block(3, len(RANKINGS), row=22)
RANKED = _block(5, POOL, 13)
ROW, SCORE, LEFT, FREE, TEAM_NO, POS, SHARE, MATES, COUNT_NAMES, COUNT1, COUNT2, NAME, ORDER = range(13)
CLUBS, MY, HAVE, PLACES = _block(18, TEAMS, 3), _block(22, MINE, 5), _block(28, 3), _block(29, len(SLOTS))
TYPED = _block(31, MINE + TAKEN, 14)
RAW, TEXT, NAMED, WHOLE, FIRST, REST, SUFFIX, FIT_LAST, FIT_START, FIT_WORD, AT, PROBLEM, AGAIN, SEEN = range(14)
PLAYER = _block(46, POOL, 21)
G_NOW, G_BEFORE, FP_NOW, FP_BEFORE, P_NAME, P_FIRST, P_REST, P_LAST, P_SUFFIX, EXPECTED, WEIGHT, P_GAMES, P_SHARE, FPTS, KEY, HIDDEN, OUTSIDE, GONE, SHOWN, FITS, LISTED = range(21)
NOT_SHOWN, REDS, ADVICE = _block(68, 5, 2), _block(71, 2, 5), _block(77, 16)
CELL, WHY, TYPED_TEXT, PLAYERS, RED_TEXT = range(5)
A_CELL, A_START, A_LAST, A_WORD, A_SUFFIX, BEST, SECOND, LETTERS, ENOUGH_LETTERS = 0, 1, 2, 3, 4, 5, 6, 7, 15
# Not a name: the letters of a team, also those that other sites use, and positions
OTHER_TEAMS = "GSW", "NYK", "SAS", "NOP", "UTA", "WAS"
SPOTS = "PG", "SG", "SF", "PF", "UTIL", "G", "F", "C"
UNKNOWN, UNCLEAR, SEVERAL, TWICE = 1, 2, 3, 4   # why a cell is red
# A score and a place in FantasyPlayers in one number, so that LARGE finds the best player and equal ones in the order of the table
UNIT = 1000
_ranked = f"(ROUND({{}}*1E6,0)+1E11)*{UNIT}"


def _nth(column: int, n: object) -> str:
    """Formula: the row of the n-th best number in a column of PLAYER."""
    return f"MATCH(LARGE({PLAYER.down(column)},{n}),{PLAYER.down(column)},0)"


def _of(column: str, row: str) -> str:
    return f"INDEX(FantasyPlayers[{column}],{row})"


def _any(*texts: str) -> str:
    return "{" + ",".join(f'"{text}"' for text in texts) + "}"


def _whole(pick: str, least: int, most: object, other: int) -> str:
    """The number in a yellow cell, or another one when it does not fit."""
    return f"=IF(ISNUMBER({pick}),IF(AND({pick}>={least},{pick}<={most},{pick}=INT({pick})),{pick},{other}),{other})"


def calculate(page: Page) -> None:
    """The hidden sheet."""
    bold = page.fmt(bold=True)
    page.write(0, 0, "Calculations for the Draft sheets. Nothing to change here.", bold)

    def put(block: Block, r: int, c: int, formula, shown=0) -> None:
        if isinstance(formula, str) and formula.startswith("="):
            formula = formula.replace("DraftCalc!", ""), shown
        page.write(block.row + r, block.col + c, formula)

    def head(block: Block, *columns: str) -> None:
        for c, text in enumerate(columns):
            page.write(block.row - 1, block.col + c, text, bold)

    def name(text: str, block: Block, c: int = 0) -> None:
        page.book.wb.define_name(text, f"={block.down(c)}")

    _settings(page)
    head(TURNS, "my turns")
    for i in range(MINE):
        put(TURNS, i, 0, f'=IF(OR(DraftPlace=0,{i + 1}>DraftRounds),"",{i}*DraftTeams+{"DraftPlace" if i % 2 == 0 else "DraftTeams+1-DraftPlace"})', "")
    head(CHOICES, "rankings")
    for i, text in enumerate(RANKINGS):
        put(CHOICES, i, 0, text)
    name("DraftRankList", CHOICES)

    _players(put, head)
    _typed(page, put, head)
    _ranking(put, head)
    _mine(put, head)
    _outside(put, head)
    _red(put, head)
    for text, c in (("DraftRow", ROW), ("DraftScore", SCORE), ("DraftLeft", LEFT), ("DraftFree", FREE), ("DraftTeamNo", TEAM_NO), ("DraftPos", POS), ("DraftShare", SHARE), ("DraftMates", MATES)):
        name(text, RANKED, c)
    name("DraftTeamMine", CLUBS), name("DraftTeamGone", CLUBS, 1)
    name("DraftMineRow", MY), name("DraftHave", HAVE), name("DraftPlaces", PLACES)
    # For the list in the yellow cells of My picks
    page.book.wb.define_name("DraftNames", f"={RANKED.at(0, NAME)}:INDEX({RANKED.down(NAME)},MAX(1,{RANKED.at(POOL - 1, COUNT_NAMES)}))")
    page.ws.set_column(0, ADVICE.col, 9)
    page.ws.hide()


def _settings(page: Page) -> None:
    turns, listed = TURNS.down(), RANKED.at(POOL - 1, COUNT1)
    columns = next(q.columns for q in page.book.queries if q.name == "PlayerSeasons")
    regular = 'TeamSeasons[season],DraftSeason,TeamSeasons[season_type],"REG"'
    for r, (name, formula, shown) in enumerate((
        ("DraftReady", "=FanSeason>0", False),
        # Before the first game of a new season the tables of players still hold the finished one, and only Schedule the new one. That is
        # this season then: without games, so that the finished one counts, whichever season is picked
        ("DraftThis", "=MAX(Schedule[season],FanSeason)", 0),
        ("DraftEnough", f'=COUNTIFS(PlayerSeasons[season],DraftThis,PlayerSeasons[season_type],"REG",PlayerSeasons[is_total],1,PlayerSeasons[games],">={ENOUGH[1]}")>={ENOUGH[0]}', False),
        ("DraftColumn", "=IFERROR(MATCH(ScoringKey,PlayerSeasons[#Headers],0),1)", columns.index(f"fp_{page.book.scoring[0]}_pg") + 1),
        ("DraftChoice", "=IFERROR(MATCH(DraftRankPick,DraftRankList,0),1)", 1),
        ("DraftKind", "=DraftChoice+IF(AND(NOT(DraftEnough),OR(DraftChoice=1,DraftChoice=4)),1,0)", 2),
        ("DraftSeason", "=IF(DraftReady,DraftThis-IF(OR(NOT(DraftEnough),DraftKind=2,DraftKind=5),1,0),0)", 0),
        ("DraftNote", '=IF(AND(DraftReady,DraftKind<>DraftChoice),"This season has too few games yet: ranked by last season.","")', ""),
        ("DraftOver", '=COUNTIFS(Schedule[season],DraftSeason,Schedule[season_type],"REG",Schedule[final],0)=0', True),     # the season used
        ("DraftGames", f'=IF(DraftReady,_xlfn.MAXIFS(TeamSeasons[games],{regular},TeamSeasons[team],"<>LEAGUE"),0)', 0),
        ("DraftMin", f"=IF(ISNUMBER(DraftMinPick),IF(DraftMinPick>=0,DraftMinPick,{LEAST}),{LEAST})", LEAST),
        ("DraftLong", '=IF(DraftLongPick="No",0,1)', 1),
        ("DraftMost", _whole("DraftMostPick", 1, MINE, MOST), MOST),
        ("DraftTeams", _whole("DraftTeamsPick", 2, 20, TEAMS_IN), TEAMS_IN),
        ("DraftRounds", _whole("DraftRoundsPick", 1, MINE, ROUNDS), ROUNDS),
        ("DraftPlace", _whole("DraftPlacePick", 1, "DraftTeams", 0), 0),                                # 0: not known
        ("DraftPosition", '=IFERROR(MATCH(DraftPositionPick,{"G","F","C"},0),0)', 0),
        ("DraftCount", f"=COUNT({PLAYER.down(KEY)})", 0),
        ("DraftKnown", f"=MAX({UNIT},IFERROR(LARGE({PLAYER.down(EXPECTED)},{KNOWN}),0))", UNIT),        # the last of the best 200
        # The names entered, a player entered twice once; all, and those under My picks
        ("DraftEntered", f'=SUMPRODUCT(({TYPED.down(TEXT)}<>"")*(1-{TYPED.down(AGAIN)}))', 0),
        ("DraftMyNames", f'=SUMPRODUCT(({TYPED.at(0, TEXT, MINE - 1, TEXT)}<>"")*(1-{TYPED.at(0, AGAIN, MINE - 1, AGAIN)}))', 0),
        ("DraftRed", f'=COUNTIF({TYPED.down(PROBLEM)},">0")', 0),
        ("DraftBelow", f'=IFERROR(SUMPRODUCT(1-EXACT(UPPER({BELOW}),LOWER({BELOW})))-SUMPRODUCT(COUNTIF({BELOW},Teams[team]))-SUMPRODUCT(COUNTIF({BELOW},{_any(*OTHER_TEAMS, *SPOTS)})),0)', 0),
        ("DraftLast", f'=MAX(0,SUMPRODUCT(MAX(({TYPED.at(MINE, TEXT, MINE + TAKEN - 1, TEXT)}<>"")*ROW({TYPED.at(MINE, TEXT, MINE + TAKEN - 1, TEXT)})))-{TYPED.row})', 0),
        # The draft: the next pick, my turn after that one, how many choose before it, and the turns I have had
        ("DraftNext", "=DraftEntered+1", 1),
        ("DraftTotal", "=DraftTeams*DraftRounds", TEAMS_IN * ROUNDS),
        ("DraftMyTurn", f"=AND(DraftReady,COUNTIF({turns},DraftNext)>0)", False),
        ("DraftAfter", f'=IFERROR(SMALL({turns},COUNTIF({turns},"<="&DraftNext)+1),0)', 0),
        ("DraftBefore", "=IF(DraftAfter=0,0,DraftAfter-DraftNext-IF(DraftMyTurn,1,0))", 0),
        ("DraftHad", f'=COUNTIF({turns},"<"&DraftNext)', 0),
        ("DraftMissing", "=AND(DraftPlace>0,DraftMyNames<>DraftHad,NOT(AND(DraftMyTurn,DraftMyNames=DraftHad+1)))", False),
        ("DraftLine", f"=IF(DraftAfter=0,0,IF(DraftAfter-DraftNext>{ROWS},0,DraftAfter-DraftNext))", 0),
        ("DraftBest", '=IF(Draft!{0}=0,"",INDEX(DraftScore,Draft!{0}))'.format(xl_rowcol_to_cell(TOP, FIRST1, True, True)), ""),
        ("DraftLeast", f"=IF({listed}=0,0,{_ranked.format(f'INDEX(DraftScore,INDEX(Draft!{xl_range_abs(TOP, FIRST1, TOP + ROWS - 1, FIRST1)},MIN({ROWS},{listed})))')})", 0),      # of the last one in list 1
    )):
        page.write(SETTINGS.row + r, 0, name)
        page.write(SETTINGS.row + r, 1, (formula.replace("DraftCalc!", ""), shown))
        page.name(name, SETTINGS.row + r, 1)


def _players(put, head) -> None:
    """Every player of FantasyPlayers, in the order of that table."""
    head(PLAYER, "games now", "before", "FPTS now", "before", "name", "first", "all others", "last", "Jr.", "expected", "weight", "games", "share", "FPTS", "sort by", "hidden",
         "not ranked", "gone", "not shown", "fits the red name", "on a team")
    blanks = " " * 40
    for i in range(POOL):
        n = str(i + 1)
        now, before, fp_now, fp_before, name, first, _, _, _, expected, _, games, share, fpts, key, hidden, outside, gone, *_ = (PLAYER.at(i, c) for c in range(PLAYER.cols))
        team, position, mix = (LEAGUE.at(i, c) for c in (P_TEAM, P_POS, P_SCORE))
        for c, column, season in ((G_NOW, "PlayerSeasons[games]", "DraftThis"), (G_BEFORE, "PlayerSeasons[games]", "DraftThis-1"),
                                  (FP_NOW, "INDEX(PlayerSeasons[#Data],0,DraftColumn)", "DraftThis"), (FP_BEFORE, "INDEX(PlayerSeasons[#Data],0,DraftColumn)", "DraftThis-1")):
            put(PLAYER, i, c, f'=IFERROR(SUMIFS({column},PlayerSeasons[player_id],{_of("player_id", n)},PlayerSeasons[season],{season},PlayerSeasons[season_type],"REG",PlayerSeasons[is_total],1),0)')
        # The parts of the name, without its Jr. or II
        full = f"INDEX(NameKeys,{n})"
        put(PLAYER, i, P_NAME, f'=IF({full}="|","",TRIM(LEFT({full},FIND("+",{full}&"+")-1)))', "")
        put(PLAYER, i, P_FIRST, f'=LEFT({name},FIND(" ",{name}&" ")-1)', "")
        put(PLAYER, i, P_REST, f"=MID({name},LEN({first})+2,99)", "")
        put(PLAYER, i, P_LAST, f'=TRIM(RIGHT(SUBSTITUTE({name}," ","{blanks}"),{len(blanks)}))', "")
        put(PLAYER, i, P_SUFFIX, f'=TRIM(MID({full},FIND("+",{full}&"+"),9))', "")
        put(PLAYER, i, EXPECTED, f"=IF(ISNUMBER({mix}),{_ranked.format(mix)},0)+{POOL - i}", POOL - i)
        # One of the best 200: 1E15 and the place in the billions. The others: 1E6 and the place. So a sum of up to 700 tells both
        # numbers of players, and the place where the number is 1
        put(PLAYER, i, WEIGHT, f"=IF({expected}>=DraftKnown,1E15+{n}E9,1E6+{n})", 1e6 + i + 1)
        # The season used
        put(PLAYER, i, P_GAMES, f"=IF(DraftSeason=DraftThis,{now},{before})")
        put(PLAYER, i, P_SHARE, f'=IF(DraftOver,IF(DraftGames=0,"",MIN(1,{games}/DraftGames)),IF({team}>{TEAMS},"",IF(INDEX({CLUBS.down(2)},{team})=0,"",MIN(1,{games}/INDEX({CLUBS.down(2)},{team})))))', "")
        put(PLAYER, i, FPTS, f'=IF(DraftKind=3,{mix},IF({games}=0,"",IF(DraftKind<3,ROUND(IF(DraftSeason=DraftThis,{fp_now},{fp_before}),6),'
                             f'IF({share}="","",ROUND(IF(DraftSeason=DraftThis,{fp_now},{fp_before})*{share},6)))))', "")
        put(PLAYER, i, KEY, f'=IF(AND({team}<={TEAMS},ISNUMBER({fpts}),{games}>=DraftMin),{_ranked.format(f"N({fpts})")}+{POOL - i},"")', "")
        put(PLAYER, i, HIDDEN, f'=IFERROR(IF(N({_of("missed", n)})>={OUT},DraftLong,0),0)')
        put(PLAYER, i, OUTSIDE, f'=IF(AND({team}<={TEAMS},{expected}>{UNIT},OR({key}="",{hidden}=1)),{expected},"")', "")
        put(PLAYER, i, LISTED, f'=IF({team}<={TEAMS},{expected},"")', "")
        # From here on with each name typed. 2: mine, 1: taken by others
        put(PLAYER, i, GONE, f"=IF(COUNTIF({TYPED.at(0, AT, MINE - 1, AT)},{n})>0,2,IF(COUNTIF({TYPED.at(MINE, AT, MINE + TAKEN - 1, AT)},{n})>0,1,0))")
        cell, start, family, word, suffix = (ADVICE.at(a, 0) for a in range(A_SUFFIX + 1))
        fits = f"AND(LEFT({first},LEN({start}))={start},OR({PLAYER.at(i, P_REST)}={family},{PLAYER.at(i, P_LAST)}={family}))"
        put(PLAYER, i, FITS, f'=IF({cell}=0,0,IF(AND(IF({word}="",{fits},ISNUMBER(FIND(" "&{word}&" "," "&{name}&" "))),OR({suffix}="",{PLAYER.at(i, P_SUFFIX)}={suffix})),{expected},0))')
        put(PLAYER, i, SHOWN, f'=IF({outside}="","",IF(AND({gone}=0,{outside}>=DraftLeast,OR(DraftPosition=0,DraftPosition={position})),{outside},""))', "")


def _typed(page: Page, put, head) -> None:
    """Whom each yellow cell means. Its own cells on Lists are named one by one: a range of them would need all names typed.
    A number, a team or a position alone, as pasted tables hold them, is no name: the cell counts as empty."""
    head(TYPED, "typed", "key", "place", "without Jr.", "first word", "the others", "Jr.", "fits as last name", "with a start", "as a word", "whom it means", "problem", "again", "in the cell")
    name, first, rest, last, suffixes, weight = (PLAYER.down(c) for c in (P_NAME, P_FIRST, P_REST, P_LAST, P_SUFFIX, WEIGHT))
    for i, (area, n) in enumerate(YELLOW):
        kind, place = ("DraftMine", i) if i < MINE else ("DraftGone", i - MINE)
        text, at = (f"Lists!{xl_rowcol_to_cell(row + place, col, True, True)}" for row, col, *_ in (page.book.areas[kind + end] for end in ("Text", "At")))
        _, key, named, whole, word, others, suffix, as_last, as_start, as_word, found, _, _, seen = (TYPED.at(i, c) for c in range(TYPED.cols))
        put(TYPED, i, SEEN, f'=IFERROR(IF(ISNUMBER(INDEX({area},{n})),"",TRIM(SUBSTITUTE(INDEX({area},{n})&"",_xlfn.UNICHAR(160)," "))),"?")', "")
        spots = f'"/"&SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(UPPER({seen})," ",""),",","/"),"/","//")&"/"'
        for spot in SPOTS:
            spots = f'SUBSTITUTE({spots},"/{spot}/","")'
        digits = f"SUMPRODUCT(--ISNUMBER(FIND({_any(*'0123456789')},{seen})))"
        teams = f"SUMPRODUCT(--(Teams[team]={seen}))+SUMPRODUCT(--({_any(*OTHER_TEAMS)}={seen}))"
        put(TYPED, i, RAW, f'=IF({seen}="","",IF(IF(EXACT(UPPER({seen}),LOWER({seen})),{digits},IF(SUBSTITUTE({spots},"/","")="",1,{teams}))>0,"",{seen}))', "")
        put(TYPED, i, TEXT, f'=IFERROR({text}&"","#")', "")
        put(TYPED, i, NAMED, f"=IFERROR(N({at}),0)")
        words = f'MID({key},1+(LEFT({key},1)="+"),150)'      # "Iv" for Ivan: the key of IV starts with +
        put(TYPED, i, WHOLE, f'=IF({named}<>0,"",LEFT({words},FIND("+",{words}&"+")-1))', "")
        put(TYPED, i, FIRST, f'=LEFT({whole},FIND(" ",{whole}&" ")-1)', "")
        put(TYPED, i, REST, f"=MID({whole},LEN({word})+2,150)", "")
        put(TYPED, i, SUFFIX, f'=IF({whole}="","",MID({words},LEN({whole})+1,150))', "")
        same = f'(({suffix}="")+({suffixes}={suffix})>0)*{weight}'
        put(TYPED, i, FIT_LAST, f'=IF({whole}="",0,SUMPRODUCT((({rest}={whole})+({last}={whole})>0)*{same}))')
        put(TYPED, i, FIT_START, f'=IF(OR({others}="",{as_last}>0),0,SUMPRODUCT((LEFT({first},LEN({word}))={word})*(({rest}={others})+({last}={others})>0)*{same}))')
        put(TYPED, i, FIT_WORD, f'=IF(OR({whole}="",{as_last}+{as_start}>0),0,SUMPRODUCT(ISNUMBER(FIND(" "&{whole}&" "," "&{name}&" "))*{same}))')
        fits = f"SUM({TYPED.at(i, FIT_LAST, i, FIT_WORD)})"
        put(TYPED, i, AT, f"=IF({named}<>0,{named},IF({fits}=0,0,IF(INT({fits}/1E15)=1,MOD(INT({fits}/1E9),1E6),IF(INT({fits}/1E6)=1,MOD({fits},1E6),-2))))")
        put(TYPED, i, PROBLEM, f'=IF({key}="",0,IF({found}=0,{UNKNOWN},IF({found}=-2,{UNCLEAR},IF({found}<0,{SEVERAL},IF(COUNTIF({TYPED.down(AT)},{found})>1,{TWICE},0)))))')
        put(TYPED, i, AGAIN, f"=IF({found}>0,IF(MATCH({found},{TYPED.down(AT)},0)<{i + 1},1,0),0)")


def _ranking(put, head) -> None:
    """The ranked players, the best first. Counting the players left down to each row lets a list find its next player with a
    few steps. For the list in the yellow cells the same with everybody on a team, by the expected score."""
    head(RANKED, "row", "FPTS", "left", "free", "team", "position", "share", "mine on it", "names so far", "in list 1", "in list 2", "for the list", "by expected FPTS")
    for i in range(POOL):
        row, _, left, free, team, position, _, mates, *_ = (RANKED.at(i, c) for c in range(RANKED.cols))
        n = str(i + 1)
        put(RANKED, i, ROW, f"=IF({n}>DraftCount,0,{_nth(KEY, n)})")
        put(RANKED, i, SCORE, f'=IF({row}=0,"",INDEX({PLAYER.down(FPTS)},{row}))', "")
        put(RANKED, i, TEAM_NO, f"=IF({row}=0,0,INDEX({LEAGUE.down(P_TEAM)},{row}))")
        put(RANKED, i, POS, f"=IF({row}=0,0,INDEX({LEAGUE.down(P_POS)},{row}))")
        put(RANKED, i, SHARE, f'=IF({row}=0,"",INDEX({PLAYER.down(P_SHARE)},{row}))', "")
        put(RANKED, i, LEFT, f"=IF({row}=0,0,IF(INDEX({PLAYER.down(GONE)},{row})+INDEX({PLAYER.down(HIDDEN)},{row})=0,1,0))")
        put(RANKED, i, MATES, f"=IF({team}=0,0,INDEX({CLUBS.down()},{team}))")
        put(RANKED, i, FREE, f"=IF({mates}<DraftMost,{left},0)")
        fits = f"IF(OR(DraftPosition=0,DraftPosition={position}),{{}},0)"
        listed = RANKED.at(i, ORDER)
        for c, more in ((COUNT_NAMES, f"IF({listed}=0,0,IF(INDEX({PLAYER.down(GONE)},{listed})=0,1,0))"), (COUNT1, fits.format(left)), (COUNT2, fits.format(free))):
            put(RANKED, i, c, f"={more}" if i == 0 else f"={RANKED.at(i - 1, c)}+{more}")
        put(RANKED, i, ORDER, f"=IFERROR({_nth(LISTED, n)},0)")
        put(RANKED, i, NAME, f'=IF({n}>{RANKED.at(POOL - 1, COUNT_NAMES)},"",{_of("player", f"INDEX({RANKED.down(ORDER)},{_place(n, COUNT_NAMES)})")})', "")


def _place(n: str, count: int) -> str:
    """Formula: the row of RANKED with the n-th player that this column counts."""
    return f"IFERROR(MATCH({n}-0.5,{RANKED.down(count)},1),0)+1"


def _mine(put, head) -> None:
    head(CLUBS, "mine", "of others", "games")
    for t in range(TEAMS):
        put(CLUBS, t, 0, f"=COUNTIF({MY.down(1)},{t + 1})")
        put(CLUBS, t, 1, f"=COUNTIFS({PLAYER.down(GONE)},1,{LEAGUE.down(P_TEAM)},{t + 1})")
        put(CLUBS, t, 2, f'=IFERROR(SUMIFS(TeamSeasons[games],TeamSeasons[season],DraftSeason,TeamSeasons[season_type],"REG",TeamSeasons[team_id],INDEX(Teams[team_id],{t + 1})),0)')
    head(MY, "my players", "team", "position", "FPTS", "share")
    for i in range(MINE):
        found, row = TYPED.at(i, AT), MY.at(i, 0)
        put(MY, i, 0, f"=IF(AND({found}>0,{found}<={POOL},{TYPED.at(i, AGAIN)}=0),{found},0)")
        put(MY, i, 1, f"=IF({row}=0,0,INDEX({LEAGUE.down(P_TEAM)},{row}))")
        put(MY, i, 2, f"=IF({row}=0,0,INDEX({LEAGUE.down(P_POS)},{row}))")
        put(MY, i, 3, f'=IF({row}=0,"",INDEX({PLAYER.down(FPTS)},{row}))', "")
        put(MY, i, 4, f'=IF({row}=0,"",IF(INDEX({PLAYER.down(P_GAMES)},{row})=0,"",INDEX({PLAYER.down(P_SHARE)},{row})))', "")
    head(HAVE, "have")
    for p in range(3):
        put(HAVE, p, 0, f"=COUNTIF({MY.down(2)},{p + 1})")
    head(PLACES, "places")
    for s, (_, number) in enumerate(SLOTS):
        put(PLACES, s, 0, f"=IF(ISNUMBER({IN_SLOT.at(s)}),MAX(0,INT({IN_SLOT.at(s)})),0)", number)


def _outside(put, head) -> None:
    """The best players who are in no list, though they would score enough."""
    head(NOT_SHOWN, "not shown", "short name")
    for i in range(NOT_SHOWN.rows):
        row, name = NOT_SHOWN.at(i, 0), _of("player", NOT_SHOWN.at(i, 0))
        put(NOT_SHOWN, i, 0, f"=IF(COUNT({PLAYER.down(SHOWN)})<{i + 1},0,{_nth(SHOWN, i + 1)})")
        put(NOT_SHOWN, i, 1, f'=IF({row}=0,"",IFERROR(LEFT({name},1)&MID({name},FIND(" ",{name}),99),{name}))', "")


def _red(put, head) -> None:
    """What is wrong with the first two red cells. One name that fits several players gets advice."""
    head(REDS, "cell", "problem", "typed", "players", "text")
    problem, again = TYPED.down(PROBLEM), TYPED.down(AGAIN)

    def of(c: int, cell: str) -> str:
        return f"INDEX({TYPED.down(c)},{cell})"
    cell, start, family, word, suffix, best, second, *letters, enough = (ADVICE.at(a, 0) for a in range(ADVICE.rows))
    first, rest, last, suffixes, expected, fits = (PLAYER.down(c) for c in (P_FIRST, P_REST, P_LAST, P_SUFFIX, EXPECTED, FITS))
    one, two = (_of("player", f"MATCH({x},{expected},0)") for x in (best, second))
    advice = (f'IF({word}<>"","add the last name","add the start of the first name"&IF({enough}=0,"",", as in "&LEFT({one},{enough})&MID({one},FIND(" ",{one}&" "),99)))')
    for i in range(REDS.rows):
        red, why, typed, players, _ = (REDS.at(i, c) for c in range(REDS.cols))
        after = f"*(ROW({problem})>{REDS.at(0, CELL)}+{TYPED.row})" if i else ""
        put(REDS, i, CELL, f"=IFERROR(MATCH(1,INDEX(({problem}>0)*({again}=0){after},0),0),0)")
        put(REDS, i, WHY, f"=IF({red}=0,0,{of(PROBLEM, red)})")
        put(REDS, i, TYPED_TEXT, f'=IF({red}=0,"",""""&LEFT({of(RAW, red)},24)&IF(LEN({of(RAW, red)})>24,"...","")&"""")', "")
        total = f"({of(FIT_LAST, red)}+{of(FIT_START, red)}+{of(FIT_WORD, red)})"      # see WEIGHT
        put(REDS, i, PLAYERS, f"=IF({why}={UNCLEAR},INT({total}/1E15)+INT(MOD({total},1E9)/1E6),0)")
        who = f'{one}&IF({players}=2," and "&{two},", "&{two}&" and "&{players}-2&" more")&": "&{advice}'
        if i:                                   # in short when the first one has the advice
            who = f'IF({REDS.at(0, WHY)}={UNCLEAR},{players}&" players",{who})'
        put(REDS, i, RED_TEXT, f'=IF({why}=0,"",IF({why}={UNKNOWN},{typed}&" is not a player",IF({why}={UNCLEAR},{typed}&" fits "&{who},'
                               f'IF({why}={SEVERAL},{typed}&" holds more than one name: type one in each cell",{_player("player", of(AT, red))}&" is entered twice"))))', "")
    head(ADVICE, "the name that fits several")
    put(ADVICE, A_CELL, 0, f"=IF({REDS.at(0, WHY)}={UNCLEAR},{REDS.at(0, CELL)},IF({REDS.at(1, WHY)}={UNCLEAR},{REDS.at(1, CELL)},0))")
    for a, formula in ((A_START, f'IF({of(FIT_START, cell)}>0,{of(FIRST, cell)},"")'), (A_LAST, f'IF({of(FIT_START, cell)}>0,{of(REST, cell)},{of(WHOLE, cell)})'),
                       (A_WORD, f'IF({of(FIT_WORD, cell)}>0,{of(WHOLE, cell)},"")'), (A_SUFFIX, of(SUFFIX, cell))):
        put(ADVICE, a, 0, f'=IF({cell}=0,"",{formula})', "")
    for a, n in ((BEST, 1), (SECOND, 2)):
        put(ADVICE, a, 0, f"=LARGE({fits},{n})")
    for n in range(1, len(letters) + 1):        # how many players the last name fits with so many letters of the first name
        put(ADVICE, LETTERS + n - 1, 0, f'=IF(OR({cell}=0,{word}<>""),0,SUMPRODUCT((LEFT({first},{n})=LEFT(INDEX({first},MATCH({best},{expected},0)),{n}))*(({rest}={family})+({last}={family})>0)*(({suffix}="")+({suffixes}={suffix})>0)))')
    put(ADVICE, ENOUGH_LETTERS, 0, f"=IFERROR(MATCH(1,{letters[0]}:{letters[-1].split('!')[1]},0),0)")


def _player(column: str, place: str) -> str:
    """Formula: the name or another column of a place of names.py, which counts on in Players. That table has the names only."""
    others = f"INDEX(Players[player],{place}-{POOL})" if column == "player" else '""'
    return f"IF({place}<={POOL},{_of(column, place)},{others})"


def write(page: Page) -> None:
    ws = page.ws
    page.title("Draft", LAST, through=True)
    for c, width in enumerate(WIDTHS):
        ws.set_column(c, c, width)
    ws.set_column(ROW_NO, WHITE, None, None, {"hidden": True})
    ws.freeze_panes(TOP, 0)
    ws.set_zoom(80)                             # so that a full HD screen shows every column, also at 125%
    _picks(page)
    _lines(page)
    _names(page)
    _team(page)
    _lists(page)
    _marks(page)
    ws.print_area(0, 0, TEAM_BAR + 15, LAST)


def _picks(page: Page) -> None:
    for col, last, label, name, value, how, message in (
            (WHO, MY_FP, "Rank by", "DraftRankPick", RANKINGS[0], {"source": "=DraftRankList"}, "Pick a ranking from the list."),
            (OTHERS, None, "Position", "DraftPositionPick", "All", {"source": ["All", "G", "F", "C"]}, "Pick All, G, F or C."),
            (OTHERS + 1, None, "Teams in league", "DraftTeamsPick", TEAMS_IN, {"least": 2, "most": 20}, "Type a number from 2 to 20."),
            (OTHERS + 2, None, "Your draft slot", "DraftPlacePick", "", {"least": 1, "most": 20}, "Type your place in the first round, or clear the cell."),
            (OTHERS + 3, None, "Rounds", "DraftRoundsPick", ROUNDS, {"least": 1, "most": MINE}, f"Type a number from 1 to {MINE}."),
            (LIST1 + 1, None, "Smallest number of games", "DraftMinPick", LEAST, {}, "Type a number of games, such as 10 or 0."),
            (LIST1 + 3, LIST1 + 4, f"Hide when {OUT}+ missed in a row", "DraftLongPick", "Yes", {"source": ["Yes", "No"]}, "Pick Yes or No."),
            (LIST2 + 1, None, "Most players from one NBA team", "DraftMostPick", MOST, {"least": 1, "most": MINE}, f"Type a number from 1 to {MINE}.")):
        page.write(2, col, label, page.fmt(bold=True))
        page.pick(name, 3, col, value, message=message, last=last, **how)
    # Excel selects the yellow cells
    link = page.fmt(font_color=BLUE, underline=1, font_size=9)
    page.link(TOP - 3, WHO, (TOP, WHO, TOP + MINE - 1, WHO), link, "Clear my picks: click, press Delete", "Selects your picks", MY_FP)
    page.link(3, OTHERS + 4, (TOP, OTHERS, TOP + ROWS - 1, OTHERS + TAKEN // ROWS - 1), link, "Clear taken: click, press Delete", "Selects the names taken by others", LIST1)


def _lines(page: Page) -> None:
    """What stands above the tables: problems, whose turn it is, which names are red, and the best ones left."""
    others = 'IF(DraftBefore=1,"1 other chooses",DraftBefore&" others choose")'
    problems = "&".join((                       # each one with two spaces behind it
        unknown("DraftRankPick", "DraftRankList", RANKINGS[0], f"Rank by: not in the list. {RANKINGS[0]} is used."),
        unknown("DraftPositionPick", '{"G","F","C"}', "All", "Position not in the list. All are shown."),
        *(f'IF(AND(TRIM({pick})<>"",{pick}<>{used}),"{label}: type a {what}. {other} is used.  ","")' for pick, used, label, what, other in (
            ("DraftTeamsPick", "DraftTeams", "Teams in league", "number from 2 to 20", TEAMS_IN), ("DraftRoundsPick", "DraftRounds", "Rounds", f"number from 1 to {MINE}", ROUNDS),
            ("DraftMinPick", "DraftMin", "Smallest number of games", "number such as 10 or 0", LEAST), ("DraftMostPick", "DraftMost", "Most players from one NBA team", f"number from 1 to {MINE}", MOST))),
        'IF(AND(TRIM(DraftPlacePick)<>"",DraftPlace=0),"Your draft slot: type a number from 1 to "&DraftTeams&", or clear the cell.  ","")',
        f'IF(OR(DraftLongPick="",DraftLongPick="Yes",DraftLongPick="No"),"","Hide when {OUT}+ missed in a row: pick Yes or No. Yes is used.  ")',
        f'IF(DraftTotal-DraftRounds>{TAKEN},"The other teams choose "&DraftTotal-DraftRounds&" players, but there is room for {TAKEN} names.  ","")',
        'IF(DraftBelow=0,"",IF(DraftBelow=1,"1 name stands below the yellow cells. It doesn\'t count there: copy it to the next column, then delete it here.  ",'
        'DraftBelow&" names stand below the yellow cells. They don\'t count there: copy them to the next column, then delete them here.  "))', "DraftNote"))
    page.write(1, NUMBER, (f'=IF(NOT(DraftReady),"{NO_DATA}",{problems})', NO_DATA), page.fmt(bold=True, font_color=WARNING))

    # Whose turn it is
    page.write(4, WHO, (
        '=IF(NOT(DraftReady),"",IF(DraftEntered>=DraftTotal,"All "&DraftTotal&" players are picked. The draft is over.",'
        'IF(DraftEntered=0,"Type the names as they are drafted. "&IF(DraftMyTurn,"This is pick 1: ",""),IF(DraftEntered=1,"1 name",DraftEntered&" names")&" entered, so this is pick "&DraftNext&IF(DraftMyTurn,": ",".  "))'
        '&IF(DraftPlace=0,"Type your draft slot, and this line counts down to your turn.",'
        f'IF(DraftMyTurn,"YOUR TURN"&IF(DraftAfter=0,", your last one.",IF(DraftBefore=0,".  Then you choose again.",".  Then "&{others}&" before you do again.")),'
        f'IF(DraftAfter=0,"You have no more picks.",{others}&" before your turn.")))))', ""), page.fmt(bold=True))
    page.rule((4, WHO, 4, WHO), "=DraftMyTurn", font_color=WARNING)

    # The names
    texts = REDS.down(RED_TEXT).split("!")[1]
    first, second = (f"INDEX(DraftCalc!{texts},{i})" for i in (1, 2))
    page.write(5, WHO, (f'=IF(NOT(DraftReady),"",IF(DraftEntered=0,"Pasting from a web page: use Ctrl+Shift+V (Excel 2019: right-click > Match Destination Formatting), so that the red marks stay.",IF(DraftRed=0,IF(DraftEntered=1,"1 name found.","All "&DraftEntered&" names found."),'
                        f'DraftRed&IF(DraftRed=1," name is"," names are")&" red: "&{first}&IF({second}="","","; "&{second})&".")))', ""), page.fmt(font_color=NOTE))
    page.rule((5, WHO, 5, WHO), "=DraftRed>0", font_color=WARNING, bold=True)
    page.rule((5, WHO, 5, WHO), "=AND(DraftRed=0,DraftEntered>0)", font_color=GOOD[1], bold=True)
    place, why, typed = (f"INDEX({TYPED.down(c)},DraftLast)" for c in (AT, PROBLEM, RAW))
    team = _player("team", place)
    last = (f'IF({place}>0,{_player("player", place)}&IF({team}="",", no NBA team",", "&{team}),""""&LEFT({typed},40)&""""&IF({why}={UNKNOWN}," is not a player",IF({why}={UNCLEAR}," fits several players"," holds more than one name")))')
    page.write(6, OTHERS, (
        '=IF(NOT(DraftReady),"",IF(DraftMissing,"You had "&DraftHad&IF(DraftHad=1," turn"," turns")&" by now, but "&DraftMyNames&IF(DraftMyNames=1," name is"," names are")&" under My picks. Is a name missing, or in the wrong place?",'
        f'IF(DraftLast=0,"A cell turns red when a name is unknown, entered twice or fits two players.","Last one: "&{last})))', ""), page.fmt(font_color=NOTE, italic=True, font_size=10))
    page.rule((6, OTHERS, 6, OTHERS), "=DraftMissing", font_color=WARNING, bold=True)

    # The best ones left
    one, two = (xl_rowcol_to_cell(TOP, c, True, True) for c in (FIRST1, FIRST2))

    def who(n: str) -> str:
        return _of("player", f"INDEX(DraftRow,{n})")

    def points(n: str) -> str:
        return f'TEXT(INDEX(DraftScore,{n}),"0.0")'
    nobody = "nobody fits the yellow cells."
    page.write(4, LIST1 + 1, (f'=IF(NOT(DraftReady),"","Best left: "&IF({one}=0,"{nobody}",{who(one)}&", "&{points(one)}))', ""), page.fmt(bold=True))
    page.write(4, LIST2 + 1, (f'=IF(NOT(DraftReady),"",IF(DraftMost=1,"Best from a new team: ","Best with fewer than "&DraftMost&" of yours on the team: ")&IF({two}=0,"{nobody}",{who(two)}&", "&{points(two)}'
                              f'&IF({one}={two},"","  ("&TEXT(DraftBest-INDEX(DraftScore,{two}),"0.0")&" less)")))', ""), page.fmt(bold=True, shrink=True), LAST)
    by_position = "&".join(f'"{"   " if p else ""}{letter} "&IFERROR({who(at)}&" "&{points(at)},"–")' for p, (letter, _) in enumerate(POSITIONS)
                           for at in [f"MATCH(1,INDEX(DraftFree*(DraftPos={p + 1}),0),0)"])
    page.write(5, LIST2 + 1, (f'=IF(OR(NOT(DraftReady),DraftCount=0),"","By position:  "&{by_position})', ""), page.fmt(bold=True, font_color=GOOD[1], shrink=True), LAST)
    count, names = f"COUNT({PLAYER.down(SHOWN)})", [NOT_SHOWN.at(i, 1) for i in range(NOT_SHOWN.rows)]
    listed = names[0] + "".join(f'&IF({name}="","",", "&{name})' for name in names[1:])
    page.write(6, LIST1 + 1, (f'=IF({names[0]}="","","Not shown ("&IF(DraftLong=1,"out for {OUT}+ games, or ","")&IF(DraftMin>0,"under "&DraftMin&" games","no games")&"): "&{listed}'
                              f'&IF({count}>{len(names)}," and "&{count}-{len(names)}&" more",""))', ""), page.note)


def _bar(page: Page, row: int, first: int, last: int, text, color: str = NAVY, **more) -> None:
    page.write(row, first, text, page.fmt(bg_color=color, font_color="white", bold=True, align="center", **more), last)


def _heads(page: Page, first: int, texts: list) -> None:
    for c, text in enumerate(texts, start=first):
        page.write(TOP - 1, c, text, page.fmt(bg_color=BLUE, font_color="white", bold=True, align="left" if text == "Player" else "center", valign="vcenter", text_wrap=True))


def _names(page: Page) -> None:
    """The yellow cells for the names, and what is known about my players."""
    _bar(page, TOP - 2, NUMBER, MY_FP, "MY PICKS")
    _bar(page, TOP - 2, OTHERS, OTHERS + TAKEN // ROWS - 1, "TAKEN BY OTHERS:  type or paste, in any order.  The last name is enough if only one player fits.", shrink=True)
    page.ws.set_row(TOP - 1, 31)
    _heads(page, NUMBER, ["No.", "Player", "Pos", "Team", "FPTS"])
    _heads(page, OTHERS, [f"{first} to {first + ROWS - 1}" for first in range(1, TAKEN, ROWS)])
    yellow = {"bg_color": INPUT, "border": 1, "border_color": INPUT_EDGE}

    def typed(row: int, col: int, look) -> None:
        page.write(row, col, page.book.picks.get(f"Draft!{xl_rowcol_to_cell(row, col)}", ""), look)
    # Not for the names taken by others: Excel may complete a text to the first name of the list, and nobody would notice
    page.ws.data_validation(TOP, WHO, TOP + MINE - 1, WHO, {"validate": "list", "source": "=DraftNames", "ignore_blank": True, "show_error": False})
    for i in range(ROWS):
        page.write(TOP + i, ROW_NO, i + 1)
    for i in range(MINE):
        row, place, note = TOP + i, TYPED.at(i, AT), {"bottom": 1, "bottom_color": LINE, "align": "center"}
        page.write(row, WHITE, (f'=IF(OR({i + 1}<=DraftRounds,{TYPED.at(i, SEEN)}<>""),0,{i + 1}-DraftRounds)', max(0, i + 1 - ROUNDS)))
        page.write(row, NUMBER, (f'=IF({xl_rowcol_to_cell(row, WHITE)}=0,{i + 1},"")', i + 1 if i < ROUNDS else ""), page.fmt(align="center", font_color=NOTE))
        typed(row, WHO, page.fmt(**yellow, bold=True))
        for c, column in ((MY_POS, "position"), (MY_TEAM, "team")):
            found = _player(column, place)
            page.write(row, c, (f'=IF({place}<1,"",IF({found}="","–",{found}))', ""), page.fmt(**note))
        points = f"INDEX({PLAYER.down(FPTS)},{place})"
        page.write(row, MY_FP, (f'=IF({place}<1,"",IF({place}>{POOL},"–",IF({points}="","–",{points})))', ""), page.fmt(**note, num_format="0.0"))
        page.write(row, MY_RED, (f"=IF({TYPED.at(i, PROBLEM)}>0,1,0)", 0))
    for i in range(TAKEN):
        typed(TOP + i % ROWS, OTHERS + i // ROWS, page.fmt(**yellow, font_size=9, valign="vcenter"))
        page.write(TOP + i % ROWS, RED + i // ROWS, (f"=IF({TYPED.at(MINE + i, PROBLEM)}>0,1,0)", 0))


def _team(page: Page) -> None:
    """My team so far. A player takes a place at the own position first, then UTIL, then the bench."""
    _bar(page, TEAM_BAR, NUMBER, MY_FP, "MY TEAM SO FAR")
    have, places = ([f"INDEX({name},{i + 1})" for i in range(n)] for name, n in (("DraftHave", 3), ("DraftPlaces", 5)))
    more = "+".join(f"MAX(0,{have[p]}-{places[p]})" for p in range(3)) + f"+COUNTIF({MY.down(2)},4)"
    count, clubs, points, shares = "SUM(DraftTeamMine)", 'COUNTIF(DraftTeamMine,">0")', MY.down(3), MY.down(4)
    for i, (label, value, shown, form) in enumerate((
            ("Guards (PG, SG, G)", f'MIN({have[0]},{places[0]})&" of "&{places[0]}', "0 of 3", None),
            ("Forwards (SF, PF, F)", f'MIN({have[1]},{places[1]})&" of "&{places[1]}', "0 of 3", None),
            ("Centers (C)", f'MIN({have[2]},{places[2]})&" of "&{places[2]}', "0 of 1", None),
            ("Any position (UTIL)", f'MIN({more},{places[3]})&" of "&{places[3]}', "0 of 3", None),
            ("Bench", f'MAX(0,{more}-{places[3]})&" of "&{places[4]}', "0 of 3", None),
            ("Different NBA teams", f'IF({count}=0,"–",{clubs}&" of "&{count}&IF({count}=1," player"," players"))', "–", None),
            (('=IF(DraftKind<4,"FPTS per game, together","FPTS, missed = 0, together")', "FPTS per game, together"), f'IF(COUNT({points})=0,"–",SUM({points}))', "–", "0.0"),
            ("Average share of games", f'IF(COUNT({shares})=0,"–",SUM({shares})/COUNT({shares}))', "–", "0%"))):
        row, look = TEAM_BAR + 1 + i, {"bottom": 1, "bottom_color": LINE, **({"bg_color": BAND} if i % 2 else {})}
        page.write(row, NUMBER, label, page.fmt(**look), MY_POS)
        page.write(row, MY_TEAM, ("=" + value, shown), page.fmt(**look, align="center", bold=True, **({"num_format": form} if form else {})), MY_FP)
    for p in range(3):
        page.mark((TEAM_BAR + 1 + p, MY_TEAM, TEAM_BAR + 1 + p, MY_FP), f"=AND({places[p]}>0,{have[p]}>={places[p]})", True)
    area = (TEAM_BAR + 6, MY_TEAM, TEAM_BAR + 6, MY_FP)
    page.mark(area, f"=AND({count}>0,{clubs}={count})", True)
    page.rule(area, f"={clubs}<{count}", bg_color=AMBER[0], font_color=AMBER[1])
    row, small = TEAM_BAR + 9, page.fmt(font_color=NOTE, italic=True, font_size=10)
    page.write(row, NUMBER, "Orange team: you already have a player from it.", small)
    page.write(row + 1, NUMBER, "Green position: a place you still have to fill.", small)
    page.write(row + 2, NUMBER, ('=IF(DraftLine=0,"","Dashed line: "&IF(DraftBefore=0,"you choose twice in a row.",IF(DraftBefore=1,"1 other chooses",DraftBefore&" others choose")&" before your next turn."))', ""), small)
    for i, text in enumerate(("One position per player, from the NBA data. ESPN may list more: check there.",
                              "After the draft, copy your players from Draft Nights to the Fantasy sheet (Paste Special > Values).")):
        page.write(row + 3 + 2 * i, NUMBER, text, page.fmt(font_color=NOTE, italic=True, font_size=10, text_wrap=True, valign="top"), MY_FP, 1)


def _lists(page: Page) -> None:
    """The two lists of the best players left."""
    _bar(page, TOP - 2, LIST1, LIST1 + 6, "1.  BEST PLAYERS LEFT, ANY TEAM")
    only = "2.  BEST PLAYERS LEFT, ONLY TEAMS YOU DON'T HAVE"
    _bar(page, TOP - 2, LIST2, LAST, (f'=IF(DraftMost=1,"{only}","2.  BEST PLAYERS LEFT, FEWER THAN "&DraftMost&" OF YOURS ON THE TEAM")', only), FRESH)
    heading = '=IF(DraftKind<4,"FPTS per game","FPTS, missed = 0")', "FPTS per game"
    columns = ["Rank", "Player", "Pos", "Team", heading, "Games played", "Missed in a row"]
    _heads(page, LIST1, columns)
    _heads(page, LIST2, [*columns, "Behind the best"])
    for i in range(ROWS):
        for first, at, count in ((LIST1, FIRST1, COUNT1), (LIST2, FIRST2, COUNT2)):
            row = TOP + i
            place = f"${xl_rowcol_to_cell(row, at)}"
            page.write(row, at, (f"=IF({i + 1}>{RANKED.at(POOL - 1, count)},0,{_place(str(i + 1), count)})", 0))
            who = f"INDEX(DraftRow,{place})"
            cells = (("Rank", place, "0"), ("Player", _of("player", who), "General"), ("Pos", f'{_of("position", who)}&""', "General"), ("Team", _of("team", who), "General"),
                     ("FPTS", f"INDEX(DraftScore,{place})", "0.0"), ("Games", f"INDEX(DraftShare,{place})", "0%"), ("Missed", f'IF(N({_of("missed", who)})=0,"–",{_of("missed", who)})', "0"),
                     ("Behind", f'IF({place}=${xl_rowcol_to_cell(TOP, FIRST1, True)},"–",INDEX(DraftScore,{place})-DraftBest)', "0.0"))
            for c, (what, formula, form) in enumerate(cells[:7 if first == LIST1 else 8], start=first):
                look = {**band(i), "align": "left" if what == "Player" else "center", "num_format": form, "bold": what in ("Player", "FPTS"), **({"font_color": NOTE} if what == "Rank" else {})}
                page.write(row, c, (f'=IF({place}=0,"",{formula})', ""), page.fmt(**look))
    page.write(TOP + ROWS, LIST1, "Rank: among all players with enough games, drafted or not.  Games played: the share of the team's games.  Missed in a row: games of the team without the player.", page.note)
    page.write(TOP + ROWS + 1, LIST1, ('="Regular season.  "&ScoringNote', "Regular season.  "), page.note)


def _marks(page: Page) -> None:
    """LibreOffice shows only the first rule that is true, Excel all of them: the dashed line comes last."""
    end = TOP + MINE - 1
    red = {"bg_color": BAD[0], "font_color": BAD[1]}
    page.rule((TOP, WHO, end, WHO), f"={xl_rowcol_to_cell(TOP, MY_RED)}=1", **red)
    page.rule((TOP, OTHERS, TOP + ROWS - 1, OTHERS + TAKEN // ROWS - 1), f"={xl_rowcol_to_cell(TOP, RED)}=1", **red)
    # My picks: rows beyond the last round are white, unless a name stands there
    number, beyond = (f"${xl_rowcol_to_cell(TOP, c)}" for c in (ROW_NO, WHITE))
    white = {f"{side}{what}": value for side in ("left", "right", "bottom") for what, value in (("", 1), ("_color", "#FFFFFF"))}
    page.rule((TOP, WHO, end, WHO), f"={beyond}>1", bg_color="#FFFFFF", border=1, border_color="#FFFFFF")
    page.rule((TOP, WHO, end, WHO), f"={beyond}=1", bg_color="#FFFFFF", **white)
    page.rule((TOP, MY_POS, end, MY_FP), f"={beyond}>0", bottom=1, bottom_color="#FFFFFF")
    for first, at, last in ((LIST1, FIRST1, LIST1 + 6), (LIST2, FIRST2, LAST)):
        area = [(TOP, c, TOP + ROWS - 1, c) for c in range(first, last + 1)]
        place, position = f"${xl_rowcol_to_cell(TOP, at)}", f"INDEX(DraftPos,${xl_rowcol_to_cell(TOP, at)})"
        page.mark(area[2], f"=IF({place}=0,FALSE,IF({position}>3,FALSE,INDEX(DraftHave,{position})<INDEX(DraftPlaces,{position})))", True)
        page.rule(area[3], f"=IF({place}=0,FALSE,INDEX(DraftMates,{place})>0)", bg_color=AMBER[0], font_color=AMBER[1], bold=True)
        share, missed = (xl_rowcol_to_cell(TOP, first + c) for c in (5, 6))
        page.rule(area[5], f"=AND(ISNUMBER({share}),{share}<{SELDOM})", **red)
        page.rule(area[6], f"=AND(ISNUMBER({missed}),{missed}>={LONG})", **red)
        page.rule((TOP, first, TOP + ROWS - 1, last), f"={number}=DraftLine", bottom=3, bottom_color=NAVY)


SHEET = Sheet("Draft", "Your fantasy draft: type who is taken, see whose turn it is and the best players left. The four other Draft sheets take the names from it.", write)
CALCULATIONS = Sheet("DraftCalc", "", calculate, tab=RED_TAB, typed=(
    Typed("DraftMine", [TYPED.at(i, RAW) for i in range(MINE)]), Typed("DraftGone", [TYPED.at(i, RAW) for i in range(MINE, MINE + TAKEN)])))
