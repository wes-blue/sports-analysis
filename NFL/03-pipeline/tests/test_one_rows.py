"""Rows and lines of the tables (D-073): which rows are highlighted, bold lines between groups of columns, light ones between rows."""

from __future__ import annotations

import html
import re

import pytest

from nflpipe import palette, tab_names
from test_one_look import LETTERS, cells_of, contrast, looks, parts, sheets  # noqa: F401 (fixtures)

ROW, BOLD, EDGE = palette.ROW_LINE[1:], palette.COLUMN_LINE[1:], palette.INPUT_EDGE[1:]
LIGHT, STRONG = ({a[1:]: b[1:] for a, b in x.items()} for x in (palette.LIGHT, palette.STRONG))
CARD = palette.CARD[1:]


@pytest.fixture(scope="module")
def drawn(parts, sheets, looks):
    """Tab: cell: its fill and its lines as {side: (style, color)}."""
    xml = parts["xl/styles.xml"]
    borders = re.findall(r"<border>.*?</border>", re.search(r"<borders.*?</borders>", xml, re.S)[0], re.S)
    ids = [int(x) for x in re.findall(r'borderId="(\d+)"', re.search(r"<cellXfs.*?</cellXfs>", xml, re.S)[0])]
    lines = [{side: (style, color) for side, style, color in re.findall(r'<(\w+) style="(\w+)"><color rgb="FF(\w+)"/>', x)} for x in borders]
    return {tab: {at: (looks[0][s]["fill"], lines[ids[s]]) for at, s in cells_of(sheets[tab]).items()} for tab in tab_names.ORDER}


@pytest.fixture(scope="module")
def said(parts, sheets):
    """The text or the formula of a cell."""
    strings = [html.unescape("".join(re.findall(r"<t[^>]*>([^<]*)</t>", x))) for x in re.findall(r"<si>.*?</si>", parts["xl/sharedStrings.xml"], re.S)]

    def read(tab: str, cell: str) -> str:
        head, body = re.search(rf'<c r="{cell}"([^>]*[^/>])>(.*?)</c>', sheets[tab], re.S).groups()
        formula, value = re.search(r"<f[^>]*>(.*?)</f>", body, re.S), re.search(r"<v>(.*?)</v>", body)
        return html.unescape(formula[1]) if formula else strings[int(value[1])] if 't="s"' in head else value[1]
    return read


def highlighted(sheet: dict, rows, column: str) -> set[int]:
    return {r for r in rows if sheet[r, LETTERS[column]][0] in {STRONG[CARD], LIGHT[CARD]}}


@pytest.mark.parametrize("tab, rows, last, high", [
    (tab_names.PROPS_ONE, range(27, 37), "I", {28: "All games", 32: "Against", 35: "Last 5 games"}),
    (tab_names.PROPS_ONE, range(39, 42), "E", {40: "This season"}),
    (tab_names.MATCHUP, range(17, 29), "I", {17: "This game", 22: "Last 5 games", 24: "Since"}),
    (tab_names.MATCHUP, range(68, 80), "I", {68: "This game", 73: "Last 5 games", 75: "Since"}),
])
def test_the_highlighted_rows(drawn, said, tab, rows, last, high):
    sheet = drawn[tab]
    assert highlighted(sheet, rows, "B") == set(high) == highlighted(sheet, rows, last)
    for r, label in high.items():
        assert label in said(tab, f"B{r}")
    if tab == tab_names.MATCHUP:                         # all the way across, in darker shades of blue and brown
        for r in rows:
            away, home = palette.AWAY_TINT[1:], palette.HOME_TINT[1:]
            assert [sheet[r, LETTERS[c]][0] for c in "CDEFGH"] == ([STRONG[away], STRONG[home]] if r in high else [away, home]) * 3


@pytest.mark.parametrize("first, last, middle, right, groups", [(12, 34, "H", None, 4), (40, 72, "H", "M", 4), (79, 107, "H", "M", 5)])
def test_team_strengths_starts_again_below_each_group(drawn, first, last, middle, right, groups):
    """One shade for every highlighted row, and the names of the groups darker than all of them."""
    sheet, step, names = drawn[tab_names.STRENGTHS], 0, 0
    for r in range(first, last + 1):
        fill = sheet[r, LETTERS[middle]][0]
        if fill == palette.HEAD[1:]:
            step, names = 0, names + 1
            continue
        expected = [CARD, LIGHT[CARD]][step % 2]
        assert fill == expected and (right is None or sheet[r, LETTERS[right]][0] == expected), r
        assert sheet[r, LETTERS["G"]][0] == [palette.AWAY_TINT[1:], LIGHT[palette.AWAY_TINT[1:]]][step % 2], r
        step += 1
    assert names == groups


CUTS = [                                                 # tab, first row of the headings, last row, columns with a bold line on their left, all columns
    (tab_names.HOME, 31, 46, "EGI", "BI"), (tab_names.MATCHUP, 7, 13, "C", "BI"), (tab_names.MATCHUP, 15, 28, "CEGI", "BI"), (tab_names.MATCHUP, 30, 39, "CDG", "BI"),
    (tab_names.MATCHUP, 41, 46, "CEGI", "BI"), (tab_names.MATCHUP, 49, 64, "CF", "BH"), (tab_names.MATCHUP, 66, 79, "CEGI", "BI"), (tab_names.MATCHUP, 82, 93, "CEGI", "BI"),
    (tab_names.MATCHUP, 98, 119, "CEGI", "BI"), (tab_names.STRENGTHS, 11, 34, "HI", "BN"), (tab_names.STRENGTHS, 38, 72, "HIM", "DM"), (tab_names.STRENGTHS, 77, 107, "HIM", "DM"),
    (tab_names.BETS, 10, 12, "GK", "BO"), (tab_names.BETS, 25, 30, "DGM", "BO"), (tab_names.BETS, 40, 57, "EGKM", "BO"), (tab_names.BETS, 61, 72, "GK", "BO"),
    (tab_names.BETS, 77, 97, "EGK", "BO"), (tab_names.PROPS_ONE, 25, 36, "CEGI", "BI"), (tab_names.PROPS_ONE, 38, 41, "CF", "BF"), (tab_names.PROPS_ONE, 43, 63, "DFI", "BI"),
    (tab_names.PROPS_ONE, 65, 72, "DFI", "BI"), (tab_names.PROPS_TEAM, 7, 24, "EGIL", "BP"), (tab_names.HISTORY, 23, 33, "DG", "BI"), (tab_names.HISTORY, 38, 52, "DEG", "BI"),
    (tab_names.FANTASY, 8, 30, "IO", "GP"), (tab_names.FANTASY, 34, 53, "HO", "GY"), (tab_names.FANTASY, 60, 76, "IO", "GP"), (tab_names.SCORING, 7, 10, "C", "BI"),
    (tab_names.SCORING, 14, 17, "EG", "BI"), (tab_names.GLOSSARY, 4, 24, "C", "BI"), (tab_names.CHECKS, 4, 16, "CFH", "BI"), (tab_names.CHECKS, 19, 22, "C", "BI"),
    (tab_names.CHECKS, 25, 29, "C", "BI"), (tab_names.MILESTONES, 9, 19, "CH", "BH"), (tab_names.MILESTONES, 9, 19, "IKO", "IO"), (tab_names.MILESTONES, 46, 52, "DJ", "BS"),
    (tab_names.MILESTONES, 68, 84, "DJ", "BS"), (tab_names.MILESTONES, 9, 91, "WXZ", ("U", "AA"))]


@pytest.mark.parametrize("tab, head, last, cuts, columns", CUTS)
def test_bold_lines_between_groups_of_columns(drawn, tab, head, last, cuts, columns):
    sheet = drawn[tab]
    for r in range(head, last + 1):
        for c in range(LETTERS[columns[0]], LETTERS[columns[1]] + 1):
            left = sheet.get((r, c), (None, {}))[1].get("left")
            if tab == tab_names.FANTASY and c == LETTERS["O"] and left is None:                           # before the weeks, whose number changes: the line of the column on their left
                left = sheet[r, c - 1][1].get("right")
            if c in {LETTERS[x] for x in cuts}:
                assert left == ("medium", BOLD), (r, c)
            elif sheet.get((r, c), (None,))[0] not in {palette.INPUT[1:], palette.INPUT_2[1:]} and tab != tab_names.PROPS_TEAM:
                assert left is None, (r, c)


def test_lines_between_rows_are_light(drawn):
    """Not one dark line between two rows. The end of a table on the tabs with thin column lines has a thick one."""
    wide = {tab_names.PROPS_LIST, tab_names.FORM, tab_names.TRENDS}
    for tab, sheet in drawn.items():
        found = {line for _, lines in sheet.values() for side, line in lines.items() if side in ("top", "bottom")}
        assert found <= {("thin", ROW), ("thin", palette.PAGE[1:]), ("thin", palette.GRID[1:]), ("thin", EDGE), *([("medium", BOLD)] if tab in wide else [])}, tab
        assert ("thin", ROW) in found, tab
    assert contrast(ROW, palette.CARD) < 2.5 < contrast(BOLD, palette.CARD)
    for tab, head, last, _, (a, b) in CUTS:              # every row of a table has its line
        for r in range(last - 2, last + 1):
            for c in range(LETTERS[a], LETTERS[b] + 1):
                fill, lines = drawn[tab].get((r, c), (None, {}))
                if tab == tab_names.FANTASY and c >= LETTERS["O"] and fill == palette.PAGE[1:]:
                    continue                             # the weeks: a condition draws as many as there are
                assert fill is None or lines.get("bottom") == ("thin", EDGE if fill in {palette.INPUT[1:], palette.INPUT_2[1:]} else ROW), (tab, r, c)


def test_two_yellows_on_neighbouring_rows(drawn):
    yellow = {palette.INPUT[1:], palette.INPUT_2[1:]}
    pairs = set()
    for tab, sheet in drawn.items():
        for (r, c), (fill, _) in sheet.items():
            below = sheet.get((r + 1, c), (None,))[0]
            if fill in yellow and below in yellow:
                assert fill != below or tab == tab_names.PROPS_TEAM and r >= 9, (tab, r, c)
                pairs.add(tab)
    assert pairs >= {tab_names.PROPS_LIST, tab_names.PROPS_TEAM, tab_names.MILESTONES, tab_names.TRENDS, tab_names.FANTASY, tab_names.DRAFT, tab_names.DRAFT_BOARD, tab_names.SCORING, tab_names.STRENGTHS}
    # The rows of one player have one color, the next player has the other
    for first in (9, 34):
        colors = [drawn[tab_names.PROPS_TEAM][first + i, LETTERS["F"]][0] for i in range(16)]
        assert colors == [palette.INPUT_2[1:] if player % 2 else palette.INPUT[1:] for player in (0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7)]


def test_two_greens_and_two_reds_on_checks(drawn, sheets, looks):
    column = [drawn[tab_names.CHECKS][r, 2][0] for r in range(5, 17)]
    assert column == [palette.GOOD[1:], palette.GOOD_2[1:]] * 6
    rules = re.findall(r'<conditionalFormatting sqref="B5:B16">(.*?)</conditionalFormatting>', sheets[tab_names.CHECKS], re.S)
    found = sorted((int(p), looks[1][int(d)]["fill"], html.unescape(f)) for x in rules for d, p, f in re.findall(r'dxfId="(\d+)" priority="(\d+)"[^>]*><formula>(.*?)</formula>', x))
    assert [fill for _, fill, _ in found] == [palette.BAD_2[1:], palette.BAD[1:]]
    assert "MOD(ROW(),2)=0" in found[0][2] and "MOD" not in found[1][2]                                   # the first row, 5, is a light one


def test_unused_rows_of_lists_stay_clean(sheets, parts):
    """The rule that covers them comes before all others and draws no line and no stripe."""
    dxfs = re.findall(r"<dxf>.*?</dxf>", parts["xl/styles.xml"], re.S)
    for tab, areas in {tab_names.HOME: ["B32:I47"], tab_names.MATCHUP: ["B84:I94", "B100:I125"], tab_names.PROPS_ONE: ["B44:I63", "B66:I91"], tab_names.BETS: ["B26:O30", "B78:O103"],
                       tab_names.HISTORY: ["B24:I35", "K24:N35", "B39:I60", "K39:N60"]}.items():
        rules = [(int(p), ref, int(d), f) for ref, body in re.findall(r'<conditionalFormatting sqref="([^"]+)">(.*?)</conditionalFormatting>', sheets[tab], re.S)
                 for d, p, f in re.findall(r'dxfId="(\d+)" priority="(\d+)"[^>]*><formula>(.*?)</formula>', body)]
        cover = sorted(x for x in rules if re.fullmatch(r'\$B\d+=(""|&quot;&quot;)', x[3]))
        assert {ref for _, ref, _, _ in cover} == set(areas), tab
        assert max(p for p, *_ in cover) < min(p for p, ref, d, f in rules if (p, ref, d, f) not in cover and not ref.startswith("B2:"))      # row 2 is the dark bar
        for *_, d, _ in cover:
            assert set(re.findall(r'rgb="FF(\w+)"', dxfs[d])) == {palette.PAGE[1:]}


def test_the_headings_of_player_form_say_total(parts):
    """What the headings are chosen from; test_nba_player.py reads the headings themselves."""
    strings = re.findall(r"<t[^>]*>([^<]*)</t>", parts["xl/sharedStrings.xml"])
    assert {"Total yds", "Total TD"} <= set(strings) and not {"Yards", "TD"} & set(strings)
