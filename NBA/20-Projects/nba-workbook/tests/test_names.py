"""Names of players, typed or pasted in any way: whom do the sheets understand?

What a text must mean is worked out here from the names themselves and from the Unicode database, not with names.key.
"""

import random
import re
import shutil
import sys
import unicodedata
from itertools import cycle, permutations

import pytest

import fill
from cases import T, history_for, log_for
from nbaworkbook.sheets import data, names
from nbaworkbook.sheets.style import Sheet, Typed

ACTIVE = [p["player"] for p in T["FantasyPlayers"]]
EVERYONE = [p["player"] for p in T["Players"]]
# What nobody sees: zero-width and direction marks, a soft hyphen, signs of a web font, line breaks, tabs and spaces of all kinds
UNSEEN = "\u200b\u200c\u200d\u200e\u200f\u202a\u202c\u2060\u2066\u2069\ufeff\u00ad\u061c\u180e\ufe0f\u034f\u3164"
BETWEEN = "\u00a0\u202f\u2009\u2002\u3000\u2007\u205f\u1680\u2028\u2029\n\t\ue900\uf8ff\ue000 "
NOBODY, UNCLEAR = "", "more than one"


def split_marks(text: str) -> str:
    return unicodedata.normalize("NFD", text)


def accented(name: str) -> str:
    """The name with an accent on every letter that has one."""
    marks = {c: m for c, m in zip("aceginorsuyzACEGINORSUYZ", cycle("\u0301\u030c\u0300\u0306\u0308\u0303\u0302"))}
    found = "".join(unicodedata.normalize("NFC", c + marks.get(c, "")) for c in name)
    return found.replace("'", "\u2019").replace("d", "\u0111")


def every_name() -> list[tuple[str, str]]:
    """Each name of today with hidden characters at the start, in the middle and at the end, and in other spellings."""
    unseen, between, found = cycle(UNSEEN), cycle(BETWEEN), []
    for i, name in enumerate(ACTIVE):
        inside, gap = 1 + i % (len(name) - 2), name.find(" ")
        found += [(text, name) for text in (
            next(unseen) + name, next(between) + name, name[:inside] + next(unseen) + name[inside:], name + next(unseen), name + next(between) + next(unseen),
            name if gap < 0 else name[:gap] + next(between) + name[gap:].lstrip() if i % 2 else name.replace(" ", next(between)),
            accented(name), split_marks(accented(name)), name.upper() if i % 2 else name.lower(), name.replace(".", "").replace("'", ""))]
    return found


def around() -> list[tuple[str, str]]:
    """Each name of today with something around it, as lists of a fantasy site have it."""
    how = cycle(("{} O", "{}, DET PG", "{} DTD", "{}\nDET - PG,SG", "1. {}", "{} (GTD)", "{}\u200b\ue901  SF", "\u2022 {} \u2013 C", "{} 24.5", "PG {} Q", "{}\U0001f525", "{}*", "{}, Lakers"))
    return [(next(how).format(n), n) for n in ACTIVE for _ in range(2)]


SPELLINGS = [
    ("Luka Don\u010di\u0107", "Luka Doncic"), ("Nikola Joki\u0107", "Nikola Jokic"), ("Egor D\u00ebmin", "Egor Demin"), ("Kristaps Porzi\u0146\u0123is", "Kristaps Porzingis"),
    ("Alperen \u015eeng\u00fcn", "Alperen Sengun"), ("Dennis Schr\u00f6der", "Dennis Schroder"), ("Dennis Schr\u00f6der\u2019", "Dennis Schroder"),
    ("De\u2019Aaron Fox", "De'Aaron Fox"), ("De`Aaron Fox", "De'Aaron Fox"), ("DeAaron Fox", "De'Aaron Fox"),
    ("PJ Washington", "P.J. Washington"), ("P. J. Washington", "P.J. Washington"), ("p.j. washington", "P.J. Washington"), ("P J Washington", "P.J. Washington"),
    ("Shai Gilgeous\u2011Alexander", "Shai Gilgeous-Alexander"), ("Shai Gilgeous Alexander", "Shai Gilgeous-Alexander"), ("Karl Anthony Towns", "Karl-Anthony Towns"),
    ("Jaren Jackson Jr", "Jaren Jackson Jr."), ("Jaren Jackson, Jr.", "Jaren Jackson Jr."), ("Jaren Jackson", "Jaren Jackson Jr."), ("Jaren Jackson Jr., MEM PF", "Jaren Jackson Jr."),
    ("Jimmy Butler", "Jimmy Butler III"), ("Jimmy Butler GSW F", "Jimmy Butler III"), ("LeBron  James", "LeBron James"), ("LeBron James, L. James", "LeBron James"),
    ("LeBron James LeBron James", "LeBron James"), ("Cade Cunningham and LeBron James", UNCLEAR), ("Cade Cunningham\nLeBron James\nEgor Demin", UNCLEAR),
    # Not a name: too little, too much, or someone else
    ("Cade", NOBODY), ("Cunningham", NOBODY), ("C. Cunningham", NOBODY), ("Cade Cunninghams", NOBODY), ("Arcade Cunningham", NOBODY), ("Cunningham, Cade", NOBODY),
    ("LeBron James Jr.", NOBODY), ("LeBron James II", NOBODY), ("LeBron James-Smith", NOBODY), ("LeBron Jame", NOBODY), ("?", NOBODY), ("*", NOBODY), ("Le*", NOBODY), ("LeBron Jam?s", NOBODY),
    ("LeBron James~", "LeBron James"), ("LeBron*", NOBODY), ("*James", NOBODY), ("???????????", NOBODY), ("=", NOBODY), ("~", NOBODY), ("-", NOBODY), ("12", NOBODY), (" ", NOBODY), ("\u200b\ue900\n", NOBODY), ("", NOBODY), ("\u0410\u0411\u0412", NOBODY), ("LeBr\u043en James", NOBODY),
    ("LeBron James " + "x" * 140, NOBODY),
]
# Data in which names hold each other, have accents, or differ only in Jr. or II
INVENTED = ["Jalen Smith", "Jalen Smith-Rivera", "Gary Payton", "Gary Payton II", "Marcus Hill Jr.", "Marcus Hill II", "Al Green", "Jal Greene", "Nene", "Nene Hilario", "Ann Lee Ray",
            "Lee Ray Cole", "Nikola Joki\u0107", "D\u2019Angelo Russell", "Tim Hardaway Jr.", "Jo O'Neal", "Jo Neal", "Mike Lee Jr.", "Old Mike Lee Jr."]
RETIRED = ["Tim Hardaway", "Vin Baker", "Vin Baker Sr.", "Al Green"]
INVENTED_CASES = [
    *((n, n) for n in INVENTED + RETIRED), *((f"{n} O", n) for n in INVENTED + RETIRED), *((f"\u200bG, {n.upper()}\ue900", n) for n in INVENTED + RETIRED),
    ("Nikola Jokic", "Nikola Joki\u0107"), ("D'Angelo Russell", "D\u2019Angelo Russell"), ("Jalen Smith Rivera", "Jalen Smith-Rivera"), ("Gary Payton, II", "Gary Payton II"), ("Gary Payton III", NOBODY),
    ("Marcus Hill", UNCLEAR), ("Marcus Hill O", UNCLEAR), ("Marcus Hill Jr", "Marcus Hill Jr."), ("Ann Lee Ray Cole", UNCLEAR), ("Al Greene", NOBODY), ("Nene Al Green", UNCLEAR),
    ("Vin Baker Gary Payton", UNCLEAR), ("Mike Lee", "Mike Lee Jr."), ("Old Mike Lee", "Old Mike Lee Jr."), ("Mike Lee Jr. O", "Mike Lee Jr."),
]


def test_there_is_room_for_every_name():
    assert len(ACTIVE) * 1.1 < names.ACTIVE and len(EVERYONE) * 1.1 < names.EVERYONE
    assert max(map(len, ACTIVE + EVERYONE)) * 1.5 < names.NAME


# The table of characters

def test_what_each_character_becomes():
    """Letters keep their letter, which the name of the character tells. What nobody sees goes, and any space is a space."""
    for code in names.LOOKED_AT:
        c, got = chr(code), names.key(f"x{chr(code)}y")
        found = re.fullmatch(r"(?:FULLWIDTH )?LATIN (?:CAPITAL |SMALL )?(?:LETTER|LIGATURE)(?: SHARP| DOTLESS| LONG)? ([A-Z]{1,2})(?: WITH .*|)", unicodedata.name(c, ""))
        kind = unicodedata.category(c)
        if found and "WITH SMALL LETTER" not in found[0] and code != 0x1E9A and unicodedata.normalize("NFKD", c.lower())[0].isascii():
            assert got == f"x{found[1].lower()}y" or found[1] == "S", (hex(code), got)
        elif c.isspace():
            assert got == "x y", hex(code)
        elif kind in ("Mn", "Me", "Cf", "Cc"):
            assert got == "xy", hex(code)
        elif kind[0] in "NSP" and c not in names.APOSTROPHES + "\u2212" and kind != "Pd":
            assert got == "x , y", hex(code)
    assert names.key("Stra\u00dfe \u0141\u00f3d\u017a \u00d8\u0111\u00e6 \uff21\uff42") == "strasse lodz odae ab"


def test_no_other_character_looks_like_a_letter_of_a_name():
    looked = set(names.LOOKED_AT)
    for code in range(sys.maxunicode + 1):
        if code not in looked and not 0xD800 <= code < 0xE000:
            got = names.key(f"x{chr(code)}y")
            assert got in ("xy", "x y", "x , y", "x-y", "x#y"), hex(code)
            if chr(code).isspace() and code != 0x1680 or 0xE000 <= code < 0xF900:
                assert got == "x y", hex(code)
            if got == "xy":
                assert unicodedata.category(chr(code)) in ("Mn", "Me", "Cf", "Lm", "Sk", "Cn", "Lo", "Mc"), hex(code)


# Every name in LibreOffice

def _sheet(texts: list[str]) -> Sheet:
    """A sheet with the texts to type, and next to them the name each one means."""
    def write(page) -> None:
        before = sum(len(t.cells) for s in page.book.sheets for t in s.typed) - len(texts)
        for r, text in enumerate(texts):
            page.ws.write_string(r, 0, text) if text else None
            at = f"INDEX(TestAt,{r + 1})"
            page.write(r, 1, (f'=IF({at}<0,"{UNCLEAR}",{names.of_player("player", at)})', ""))
            page.write(r, 2, (f"=INDEX(TypedKeys,{before + r + 1})", ""))
            page.write(r, 3, (f"={names.differs(f'INDEX(TestText,{r + 1})', at)}", ""))
            page.write(r, 4, (f"=INDEX(TestText,{r + 1})", ""))
            page.write(r, 5, (f"={at}", 0))
    return Sheet("Test", "", write, typed=(Typed("Test", [f"Test!$A${r + 1}" for r in range(len(texts))]),))


def understood(folder, players: list[str], everyone: list[str], texts: list[str]) -> list[tuple]:
    """For each text: the name found, the key, and whether the sheets would show the name. Also checks the text the sheets get."""
    if not shutil.which("soffice"):
        pytest.skip("needs LibreOffice")
    rows = {t: [{"player": p, "player_id": str(i)} for i, p in enumerate(listed)] for t, listed in (("FantasyPlayers", players), ("Players", everyone))}
    fill.write(folder / "book.xlsx", rows, {}, (_sheet(texts),))
    ws, plain = fill.read_analysis(fill.calculate(folder / "book.xlsx", folder))["Test"], {n.lower() for n in (*players, *everyone)}
    for r, text in enumerate(texts, start=1):
        assert (ws.cell(r, 5).value or "") == (names.SAME if text.lower() in plain else names.key(text)), ascii(text)
    return [(ws.cell(r, 2).value or "", ws.cell(r, 3).value or "", ws.cell(r, 4).value) for r in range(1, len(texts) + 1)]


def check(folder, players, everyone, cases) -> list[tuple]:
    got = understood(folder, players, everyone, [text for text, _ in cases])
    wrong = [(ascii(text), wanted, found) for (text, wanted), (found, *_) in zip(cases, got) if found != wanted]
    assert not wrong, (len(wrong), wrong[:20])
    return got


def test_every_name_with_hidden_characters_and_accents(tmp_path):
    cases = every_name()
    assert len(cases) == 10 * len(ACTIVE) > 5000
    got = check(tmp_path, ACTIVE, EVERYONE, cases)
    assert [key for _, key, _ in got] == [names.key(text) for text, _ in cases]
    assert not any(shown for *_, shown in got)                 # only the letters count: nothing to tell


def test_every_name_with_something_around_it(tmp_path):
    cases = around() + [(n, n) for n in EVERYONE] + SPELLINGS
    got = check(tmp_path, ACTIVE, EVERYONE, cases)
    assert [key for _, key, _ in got] == [names.key(text) for text, _ in cases]
    assert [shown for *_, shown in got[:2 * len(ACTIVE)]] == ["\U0001f525" not in text for text, _ in cases[:2 * len(ACTIVE)]]
    assert not any(shown for *_, shown in got[2 * len(ACTIVE):-len(SPELLINGS)])


def test_names_that_hold_each_other(tmp_path):
    """Today no name of the data holds another. If one ever does, it is in this test, and so are invented ones."""
    words = {n: f" {names.key(n)} ".replace("+", " ") for n in {*ACTIVE, *EVERYONE}}
    pairs = [(long, long) for short, long in permutations(words, 2) if words[short] in words[long]]
    check(tmp_path, INVENTED, RETIRED, INVENTED_CASES)
    if pairs:
        (tmp_path / "real").mkdir()
        check(tmp_path / "real", ACTIVE, EVERYONE, pairs)


def test_random_characters_have_the_key_that_python_finds(tmp_path):
    """The key stored in the file before the first refresh comes from Python."""
    rng, starts = random.Random(4), [code for code, _ in names.LETTERS if code < 0xD800 or 0xE000 <= code < 0xFFFE]
    texts = ["".join(chr(c + rng.choice((0, 0, 1)) if c not in (0xD7FF, 0xFFFD) else c) for c in rng.sample(starts, 60) if c > 32 and c != 126) + "\U0001f600\U0001d400" for _ in range(80)]
    texts += ["ab " * 49 + end for end in ("ab", "abc", "abcd")]
    got = understood(tmp_path, ACTIVE, EVERYONE, texts)
    assert [key for _, key, _ in got] == [names.key(t) for t in texts]


# The sheets: a workbook with pasted names shows the same as one with the names of the data

def _dirty(name: str, i: int) -> str:
    """The name as a web page may give it: with hidden characters, accents or more text."""
    return ("\u200e{}\u200f", "{}\ue900", "{}\n", "{} O", "\u200b{}, DET PG", "{} DTD")[i % 6].format(accented(name) if i % 4 == 1 else name.replace(" ", "\u00a0") if i % 4 == 2 else name)


def _known(team_id: str) -> list[str]:
    return [p["player"] for p in T["FantasyPlayers"] if p["team_id"] == team_id and p["mix_min"] and p["player"] in set(EVERYONE)]


AWAY, HOME = T["Teams"][7], T["Teams"][12]
MINE = ["Egor Demin", "Cade Cunningham", "Anthony Edwards", *(_known(t["team_id"])[1] for t in T["Teams"][14:26])]
GONE = [_known(t["team_id"])[-1] for t in T["Teams"][:9]]
LISTED = [*_known(AWAY["team_id"])[:3], *_known(HOME["team_id"])[:3]]
CLEAN = {
    "PlayerPick": MINE[1], "TrendPick1": MINE[2], "TrendPick2": MINE[4], "TrendPick3": "Vince Carter",
    "MpAwayPick": AWAY["team_name"], "MpHomePick": HOME["team_name"], "MpAwayPlayer": _known(AWAY["team_id"])[3], "MpHomePlayer": _known(HOME["team_id"])[4],
    **{f"PropPlayer{n}": p for n, p in enumerate(LISTED, start=1)}, "DropPick": MINE[5],
    **{f"Fantasy!B{11 + i}": p for i, p in enumerate(MINE)}, **{f"Fantasy!B{57 + i}": p for i, p in enumerate(GONE)}}
MORE = {f"PropStat{n}": s for n, s in enumerate(("PTS", "REB", "AST", "P+R+A", "3PM", "BLK"), start=1)} | {f"PropNumber{n}": 5.5 for n in range(1, 7)} | {"PropRow": 5}
NAMES = [k for k in CLEAN if k not in ("MpAwayPick", "MpHomePick")]
DIRTY = CLEAN | {k: _dirty(CLEAN[k], i) for i, k in enumerate(NAMES)}


SHEETS = ["Player", "Matchup Props", "Props", "Trends", "Fantasy"]


def _rows() -> dict:
    """The data that the sheets need for these names."""
    both = {p["player_id"] for p in T["FantasyPlayers"] if p["team_id"] in (AWAY["team_id"], HOME["team_id"])}
    return T | {"GameLog": log_for(CLEAN), "PlayerGames": history_for(CLEAN), "TeamMonths": [], "PlayerHistory": [r for r in T["PlayerHistory"] if r["player_id"] in both],
                "PlayerMonths": [r for r in T["PlayerMonths"] if r["player"] == CLEAN["TrendPick1"]]}


@pytest.fixture(scope="module")
def pair(tmp_path_factory):
    """The workbook with the names of the data, and the one with pasted names."""
    if not shutil.which("soffice"):
        pytest.skip("needs LibreOffice")
    folder, before = tmp_path_factory.mktemp("pair"), (data.BLOCKS, data.LEAGUE_ROWS)
    data.BLOCKS, data.LEAGUE_ROWS = {}, ()
    for name, picks in (("clean", CLEAN), ("dirty", DIRTY)):
        fill.write(folder / f"{name}.xlsx", _rows(), picks | MORE)
    data.BLOCKS, data.LEAGUE_ROWS = before
    fill.calculate(folder / "clean.xlsx", folder, folder / "dirty.xlsx")
    return tuple(fill.read_analysis(folder / "calculated" / f"{name}.xlsx") for name in ("clean", "dirty"))


@pytest.mark.parametrize("sheet", SHEETS)
def test_a_sheet_with_pasted_names_shows_the_same(pair, sheet):
    clean, dirty = (book[sheet] for book in pair)
    texts, other = set(CLEAN.values()) | set(DIRTY.values()), {}
    for row in clean.iter_rows():
        for c in row:
            got = dirty[c.coordinate].value
            if got != c.value and not (c.value in texts and got in texts):
                other[c.coordinate] = (c.value, got)
    said = {k: v for k, v in other.items() if k[0] == "E" and sheet == "Fantasy" or sheet == "Player" and k == "I4" or sheet == "Props" and k == "B20"}
    assert other == said
    assert sum(isinstance(c.value, (int, float)) for row in clean.iter_rows() for c in row) > 90
    assert not any(str(c.value).startswith("#") or "not found" in str(c.value) or "Not on this team" in str(c.value) or "not in the list" in str(c.value).lower() for row in dirty.iter_rows() for c in row)


def test_the_sheets_say_whom_they_understood(pair):
    clean, dirty = pair
    more = [n for n in NAMES if len(re.sub(r"[^a-z]", "", split_marks(DIRTY[n]).lower().replace("\u0111", "d"))) > len(re.sub("[^a-z]", "", CLEAN[n].lower()))]
    assert 10 < len(more) < len(NAMES) - 10
    for cell in (n for n in NAMES if n.startswith("Fantasy!")):
        row = cell.split("!B")[1]
        usual, got = clean["Fantasy"][f"E{row}"].value or "", dirty["Fantasy"][f"E{row}"].value or ""
        assert got == (CLEAN[cell] if cell in more and "\u25c4" not in usual else usual), (cell, usual, got)
    assert sum(cell in more for cell in NAMES if cell.startswith("Fantasy!")) > 5
    line = "Names understood:  " + ",  ".join(f"row {n} is {CLEAN[f'PropPlayer{n}']}" for n in range(1, 7) if f"PropPlayer{n}" in more) + "."
    assert dirty["Props"]["B20"].value == line and line.count(",") and not clean["Props"]["B20"].value
    said = dirty["Player"]["I4"].value
    assert said == (f"{MINE[1]}: " if "PlayerPick" in more else "") + clean["Player"]["I4"].value


def test_a_text_that_names_two_players_is_said_so(tmp_path):
    two = "Cade Cunningham LeBron James"
    rows = {n: T[n] for n in ("FantasyPlayers", "Players", "Teams", "Seasons", "Status", "Scoring", "UpcomingGames", "Schedule")}
    rows["PlayerForm"] = [r for r in T["PlayerForm"] if r["split"] == "SEASON"]
    fill.write(tmp_path / "book.xlsx", rows, {"PlayerPick": two, "PropPlayer1": two, "Fantasy!B11": two, "Fantasy!B57": two, "Fantasy!B58": "Vince Carter", "DropPick": two})
    book = fill.read_analysis(fill.calculate(tmp_path / "book.xlsx", tmp_path))
    assert book["Player"]["I4"].value == "More than one name. Leave only one."
    assert [book["Fantasy"][c].value for c in ("E11", "E57", "E58")] == ["\u25c4 more than one name", "\u25c4 more than one name", "\u25c4 name not found"]
    assert book["Props"]["H6"].value == "More than one name." and book["Props"]["E21"].value == f"{two}.  More than one name."


# If a version of Excel calculated the formulas of names.py in another way: no harm to a name as the data has it

@pytest.mark.parametrize("broken", [["NameKey"], ["NearestName"], ["PlaceOfName"], list(names.FORMULAS)], ids=lambda b: b[0] if len(b) == 1 else "all")
def test_names_of_the_data_are_found_without_the_array_formulas(pair, tmp_path, monkeypatch, broken):
    monkeypatch.setattr(data, "BLOCKS", {})
    monkeypatch.setattr(data, "LEAGUE_ROWS", ())
    for name in broken:
        monkeypatch.setitem(names.FORMULAS, name, "NA()")
    texts = [CLEAN["PlayerPick"], CLEAN["PlayerPick"].upper(), "Vince Carter", "", " ", "*", "Le*", CLEAN["PlayerPick"] + "\u200b", "Nobody Here"]
    fill.write(tmp_path / "book.xlsx", _rows(), CLEAN | MORE | {"Fantasy!B200": "Nobody Here"}, (_sheet(texts),))
    book = fill.read_analysis(fill.calculate(tmp_path / "book.xlsx", tmp_path))
    for sheet in SHEETS:
        got, wanted = ({c.coordinate: c.value for row in b[sheet].iter_rows() for c in row if c.value is not None} for b in (book, pair[0]))
        if sheet == "Fantasy":                  # the name that is not in the data, and the line on top about it
            assert (got.pop("B200"), got.pop("E200"), got["B5"]) == ("Nobody Here", "\u25c4 name not found", "Please look at the cells marked \u25c4 in column E.")
            wanted["B5"] = got["B5"]
        assert got == wanted, sheet
    for sheet in ("Start", "Matchup", "Dictionary", "FantasyCalc", *SHEETS):
        assert not [c.coordinate for row in book[sheet].iter_rows() for c in row if str(c.value).startswith("#")], sheet
    test = [[c.value for c in row] for row in book["Test"].iter_rows(max_row=len(texts), max_col=6)]
    assert [row[1] or "" for row in test] == [CLEAN["PlayerPick"], CLEAN["PlayerPick"], "Vince Carter", "", "", "", "", "", ""]
    assert [row[5] > 0 for row in test] == [True] * 3 + [False] * 6 and not any(row[3] for row in test)
    assert all(bool(row[4]) == bool(re.search("[a-z]", text.lower())) for row, text in zip(test, texts) if text != "*")          # a text without its key is no empty cell
    # The formulas are really out of order here: the pasted name is not found
    assert pair[1]["Player"]["I4"].value.endswith(pair[0]["Player"]["I4"].value) and names.FORMULAS[broken[0]] == "NA()"


def test_the_plain_formulas_use_no_array_formula():
    """What finds a name of the data stands on its own."""
    columns = {c.head: c for c in names.columns([Typed("Test", ["PlayerPick"])])}
    exact, = columns["Place by the text"].cells
    assert exact.startswith("=") and not re.search("NameKeys|TypedKeys|TypedNearest|TypedPlaces|" + "|".join(names.FORMULAS), exact)
    assert columns["Place of the name"].cells[0].startswith("=IF({here:Place by the text}>0,{here:Place by the text},") and not columns["Text or key"].cells[0].startswith("{")
