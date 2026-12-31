"""Names of players as people type and paste them: whom does a text mean?

A name copied from a web page can hold characters that nobody sees, accents that the data does not have, and a team, a
position or a mark around it. So the sheets compare not only the text itself, but also its key: small letters without
accents, dots and apostrophes, one space between words, and "+" before Jr., II and the like. The same formula makes the key
of a typed text and of every name in the data, so accents in the data would do no harm.

Whom a cell means, in this order:
1. The text is a name of the data. A plain formula finds it, without the keys and the array formulas below. So a name picked
   from the list is found even if a version of Excel calculates one of those in another way: their errors count as no name.
2. The key is the key of a name, or it is once spaces and hyphens are left out ("P. J. Washington", "Karl Anthony Towns").
3. The longest name that stands in the text as whole words. "+jr" belongs to the word before it, so a text about
   LeBron James Jr. does not hold the name LeBron James.
4. A name without its Jr. or II, when only one name fits: "Jimmy Butler" is Jimmy Butler III.
When the text holds another name besides that one, nobody is taken.

To use it on a sheet: name the cells with `typed=(Typed("Player", ["PlayerPick"]),)` in its `Sheet(...)`. The Lists sheet
then has, for each of these cells, the place of the name as PlayerAt, and PlayerText: "=" for a name of the data, else the
key, empty for an empty cell. For more than one cell, use INDEX(PropAt,n). The place counts the names of FantasyPlayers, then
from ACTIVE on those of Players. 0: no name, -1: more than one. `of_player` gives the id or the name of a place, `differs`
tells whether the sheet should show the name.
"""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_right

from xlsxwriter.utility import xl_range_abs, xl_rowcol_to_cell

from .style import FIRST, Column, Page, Typed

ACTIVE, EVERYONE = 700, 1800                # rows with names: FantasyPlayers, then Players
NAME, TEXT = 40, 150                        # characters read of a name in the data, and of a cell. A longer cell is no name
SUFFIXES = ("jr", "sr", "ii", "iii", "iv")

# What a character becomes: a letter, or one of these
OUT, SPACE, VISIBLE, HYPHEN, FOREIGN = "._,-#"    # nothing, a space, a word of its own, "-", and a letter that fits no name
NO_NAME = "|"
SAME = "="                                  # instead of the key of a text that is a name of the data. No key holds it
SPECIAL = {"đ": "d", "ð": "d", "ħ": "h", "ı": "i", "ł": "l", "ŀ": "l", "ŋ": "n", "ø": "o", "ŧ": "t", "ß": "ss", "æ": "ae", "œ": "oe", "þ": "th", "ə": "a"}
APOSTROPHES = ".'`´‘’‛′＇"
# Blocks of characters that are treated alike. The letters of the names, and the marks around them, are in LOOKED_AT.
BLOCKS = {0x0250: FOREIGN, 0x02B0: OUT, 0x0370: FOREIGN, 0x115F: OUT, 0x1161: FOREIGN, 0x180B: OUT, 0x1810: FOREIGN, 0x1AB0: OUT, 0x1B00: FOREIGN,
          0x1DC0: OUT, 0x1F00: FOREIGN, 0x2070: VISIBLE, 0x20D0: OUT, 0x2100: VISIBLE, 0x2800: SPACE, 0x2801: VISIBLE, 0x2C00: FOREIGN, 0x2E00: VISIBLE,
          0x2E80: FOREIGN, 0x3000: SPACE, 0x3001: VISIBLE, 0x3005: FOREIGN, 0x3164: OUT, 0x3165: FOREIGN, 0xD800: SPACE, 0xF900: FOREIGN, 0xFE00: OUT,
          0xFE10: VISIBLE, 0xFE20: OUT, 0xFE30: VISIBLE, 0xFEFF: OUT, 0xFF5F: VISIBLE, 0xFF66: FOREIGN, 0xFFA0: OUT, 0xFFA1: FOREIGN, 0xFFE0: VISIBLE,
          0xFFF9: OUT, 0xFFFC: SPACE, 0xFFFD: FOREIGN, 0xFFFE: OUT, 0x10000: SPACE}
LOOKED_AT = [*range(0x0250), 0x0259, 0x061C, 0x1680, *range(0x1E00, 0x1F00), *range(0x2000, 0x2070), 0x2212, *range(0xFF00, 0xFF5F)]


def _one(code: int) -> str:
    """What the character with this code becomes."""
    c = chr(code)
    kind, letter = unicodedata.category(c), SPECIAL.get(c.lower(), c.lower())
    plain = "".join(SPECIAL.get(x, x) for x in unicodedata.normalize("NFKD", letter) if not unicodedata.combining(x))
    if c in APOSTROPHES:
        return OUT
    if kind[0] == "Z" or c.isspace():
        return SPACE
    if kind == "Pd" or code == 0x2212:
        return HYPHEN
    if kind[0] in "CM":
        return OUT
    if kind[0] != "L":
        return VISIBLE
    return plain if plain.isascii() and plain.isalpha() else FOREIGN


def _table() -> list[tuple[int, str]]:
    """The first code of every run of characters that become the same."""
    found = dict(BLOCKS)
    for code in LOOKED_AT:
        found[code] = _one(code)
        if code + 1 not in found and code + 1 not in LOOKED_AT:         # after a gap the block goes on
            found[code + 1] = next(BLOCKS[b] for b in sorted(BLOCKS, reverse=True) if b <= code + 1)
    runs: list[tuple[int, str]] = []
    for code in sorted(found):
        if not runs or runs[-1][1] != found[code]:
            runs.append((code, found[code]))
    return runs


LETTERS = _table()


def key(text: str) -> str:
    """The key of a text, as the formula below makes it. For the results that the file stores before the first refresh."""
    if len(text) > TEXT:
        return FOREIGN
    codes = [code for code, _ in LETTERS]
    found = "".join(LETTERS[bisect_right(codes, ord(c)) - 1][1] for c in text)
    found = f' {" ".join(found.replace(OUT, "").replace(SPACE, " ").replace(VISIBLE, " , ").split())} '
    for old, new in _glued():
        found = found.replace(old, new)
    return found.strip()


def _glued() -> list[tuple[str, str]]:
    return [*((f" , {s} ", f" {s} ") for s in SUFFIXES), *((f" {s} ", f"+{s} ") for s in SUFFIXES)]


def _nested(text: str, changes) -> str:
    for old, new in changes:
        text = f'SUBSTITUTE({text},"{old}","{new}")'
    return text


def array(formula: str) -> str:
    return f"{{={formula}}}"


# The formulas below have no "=". They work only as array formulas, but for the last two.
def _key_of(text: str, places: str) -> str:
    """LOOKUP finds each character in the table of runs."""
    letters = f'_xlfn.TEXTJOIN("",TRUE,IFERROR(LOOKUP(_xlfn.UNICODE(MID({text},{places},1)),LetterCodes,Letters),"{SPACE}"))'
    words = f'TRIM({_nested(letters, ((OUT, ""), (SPACE, " "), (VISIBLE, " , ")))})'
    return f"""TRIM({_nested(f'" "&{words}&" "', _glued())})"""


def _flat(text: str) -> str:
    """Only the letters of a key."""
    return _nested(text, ((" ", ""), (HYPHEN, ""), ("+", ""), (VISIBLE, "")))


def _held(text: str) -> str:
    """How many names the text holds as whole words, those without their Jr. as well."""
    return f"SUM(--ISNUMBER(FIND(NameKeys,{text})),--ISNUMBER(FIND(ShortKeys,{text})))"


def _nearest(text: str) -> str:
    """The place of the name that fits a key best, 0 for none: a whole name before one without its Jr., then the longest.
    NameRanks holds the length and the place, so that the largest one gives the place."""
    padded = f'" "&{text}&" "'
    best = f"MAX(ISNUMBER(FIND(NameKeys,{padded}))*(1E6+NameRanks),ISNUMBER(FIND(ShortKeys,{padded}))*NameRanks)"
    return f'IF({text}="",0,IFERROR(MATCH({padded},NameKeys,0),IFERROR(MATCH({_flat(text)},FlatKeys,0),MOD(9999-MOD({best},1E4),9999))))'


def _place(text: str, near: str, name: str) -> str:
    """That place, or -1 when the text holds more names than the one found holds itself. `name`: the key of the one found."""
    padded = f'" "&{text}&" "'
    return (f"IF({near}=0,0,IF({padded}={name},{near},IF({_held(padded)}=SUM(--(NameKeys={name})),{near},"
            f"IF({_held(padded)}>{_held(name)},-1,{near}))))")


def of_player(column: str, at: str) -> str:
    """The player_id or the player of a place, empty for nobody."""
    return f'IF(N({at})<1,"",IF({at}<={ACTIVE},INDEX(FantasyPlayers[{column}],{at}),INDEX(Players[{column}],{at}-{ACTIVE})))'


def differs(text: str, at: str) -> str:
    """Whether a cell holds more or other letters than the name found, so that the sheet should show the name."""
    return f'IF(OR(N({at})<1,{text}="{SAME}"),FALSE,IFERROR(" "&{text}&" "<>INDEX(NameKeys,{at}),TRUE))'


def _exact(cell: str) -> str:
    """The place of a text that is a name of the data, 0 for others. MATCH(cell,column,0) would take "Le*" for a name."""
    return (f'=IF({cell}="",0,IFERROR(MATCH(1,INDEX((FantasyPlayers[player]={cell})*(ROW(FantasyPlayers[player])<={ACTIVE + 1}),0),0),'
            f'IFERROR({ACTIVE}+MATCH(1,INDEX(--(Players[player]={cell}),0),0),0)))')


# The keys of the names of the data stand side by side in the first row of the Lists sheet, from this column on, counted from
# 0. Below each other, or with the whole formula in each cell, they would make the file much larger. So the formulas have
# names and find their place themselves. MAX makes one number of COLUMN or ROW, which give a list in an array formula.
KEYS_FROM = 100
_COLUMN = f"MAX(COLUMN())-{KEYS_FROM}"
FORMULAS = {
    "NamePlaces": f"ROW(Lists!$A$1:$A${NAME})",                     # 1, 2, 3, ...
    "TextPlaces": f"ROW(Lists!$A$1:$A${TEXT})",
    # The key with a space on both sides, as a word stands in a text. "|", which no text holds, where there is no name
    "NameKey": "SUBSTITUTE(\" \"&" + _key_of(f'IF({_COLUMN}<={ACTIVE},IFERROR(INDEX(FantasyPlayers[player],{_COLUMN})&"",""),'
                                             f'IFERROR(INDEX(Players[player],{_COLUMN}-{ACTIVE})&"",""))', "NamePlaces") + f'&" ","  ","{NO_NAME}")',
    "ShortKeys": 'LEFT(NameKeys,FIND("+",NameKeys&"+")-1)&" "',     # without Jr. A name that has none ends in two spaces: in no text
    "FlatKeys": _flat("NameKeys"),
    "NameRanks": f"1E4*LEN(NameKeys)+9999+{KEYS_FROM}-COLUMN(NameKeys)",
    # {Head}: the cell in the same row of that column. INDEX(TypedKeys,...) would need all of them: with one name typed, Excel
    # would look for every other one again, and calculate all sheets that show players
    "NearestName": _nearest("{Names typed}"),
    "PlaceOfName": _place("{Names typed}", "{Nearest name}", "{Key of that name}"),
}


def _text(cell: str) -> str:
    """What the sheets get as the text of a cell. Letters without a key are a name that was not found, not an empty cell."""
    typed = "{here:Names typed}"
    return (f'=IF({{here:Place by the text}}>0,"{SAME}",IFERROR(IF({typed}<>"",{typed},IF(EXACT(UPPER({cell}),LOWER({cell})),"","{FOREIGN}")),'
            f'IF(TRIM({cell})="","","{FOREIGN}")))')


def columns(typed: list[Typed]) -> list[Column]:
    """For the Lists sheet: the table of characters, and what each cell with a name means."""
    cells = [(cell, shown) for t in typed for cell, shown in zip(t.cells, t.shown or [""] * len(t.cells))]
    return [
        Column("Codes of characters", [code for code, _ in LETTERS], "LetterCodes"),
        Column("What they become", [letter for _, letter in LETTERS], "Letters"),
        Column("Names typed", [array(f'IF(LEN({c})>{TEXT},"{FOREIGN}",{_key_of(c, "TextPlaces")})') for c, _ in cells], "TypedKeys", [key(s) for _, s in cells]),
        Column("Nearest name", [array("NearestName")] * len(cells), "TypedNearest", 0),
        Column("Key of that name", ['=IF({here:Nearest name}=0,"",INDEX(NameKeys,{here:Nearest name}))'] * len(cells)),
        Column("Place by the key", [array("PlaceOfName")] * len(cells), "TypedPlaces", 0),
        # From here on without array formulas
        Column("Place by the text", [_exact(c) for c, _ in cells], "TypedExact", 0),
        Column("Place of the name", [f'=IF({{here:Place by the text}}>0,{{here:Place by the text}},IF(TRIM({c})="",0,IFERROR(N({{here:Place by the key}}),0)))' for c, _ in cells], shown=0),
        Column("Text or key", [_text(c) for c, _ in cells], shown=[key(s) for _, s in cells]),
    ]


def write(page: Page, typed: list[Typed]) -> None:
    """The keys of the names of the data, and the names of all this."""
    def name(text: str, *cells: int) -> None:
        page.book.wb.define_name(text, f"=Lists!{xl_range_abs(*cells)}")

    for i in range(ACTIVE + EVERYONE):
        page.write(0, KEYS_FROM + i, (array("NameKey"), NO_NAME))
    name("NameKeys", 0, KEYS_FROM, 0, KEYS_FROM + ACTIVE + EVERYONE - 1)
    for text, formula in FORMULAS.items():
        beside = re.sub(r"{(\w[\w ]+)}", lambda m: "Lists!" + xl_rowcol_to_cell(0, page.book.areas[m[1]][1], col_abs=True), formula)
        page.book.wb.define_name(text, f"={beside}")
    for head, end in (("Text or key", "Text"), ("Place of the name", "At")):
        row, col, *_ = page.book.areas[head]
        for t in typed:
            page.book.areas[t.name + end] = row, col, row + len(t.cells) - 1, col
            name(t.name + end, *page.book.areas[t.name + end])
            row += len(t.cells)
