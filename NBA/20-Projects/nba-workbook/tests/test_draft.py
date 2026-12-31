"""Every number, text and mark on the Draft sheet, and the names that DraftCalc offers, against the separate calculation in draft.py."""

import random
import re
import shutil
from itertools import product

import openpyxl
import pytest
from openpyxl.utils import column_index_from_string, range_boundaries
from openpyxl.utils.cell import coordinate_to_tuple

import draft_cases
import fill
from draft import EXPECTED, GONE, LAST_ALL, MINE, RANKS, THIS_ALL, seats, turn
from draft_cases import CASES, FIVE, INVENTED, SHORT, VIEWS, answers, number
from league import rounded
from nbaworkbook.sheets.style import NO_DATA

GREEN, RED, ORANGE = "BCE4C6", "F8C9C2", "FFE3B3"
WARNING = "B42318"
FIRST = 10                                      # the first row of every table
LISTS = ("O", "W")                              # the first columns of the two lists
NOTE = "4F5B6B"
PASTE = "Pasting from a web page: use Ctrl+Shift+V (Excel 2019: right-click > Match Destination Formatting), so that the red marks stay."
HELP = "A cell turns red when a name is unknown, entered twice or fits two players."


@pytest.fixture(scope="module")
def found(tmp_path_factory):
    return draft_cases.calculated(tmp_path_factory)


@pytest.fixture(params=CASES)
def case(request, found):
    return found[request.param]


def same(got, wanted, where) -> None:
    if isinstance(wanted, (int, float)) and not isinstance(wanted, bool):
        assert isinstance(got, (int, float)) and got == pytest.approx(wanted, abs=1.5e-6), (where, got, wanted)
    else:
        assert (got if got != "" else None) == (wanted if wanted != "" else None), (where, got, wanted)


def cells(ws, row: int, first: str, count: int) -> list:
    start = column_index_from_string(first)
    return [ws.cell(row, start + i) for i in range(count)]


def above(case) -> list[str]:
    """The lines between the yellow cells on top and the tables."""
    return [str(c.value) for row in case.book["Draft"].iter_rows(min_row=1, max_row=8) for c in row if c.value not in (None, "")]


def line(case, pattern: str) -> re.Match | None:
    """The line that fits the pattern as a whole."""
    return next((m for text in above(case) if (m := re.fullmatch(pattern, text))), None)


def points(value: float) -> str:
    return f"{rounded(value, 1):.1f}"


# The separate calculation itself

@pytest.mark.parametrize("teams", (2, 3, 8, 10, 13, 20))
def test_the_turns_follow_the_rule_of_the_snake(teams):
    """In odd rounds place p chooses p-th, in even ones from the other end: for every pick of every draft, from every place."""
    for rounds, place in product((1, 2, 13, 16), range(1, teams + 1)):
        mine = [r * teams + (place if r % 2 == 0 else teams + 1 - place) for r in range(rounds)]
        assert [n for n, seat in enumerate(seats(teams, rounds), start=1) if seat == place] == mine
        for entered in range(teams * rounds + 3):
            t, after = turn(teams, rounds, place, entered), [n for n in mine if n > entered + 1]
            assert t["mine"] == (entered + 1 in mine) and t["before"] == sum(n <= entered for n in mine) and t["over"] == (entered >= teams * rounds)
            assert t["others"] == (None if not after else after[0] - entered - 1 - t["mine"])


def test_what_the_short_names_mean():
    """Worked out by hand from the rules, for invented names among the real ones."""
    names, places = answers("short names").names, {name: n for n, name in INVENTED.items()}
    for text, wanted in SHORT.items():
        how, who = names.meaning(text)
        assert (places[who["player"]] if how == "found" else None if how == "unclear" else 0) == wanted, (text, how)


def test_the_cases_show_what_they_are_for():
    """Otherwise a test below could pass for lack of examples. With tables made for it, so that this holds at any time of the year."""
    x = {name: answers(name) for name in CASES}
    turns = {name: a.turns for name, a in x.items()}
    assert turns["my turn"]["mine"] and turns["my turn"]["others"] == 6 and x["my turn"].line == 7
    assert not turns["not my turn"]["mine"] and x["not my turn"].line == turns["not my turn"]["others"] > 1 and turns["one name, one other"]["others"] == 1
    assert turns["twice in a row"]["mine"] and turns["twice in a row"]["others"] == 0 and x["twice in a row"].line == 1
    assert turns["my last pick"]["mine"] and turns["my last pick"]["others"] is None and x["my last pick"].line is None
    assert not turns["no more picks"]["mine"] and turns["no more picks"]["others"] is None and not turns["no more picks"]["over"]
    assert turns["the draft is over"]["over"] and turns["more names than picks"]["over"] and x["one of mine is missing"].missing
    ahead = x["one ahead"]
    assert ahead.turns["mine"] and ahead.my_picks == ahead.turns["before"] + 1 and not ahead.missing
    assert {a.kind for a in x.values()} == set(RANKS) and {a.most for a in x.values()} >= {1, 2, 3, 16} and {a.position for a in x.values()} == {"All", "G", "F", "C"}
    assert x["October"].used == x["October, last season"].used == x["October"].now - 1 and x["October"].fallback and not x["October, last season"].fallback
    assert x["first weeks, 149"].fallback and x["first weeks, 149"].used == draft_cases.NOW - 1 and x["first weeks, 150"].used == draft_cases.NOW
    assert x["first weeks, 149, expected"].used == draft_cases.NOW - 1
    scores = [x["equal scores"].value(p) for p in x["equal scores"].ranked]
    assert len(scores) - len(set(scores)) > 50
    assert 0 < len(x["few left"].lists[0]) < 30 and not x["nobody has so many games"].ranked
    kinds = {how for a in x.values() for _, how, _ in a.cells.values()}
    assert kinds == {"", "found", "unknown", "several", "unclear"} and len(x["mistakes"].red) > 10 and x["names below"].below > 5
    assert len([a for a in x["short names"].cells.values() if a[1] == "found"]) > 120 and not x["short names"].twice and len(x["short names, repeated"].twice) > 5
    table = x["a pasted table"]
    assert table.entered == 32 and not table.red and sum(v not in (None, "") for v, *_ in table.cells.values()) == 162
    # A position that is just full, with players of it in the lists: no longer green
    assert any(0 < a.have(l) == a.places[n] and any(p["position"] == l for p in a.lists[0]) for a in x.values() for n, l in enumerate("GFC"))
    assert len(x["wrong values"].wrong) == 8 and not x["blank cells"].wrong
    assert any(x["no place"].games(p, x["no place"].now) > x["no place"].team_games(p, x["no place"].now) for p in x["no place"].ranked)
    assert {len(a.not_shown) > 5 for a in x.values()} == {True, False} and {len(a.not_shown) for a in x.values()} & set(range(1, 6))


# DraftCalc

def test_the_ranking_and_who_is_left(case):
    x, rank = case.x, case.x.ranked
    n = len(rank)
    rows, scores, left, free, team, position, share = (case.named(f"Draft{name}") for name in ("Row", "Score", "Left", "Free", "TeamNo", "Pos", "Share"))
    assert {len(column) for column in (rows, scores, left, free, team, position, share)} == {700}
    assert [row or 0 for row in rows] == [x.row[p["player_id"]] for p in rank] + [0] * (700 - n)
    for i, p in enumerate(rank):
        same(scores[i], x.value(p), (p["player"], "score")), same(share[i], x.share(p, x.used), (p["player"], "share"))
    assert not [s for s in scores[n:] if s not in (None, "")]
    still, may = {p["player_id"] for p in x.left}, {p["player_id"] for p in x.free}
    wrong = [(p["player"], left[i], free[i]) for i, p in enumerate(rank) if (left[i], free[i]) != (int(p["player_id"] in still), int(p["player_id"] in may))]
    assert not wrong and not any(v not in (0, None, "") for v in left[n:] + free[n:])
    places = [t["team_id"] for t in x.tables["Teams"]]
    assert team[:n] == [places.index(p["team_id"]) + 1 for p in rank]
    assert position[:n] == [1 + "GFC".index(p["position"]) if p["position"] else 4 for p in rank]


def test_my_players_and_the_places(case):
    x = case.x
    teams = [t["team_id"] for t in x.tables["Teams"]]
    assert case.named("DraftMineRow") == x.mine_rows
    assert case.named("DraftTeamMine") == [x.on_team(x.mine, t) for t in teams]
    assert case.named("DraftTeamGone") == [x.on_team(x.others, t) for t in teams]
    assert case.named("DraftHave") == [x.have(p) for p in "GFC"] and case.named("DraftPlaces") == x.places
    assert [case.named(f"Draft{name}") for name in ("Most", "Ready", "Season")] == [[x.most], [True], [x.used]]
    note = case.named("DraftNote")[0] or ""
    assert bool(note) == x.fallback or x.kind == EXPECTED and not x.enough


# Draft

def test_both_lists(case):
    x, ws = case.x, case.book["Draft"]
    best = x.lists[0][0] if x.lists[0] else None
    for first, players in zip(LISTS, x.lists):
        for i in range(30):
            got = [c.value for c in cells(ws, FIRST + i, first, 8 if first == "W" else 7)]
            if i >= len(players):
                assert not any(got), (first, i, got)
                continue
            p = players[i]
            wanted = [x.rank[p["player_id"]], p["player"], p["position"], p["team"], x.value(p), x.share(p, x.used), p["missed"] or "–"]
            if first == "W":
                wanted.append("–" if p is best else x.value(p) - x.value(best))
            for value, want in zip(got, wanted, strict=True):
                same(value, want, (first, i, p["player"]))


def test_marks_in_the_lists(case):
    x, ws = case.x, case.book["Draft"]
    for first, players in zip(LISTS, x.lists):
        for i in range(30):
            row = cells(ws, FIRST + i, first, 8 if first == "W" else 7)
            p = players[i] if i < len(players) else None
            wanted = [None] * len(row)
            if p:
                wanted[2], wanted[3] = GREEN if x.open_place(p) else None, ORANGE if x.on_team(x.mine, p["team_id"]) else None
                wanted[5], wanted[6] = RED if x.share(p, x.used) < 0.6 else None, RED if (p["missed"] or 0) >= 5 else None
            assert [case.fill("Draft", c.coordinate) for c in row] == wanted, (first, i, p and p["player"])
            dashed = [any("ash" in line for line in case.drawn("Draft", c.coordinate)) for c in row]
            assert dashed == [i + 1 == x.line] * len(row), (first, i, x.line)


def test_my_picks_and_the_typed_cells(case):
    x, ws = case.x, case.book["Draft"]
    for i, address in enumerate(MINE):
        row, (text, how, p) = FIRST + i, x.cells[address]
        same(ws.cell(row, 3).value, text, address)
        listed = p if how == "found" and p["player_id"] in x.row else {}
        got = [c.value for c in cells(ws, row, "D", 3)]
        wanted = [listed["position"], listed["team"] or "–", "–" if x.score[p["player_id"]] is None else x.score[p["player_id"]]] if listed else [None] * 3
        for value, want in zip(got, wanted, strict=True):
            same(value, want, (address, text))
        assert bool(ws.cell(row, 2).value) == (i < x.rounds), row
        if i >= x.rounds and not text:
            assert case.fill("Draft", f"C{row}") == "FFFFFF", row
    red = [a for a in [*MINE, *GONE] if case.fill("Draft", a.split("!")[1]) == RED]
    assert red == x.red
    assert {case.color("Draft", a.split("!")[1]) for a in red} <= {"7A1410"}


def test_the_state_of_the_draft(case):
    x, t = case.x, case.x.turns
    names = f"{x.entered} name{'s' * (x.entered != 1)}"
    begin = f"{names} entered, so this is pick {t['pick']}"
    others = t["others"] and f"{t['others']} other{'s' * (t['others'] != 1)} choose{'s' * (t['others'] == 1)} before"
    if x.entered == 0:
        wanted = r"Type the names as they are drafted\..*"
    elif t["over"]:
        wanted = re.escape(f"All {t['all']} players are picked. The draft is over.")
    elif x.place is None:
        wanted = re.escape(f"{begin}.  Type your draft slot, and this line counts down to your turn.")
    elif t["mine"]:
        wanted = re.escape(f"{begin}: YOUR TURN") + (r", your last one\." if t["others"] is None else r"\.  (?!.*0 others).+" if t["others"] == 0 else re.escape(f".  Then {others} you do again."))
    else:
        wanted = re.escape(f"{begin}.  You have no more picks." if t["others"] is None else f"{begin}.  {others} your turn.")
    said = line(case, wanted)
    assert said, (wanted, above(case))
    cell = next(c for row in case.book["Draft"].iter_rows(min_row=1, max_row=8) for c in row if c.value == said[0])
    if x.entered:
        assert (case.color("Draft", cell.coordinate) == WARNING) == t["mine"], cell.coordinate


def test_the_names_that_are_red(case):
    x, reasons = case.x, {"unknown": "is not a player", "unclear": "fits ", "several": "more than one name|two names", "found": "twice"}
    if not x.entered:
        assert not line(case, r".*names? (is|are) red.*") and not line(case, r"All .* found\.")
        cell = next(c for c in case.book["Draft"][6] if c.value == PASTE)
        assert (case.color("Draft", cell.coordinate) or cell.font.color.rgb[2:]) == NOTE
        return
    assert PASTE not in above(case)
    if not x.red:
        assert line(case, rf"All {x.entered} names found\." if x.entered > 1 else r".*name.* found\."), above(case)
    else:
        said = line(case, rf"{len(x.red)} names? (is|are) red: .+")
        assert said, (len(x.red), above(case))
        texts = {str(x.cells[a][0]).strip(): x.cells[a][1:] for a in x.red}
        named = [n.strip() for n in re.findall(r'"([^"]*)"', said[0])]
        problems = said[0].split(" red: ")[1].split("; ")
        assert len(problems) <= 2 and all(sum(bool(re.search(reason, one)) for reason in reasons.values()) == 1 for one in problems), said[0]
        twice = re.findall(r"(?:: |; )([^;\"]+?) is entered twice", said[0])                 # with the full name, not as typed
        assert 1 <= len(named) + len(twice) <= 2 and set(named) <= set(texts), said[0]
        assert set(twice) <= {p["player"] for _, how, p in x.cells.values() if how == "found" and p["player_id"] in x.twice}, said[0]
        for n in named:
            how, who = texts[n]
            assert re.search(reasons[how], said[0]), (n, how, said[0])
            if how == "unclear":
                assert sum(p["player"] in said[0] for p in who) >= 2, said[0]


def test_whom_the_last_name_means(case):
    x = case.x
    last = next((x.cells[a] for a in reversed(GONE) if x.cells[a][1]), None)
    said = line(case, r"Last one: (.+)")
    if last is None:
        assert not said and (HELP in above(case) or x.missing)
    elif last[1] == "found" and not x.missing:
        p = last[2]
        assert said and said[1] == ", ".join(filter(None, (p["player"], p.get("team")))), above(case)


def test_the_other_messages(case):
    x, t, said = case.x, case.x.turns, " | ".join(above(case))
    picks = f"{x.my_picks} name{'s' * (x.my_picks != 1)} {'is' if x.my_picks == 1 else 'are'}"
    missing = f"You had {t['before']} turn{'s' * (t['before'] != 1)} by now, but {picks} under My picks. Is a name missing, or in the wrong place?"
    assert (missing in said) == (x.missing and x.entered > 0) and ("Is a name missing" in said) == (x.missing and x.entered > 0), (missing, said)
    below = f"{x.below} names stand below the yellow cells. They don't count there: copy them to the next column, then delete them here."
    assert (below in said) == (x.below > 0) and ("below the yellow cells" in said) == (x.below > 0), said
    season = "This season has too few games yet: ranked by last season."
    assert (season in said) == x.fallback or x.kind == EXPECTED and not x.enough, said
    assert NO_DATA not in said
    # More picks than the sheet has room for: words of the message are free, but there is one
    room = [text for text in above(case) if "150" in text]
    assert bool(room) == (x.teams * x.rounds - x.rounds > 150), above(case)


def test_a_value_that_does_not_fit_is_said(case):
    """In red, and with the value that counts instead."""
    x, said = case.x, " | ".join(above(case))
    wanted = {"DraftRankPick": ("Rank by", "this season"), "DraftPositionPick": ("Position", "All"), "DraftTeamsPick": ("Teams", "10"), "DraftPlacePick": ("draft slot", ""), "DraftRoundsPick": ("Rounds", "13"),
              "DraftMinPick": ("[Ss]mallest number of games", "10"), "DraftLongPick": ("Hide", "Yes"), "DraftMostPick": ("Most players", "1")}
    for name, (label, value) in wanted.items():
        message = re.search(rf"{label}[^|]*?(?:is|are) used|{label}: (?:type|pick)", said) if name != "DraftPlacePick" else re.search(r"Your draft slot: type", said)
        assert bool(message) == (name in x.wrong), (name, x.wrong, said)
        assert name not in x.wrong or value in said, (name, said)


def test_the_best_ones_above_the_lists(case):
    x = case.x
    one, two = (players[0] if players else None for players in x.lists)
    best = line(case, r"Best left: (.+), (-?\d+\.\d)")
    assert (best and best.groups()) == (one and (one["player"], points(x.value(one)))), above(case)
    begin = "Best from a new team" if x.most == 1 else f"Best with fewer than {x.most} of yours on the team"
    new = line(case, begin + r": (.+), (-?\d+\.\d)(?:  \((\d+\.\d) less\))?")
    assert (new and new.groups()[:2]) == (two and (two["player"], points(x.value(two)))), above(case)
    if two:
        assert (new[3] or "0.0") == points(x.value(one) - x.value(two))
    by = line(case, r"By position: +(.+)")
    first = {position: next((p for p in x.free if p["position"] == position), None) for position in "GFC"}
    for position, p in first.items():
        got = re.search(rf"\b{position}  ?(\S.*? -?\d+\.\d)(?=   |$)", by[1]) if by else None
        assert (got and got[1]) == (p and f"{p['player']} {points(x.value(p))}"), (position, by and by[0])


def test_who_is_not_shown(case):
    x = case.x
    said = line(case, r"Not shown \((.+?)\): (.+?)(?: and (\d+) more)?")
    if not x.not_shown:
        assert not said, said[0]
        return
    assert said, (above(case), [p["player"] for p in x.not_shown][:5])
    names, more = re.split(r", | and ", said[2]), int(said[3] or 0)
    assert len(names) + more == len(x.not_shown) and (3 <= len(names) <= 5 or not more), said[0]
    assert names == [f"{p['player'][0]} {p['player'].split(' ', 1)[-1]}" for p in x.not_shown[:len(names)]], said[0]
    assert ("10+" in said[1]) == x.hide and (f"under {x.least:g} games" if x.least else "no games") in said[1]


def test_my_team_so_far(case):
    x, ws = case.x, case.book["Draft"]
    top = next(r for r in range(FIRST, 60) if ws.cell(r, 2).value == "MY TEAM SO FAR")
    got = {str(ws.cell(r, 2).value): next((ws.cell(r, c) for c in range(3, 7) if ws.cell(r, c).value not in (None, "")), None) for r in range(top + 1, top + 9)}
    for label, used, of in zip(("Guards (PG, SG, G)", "Forwards (SF, PF, F)", "Centers (C)", "Any position (UTIL)", "Bench"), x.filled, x.places, strict=True):
        assert got[label].value == f"{used} of {of}", label
        assert case.fill("Draft", got[label].coordinate) == (GREEN if used == of > 0 and label[0] in "GFC" else None), label     # full
    teams = [p["team_id"] for p in x.mine if p["team_id"]]
    cell = got["Different NBA teams"]
    assert cell.value == (f"{len(set(teams))} of {len(teams)} player{'s' * (len(teams) != 1)}" if teams else "–")
    assert not teams or case.fill("Draft", cell.coordinate) == (GREEN if len(set(teams)) == len(teams) else ORANGE)
    together, average = (next(cell for label, cell in got.items() if words in label) for words in ("together", "Average share"))
    values = [v for p in x.mine if (v := x.score[p["player_id"]]) is not None]
    shares = [v for p in x.mine if x.games(p, x.used) and (v := x.share(p, x.used)) is not None]
    if values:
        assert float(together.value) == pytest.approx(sum(values), abs=0.051)
        share = average.value if isinstance(average.value, (int, float)) else int(average.value.strip("%")) / 100
        assert share == pytest.approx(sum(shares) / len(shares), abs=0.0051)


def test_headings(case):
    x, ws = case.x, case.book["Draft"]
    texts = " | ".join(str(c.value) for row in ws.iter_rows(min_row=8, max_row=9) for c in row if c.value)
    assert "TAKEN BY OTHERS:  type or paste, in any order.  The last name is enough if only one player fits." in texts
    assert "BEST PLAYERS LEFT, ANY TEAM" in texts
    assert ("BEST PLAYERS LEFT, ONLY TEAMS YOU DON'T HAVE" if x.most == 1 else f"BEST PLAYERS LEFT, FEWER THAN {x.most} OF YOURS ON THE TEAM") in texts
    heading = "FPTS, missed = 0" if x.kind in (THIS_ALL, LAST_ALL) else "FPTS per game"
    for first in LISTS:
        got = [" ".join(str(c.value).split()) for c in cells(ws, 9, first, 8 if first == "W" else 7)]
        assert got == ["Rank", "Player", "Pos", "Team", heading, "Games played", "Missed in a row", "Behind the best"][:len(got)]


def test_the_notes_below_my_team(case):
    ws, others = case.book["Draft"], case.x.turns["others"]
    notes = [str(ws.cell(r, 2).value) for r in range(36, 45) if ws.cell(r, 2).value]
    for start in ("Orange", "Green"):
        assert sum(note.startswith(start) for note in notes) == 1, notes
    dashed = [note for note in notes if note.startswith("Dashed")]                             # only where the line is drawn
    wanted = f"{others} other{'s' * (others != 1)} choose{'s' * (others == 1)} before your next turn." if others else "you choose twice in a row."
    assert dashed == ([f"Dashed line: {wanted}"] if case.x.line else []), notes
    assert any("copy your players from Draft Nights to the Fantasy sheet" in note and "Paste Special > Values" in note for note in notes), notes


def test_no_errors(case):
    for name in (*FIVE, "DraftCalc", "Fantasy", "FantasyCalc", "Start"):
        assert not [c.coordinate for row in case.book[name].iter_rows() for c in row if str(c.value).startswith("#") and str(c.value) != "#"], name
    names = [n for n in case.book.defined_names if n.startswith("Draft")]
    assert len(names) > 20 and not [n for n in names if "#REF" in case.book.defined_names[n].attr_text]


# The file before the first refresh

@pytest.fixture(scope="module")
def empty(tmp_path_factory):
    """As shipped: the formulas, the stored results, and those that LibreOffice calculates."""
    if not shutil.which("soffice"):
        pytest.skip("needs LibreOffice")
    path = tmp_path_factory.mktemp("shipped") / "book.xlsx"
    fill.write(path, {})
    return openpyxl.load_workbook(path), openpyxl.load_workbook(path, data_only=True), openpyxl.load_workbook(fill.calculate(path, path.parent), data_only=True)


def test_the_stored_results_are_what_the_formulas_give(empty):
    _, stored, calculated = empty
    for name in (*FIVE, "DraftCalc"):
        for row in stored[name].iter_rows():
            for c in row:
                got = calculated[name][c.coordinate].value
                assert (c.value if c.value != "" else None) == (got if got != "" else None), (name, c.coordinate, c.value, got)
        assert not [c.coordinate for row in calculated[name].iter_rows() for c in row if str(c.value).startswith("#") and c.value != "#"], name


def test_without_data_each_sheet_says_what_to_do(empty):
    book = empty[2]
    for name in FIVE:
        assert sum(NO_DATA in str(c.value) for row in book[name].iter_rows(max_row=8) for c in row) == 1, name
    ws = book["Draft"]
    assert not [c.coordinate for row in ws["O10:AD39"] for c in row if c.value not in (None, "")]
    assert not [c.coordinate for row in ws["C10:L39"] for c in row if c.column in (3, 8, 9, 10, 11, 12) and c.value not in (None, "")]


def test_the_yellow_cells(empty):
    book = empty[0]
    ws, defaults = book["Draft"], {"DraftRankPick": RANKS[0], "DraftPositionPick": "All", "DraftTeamsPick": 10, "DraftPlacePick": None, "DraftRoundsPick": 13, "DraftMinPick": 10, "DraftLongPick": "Yes", "DraftMostPick": 1}
    labels = {"DraftRankPick": "Rank by", "DraftPositionPick": "Position", "DraftTeamsPick": "Teams in league", "DraftPlacePick": "Your draft slot", "DraftRoundsPick": "Rounds",
              "DraftMinPick": "Smallest number of games", "DraftLongPick": "Hide when 10+ missed in a row", "DraftMostPick": "Most players from one NBA team"}
    yellow = {c.coordinate for row in ws.iter_rows() for c in row if c.fill.fgColor.rgb == "FFFFF6D6"}
    picks = {name: book.defined_names[name].attr_text.replace("$", "").split("!")[1] for name in defaults}
    for name, value in defaults.items():
        assert ws[picks[name]].value == value and ws.cell(ws[picks[name]].row - 1, ws[picks[name]].column).value == labels[name], name
    typed = {a.split("!")[1] for a in [*MINE, *GONE]}
    merged = {c.coordinate for area in ws.merged_cells.ranges for row in ws[area.coord] for c in row}
    assert yellow - merged == (set(picks.values()) | typed) - merged and not typed & merged and len(typed) == 166
    rules = [(rule, {ws.cell(r, c).coordinate for area in rule.sqref.ranges for r in range(area.min_row, area.max_row + 1) for c in range(area.min_col, area.max_col + 1)}) for rule in ws.data_validations.dataValidation]
    of = {a: rule for rule, inside in rules for a in inside}
    mine = {a.split("!")[1] for a in MINE}
    assert set(of) & typed == mine and set(of) >= set(picks.values())           # a list where others are typed could take its first name instead
    assert {(of[a].type, bool(of[a].showErrorMessage)) for a in mine} == {("list", False)}              # every other text is accepted as well
    assert "DraftNights" not in book.defined_names and book.defined_names["DraftDayPick"].attr_text.startswith("'Draft Nights'!")


def test_the_list_for_my_picks(found, empty):
    """Everybody on a team who is not gone, the best one by the expected score first: also who is hidden or not ranked."""
    rule = next(r for r in empty[0]["Draft"].data_validations.dataValidation if "C10" in r.sqref)
    name = rule.formula1.lstrip("=")
    for case in found.values():
        assert listed(case, name) == [p["player"] for p in case.x.to_pick], case.name
    x = found["my turn"].x
    assert {p["player_id"] for p in x.to_pick} - set(x.rank) and {p["player_id"] for p in x.to_pick} & x.hidden and any(x.expected[p["player_id"]] is None for p in x.to_pick)


def listed(case, name: str) -> list:
    """The values of a named list "first cell:INDEX(cells,count)"."""
    text = case.book.defined_names[name].attr_text if name in case.book.defined_names else name
    start, column, size = re.fullmatch(r"([^:]+):INDEX\(([^,]+),(.+)\)", text).groups()
    sheet, area = column.replace("$", "").replace("'", "").split("!")
    left, top, right, bottom = range_boundaries(area)
    values = [case.book[sheet].cell(r, left).value for r in range(top, bottom + 1)]
    while values and values[-1] in (None, ""):
        values.pop()
    assert left == right and start.replace("$", "").replace("'", "") == f"{sheet}!{area.split(':')[0]}" and size
    return values


def test_a_full_hd_screen_shows_all_columns(empty):
    """Also when Windows shows everything at 125%. The widths in the file, in characters of 7 pixels, include the margin."""
    ws, width = empty[0]["Draft"], {}
    for d in ws.column_dimensions.values():
        width |= {c: 0 if d.hidden else 7 * d.width for c in range(d.min, d.max + 1)}
    assert ws.sheet_view.zoomScale == 80 and sum(width.get(c, 64) for c in range(1, column_index_from_string("AD") + 1)) <= 1860


def test_start_says_where_to_type_the_names(empty):
    ws = empty[0]["Start"]
    about = next(str(ws.cell(c.row, 3).value) for row in ws.iter_rows(max_col=2) for c in row if c.value == "Draft")
    assert re.search(r"(four|4) other Draft sheets", about) and "names" in about, about


def test_two_links_select_the_cells_to_empty(empty):
    """For the next draft. In sight, because the rows down to the headings do not scroll."""
    ws = empty[0]["Draft"]
    links = {}
    for row in ws.iter_rows(max_row=FIRST - 1):
        for c in row:
            made = re.match(r'=HYPERLINK\("#([^"]+)"', str(c.value))
            if c.hyperlink or made:
                links[(made[1] if made else c.hyperlink.location).replace("'", "").replace("$", "")] = str(empty[2]["Draft"][c.coordinate].value)
    for area in ("Draft!C10:C25", "Draft!H10:L39"):
        assert "Delete" in links[area] and "click" in links[area].lower(), links


def test_nothing_names_a_yellow_cell_directly(empty):
    """Else Excel would change the formula when a person moves a name to another cell, or break it. The first and the last cell of
    a range count as well: Excel moves the end of the range with them."""
    book, links = empty[0], Links(empty[0], [])
    typed = {("Draft", *coordinate_to_tuple(a.split("!")[1])) for a in [*MINE, *GONE]}

    def direct(text: str, sheet: str, row: int = 1, column: int = 1) -> bool:
        moved = [links.moved(area, row, column) for area in links.of(text, sheet)]
        return any((area[0], *corner) in typed for area in moved for corner in ((area[1], area[2]), (area[3], area[4])))
    found = [name for name, text in links.names.items() if direct("=" + text, "")]
    for ws in book:
        found += [f"{ws.title}!{c.coordinate}" for row in ws.iter_rows() for c in row
                  if (text := str(getattr(c.value, "text", c.value))).startswith("=") and (ws.title == "Draft" or "Draft!" in text) and direct(text, ws.title, c.row, c.column)]
        found += [f"{ws.title}: list {rule.sqref}" for rule in ws.data_validations.dataValidation for text in (rule.formula1, rule.formula2) if text and direct("=" + text, ws.title)]
        found += [f"{ws.title}: marks {area.sqref}" for area in ws.conditional_formatting for rule in area.rules for text in rule.formula if direct("=" + text, ws.title)]
    assert not found, (len(found), found[:12])


def test_the_panes_and_the_order_of_the_sheets(empty):
    book = empty[0]
    assert book["Draft"].freeze_panes and int(re.sub("[A-Z]", "", book["Draft"].freeze_panes)) == FIRST
    names = book.sheetnames
    at = names.index("Fantasy")
    assert names[at + 1:at + 6] == list(FIVE) and book["DraftCalc"].sheet_state == "hidden"
    assert [book[n].sheet_properties.tabColor.rgb[2:] for n in FIVE] == ["2F5D9B", "D00000", "D00000", "D00000", "2F5D9B"]


# What is calculated again after a click

class Links:
    """Which cells read which. As Excel sees it: INDEX(cells,n) reads all the cells, and a name reads what its formula reads."""

    def __init__(self, book, sheets) -> None:
        self.names = {name: defined.attr_text for name, defined in book.defined_names.items()}
        self.reads, self.by_cell, self.areas, self.found = {}, {}, {}, {}
        for sheet in sheets:
            for row in book[sheet].iter_rows():
                for c in row:
                    text = str(getattr(c.value, "text", c.value))
                    if text.startswith("="):
                        self.reads[sheet, c.row, c.column] = areas = frozenset(self.moved(area, c.row, c.column) for area in self.of(text, sheet))
                        for area in areas:
                            one = area[1:3] == area[3:]
                            (self.by_cell if one else self.areas.setdefault(area[0], {})).setdefault(area[:3] if one else area, []).append((sheet, c.row, c.column))

    @staticmethod
    def moved(area: tuple, row: int, column: int) -> tuple:
        sheet, first, left, last, right, rows, columns = area
        down, over = (row - 1) * rows, (column - 1) * columns
        return sheet, first + down, left + over, last + down, right + over

    def of(self, text: str, sheet: str, name: bool = False) -> frozenset[tuple]:
        """The areas a formula reads: sheet, first row and column, last row and column, and whether they move with the cell."""
        if (text, sheet) not in self.found:
            areas, bare = set(), re.sub(r'"[^"]*"', '""', text)
            for quoted, plain, area in re.findall(r"(?:'([^']+)'!|(?<![\w.])(\w+)!|(?<![\w.!$:]))(\$?[A-Z]{1,3}\$?\d+(?::\$?[A-Z]{1,3}\$?\d+)?)(?![\w(\[])", bare):
                left, first, right, last = range_boundaries(area.replace("$", ""))
                # In a name, "Lists!$J1" means the row of the cell that uses it, counted from row 1
                free = [name and not re.search(sign, area) for sign in (r"\$\d", r"\$[A-Z]")]
                areas.add((quoted or plain or sheet, first, left, last, right, *free))
            for name in set(re.findall(r"(?<![\w!'\[.])[A-Z][A-Za-z0-9]*[a-z][A-Za-z0-9]*(?![\w!(\[])", bare)) & set(self.names):
                areas |= self.of(self.names[name], sheet, True)
            self.found[text, sheet] = frozenset(areas)
        return self.found[text, sheet]

    def after(self, name: str) -> set[tuple]:
        """Every cell that is calculated again when the cells of this name, or of this address, change."""
        done = set()
        (sheet, first, left, last, right, *_), = self.of(self.names.get(name, name), "")
        waiting = [(sheet, r, c) for r in range(first, last + 1) for c in range(left, right + 1)]
        areas = {s: dict(found) for s, found in self.areas.items()}
        while waiting:
            sheet, r, c = waiting.pop()
            hit = [area for area in areas.get(sheet, ()) if area[1] <= r <= area[3] and area[2] <= c <= area[4]]
            for cell in [*self.by_cell.get((sheet, r, c), ()), *(cell for area in hit for cell in areas[sheet].pop(area))]:
                if cell not in done:
                    done.add(cell)
                    waiting.append(cell)
        return done

    def cells(self, name: str) -> set[tuple]:
        return {(sheet, r, c) for sheet, first, left, last, right, *_ in self.of(self.names[name], "") for r in range(first, last + 1) for c in range(left, right + 1)}


@pytest.fixture(scope="module")
def links(empty):
    return Links(empty[0], [n for n in empty[0].sheetnames if n in (*FIVE, "DraftCalc", "Lists", "Fantasy", "FantasyCalc", "Start")])


STEADY = ("DraftRow", "DraftScore", "DraftTeamNo", "DraftPos", "DraftShare", "DraftPlaces", "DraftMost", "DraftReady", "DraftSeason", "DraftNote")
CHANGING = ("DraftLeft", "DraftFree", "DraftMineRow", "DraftTeamMine", "DraftTeamGone", "DraftHave")


@pytest.mark.parametrize("cell", ("Draft!$C$12", "Draft!$H$10", "Draft!$L$39"))
def test_a_typed_name_does_not_repeat_the_searches(links, cell):
    """During a live draft a pick comes every few seconds."""
    again = links.after(cell)
    for name in STEADY:
        assert not again & links.cells(name), name
    assert again & links.cells("DraftLeft") and again & links.cells("DraftTeamGone") and len(again) < 20_000
    keys = {area[:5] for area in links.of(links.names["NameKeys"], "")}
    beside = 16 if "$C$" in cell else 5             # names read out of the same range: all of my picks, or one row of the others
    assert 1 <= sum(bool(keys & links.reads[c]) for c in again) <= 5 * beside
    # Cells read again: 4.2 to 4.4 million. A search in a table such as PlayerSeasons would read ten thousand each time, and those of
    # all other names would add 1.7 million
    assert sum((area[3] - area[1] + 1) * (area[4] - area[2] + 1) for c in again for area in links.reads[c]) < 4_500_000


def test_what_the_views_use_does_not_depend_on_the_position_or_on_the_views(links):
    for name in STEADY + CHANGING:
        assert not links.after("DraftPositionPick") & links.cells(name) and not links.after("DraftDayPick") & links.cells(name), name
    assert {sheet for sheet, *_ in links.after("DraftDayPick")} == {"Draft Nights"} and {sheet for sheet, *_ in links.after("DraftPositionPick")} <= {"Draft", "DraftCalc"}


def test_only_the_nights_read_the_clock(empty):
    """Excel calculates everything that depends on TODAY() again after every click, on every sheet."""
    clock = {name for name in (*FIVE, "DraftCalc") for row in empty[0][name].iter_rows() for c in row if "TODAY(" in str(getattr(c.value, "text", c.value))}
    assert clock == {"Draft Nights"}
