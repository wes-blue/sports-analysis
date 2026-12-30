"""The one look of all tabs that people read (D-072): one palette, readable texts, no white, the same row of links."""

from __future__ import annotations

import html
import re
from datetime import datetime

import pytest

from nflpipe import one_workbook as book, palette, tab_names
from nflpipe.config import load_config
from nflpipe.export_xlsx import col_letter
from test_one_screens import NFL

CODE = NFL / "03-pipeline" / "nflpipe"
LETTERS = {col_letter(c): c for c in range(1, 60)}


def light(color: str) -> float:
    """Relative luminance as WCAG 2 defines it, written down again."""
    channel = lambda x: x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(int(color[-6:][i:i + 2], 16) / 255) for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    high, low = sorted((light(a), light(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.fixture(scope="module")
def parts() -> dict[str, str]:
    made = book.build_parts(load_config(NFL / "02-config"), None)
    return {n: v if isinstance(v, str) else v.decode("utf-8", "ignore") for n, v in made.items()}


@pytest.fixture(scope="module")
def sheets(parts) -> dict[str, str]:
    return {n: parts[f"xl/worksheets/sheet{i}.xml"] for n, i in re.findall(r'<sheet name="([^"]+)" sheetId="(\d+)"', parts["xl/workbook.xml"])}


@pytest.fixture(scope="module")
def looks(parts) -> tuple[list[dict], list[dict]]:
    """The cell styles and the conditional ones: text color, fill, and so on."""
    xml = parts["xl/styles.xml"]
    items = lambda many, one: re.findall(rf"<{one}(?: [^>]*)?/>|<{one}(?: [^>]*[^/])?>.*?</{one}>", re.search(rf"<{many}[ >].*?</{many}>", xml, re.S)[0], re.S)
    color = lambda x, tag: (re.search(rf'<{tag} rgb="FF(\w+)"', x) or [None, None])[1]
    fonts, fills, borders = items("fonts", "font"), items("fills", "fill"), items("borders", "border")
    cells = []
    for x in items("cellXfs", "xf"):
        font, fill, border = (int(re.search(rf'{k}Id="(\d+)"', x)[1]) for k in ("font", "fill", "border"))
        cells.append({"text": color(fonts[font], "color"), "fill": color(fills[fill], "fgColor"), "lines": set(re.findall(r'<color rgb="FF(\w+)"', borders[border])), "size": float(re.search(r'<sz val="([\d.]+)"', fonts[font])[1]),
                      "open": 'locked="0"' in x})
    return cells, [{"text": color(re.sub("<border>.*</border>", "", x), "color"), "fill": color(x, "bgColor"), "bold": "<b/>" in x} for x in items("dxfs", "dxf")]


def cells_of(sheet: str) -> dict[tuple[int, int], int]:
    return {(int(r), LETTERS[a]): int(s) for a, r, s in re.findall(r'<c r="([A-Z]+)(\d+)" s="(\d+)"', sheet)}


def test_the_palette_is_readable():
    for text, fills in palette.PAIRS.items():
        for fill in fills:
            assert contrast(text, fill) >= 4.5, (text, fill)
            assert abs(contrast(text, fill) - palette.contrast(text, fill)) < 1e-9
    assert contrast(palette.PAGE, "FFFFFF") > 1.2        # the page is not white


def test_every_cell_is_readable_and_nothing_is_white(sheets, looks):
    cells, conditions = looks
    for tab in tab_names.ORDER:
        sheet = sheets[tab]
        used = cells_of(sheet)
        assert len(used) == len(re.findall("<c ", sheet)), f"{tab}: a cell without a style"
        for look in set(used.values()):
            x = cells[look]
            assert x["fill"], f"{tab}: style {look} has no fill, so it is white"
            assert x["fill"] != "FFFFFF" and "FFFFFF" not in x["lines"], (tab, look)
            assert contrast(x["text"], x["fill"]) >= 4.5, (tab, x)
        # Empty cells, to the right and below: the look of their column, for all columns. A row must not bring its own
        columns = re.findall(r'<col min="(\d+)" max="(\d+)"[^>]*? style="(\d+)"', sheet)
        assert len(columns) == len(re.findall("<col ", sheet))
        assert [int(a) for a, _, _ in columns] == [1, *(int(b) + 1 for _, b, _ in columns[:-1])] and columns[-1][1] == "16384"
        assert {cells[int(s)]["fill"] for *_, s in columns} == {palette.PAGE[1:]}
        assert not re.search(r"<row [^>]*(customFormat| s=)", sheet)
        written = {(int(r), LETTERS[a]) for a, r in re.findall(r'<c r="([A-Z]+)(\d+)"[^>]*[^/]>', sheet)}
        # Conditional formats: the text on the new fill, or on each fill that it can meet
        for areas, body in re.findall(r'<conditionalFormatting sqref="([^"]+)">(.*?)</conditionalFormatting>', sheet, re.S):
            under = set()
            for area in areas.split():
                a, first, b, last = re.fullmatch(r"([A-Z]+)(\d+)(?::([A-Z]+)(\d+))?", area).groups()
                under |= {used[r, c] for r in range(int(first), int(last or first) + 1) for c in range(LETTERS[a], LETTERS[b or a] + 1) if (r, c) in written}
            for n in re.findall(r'dxfId="(\d+)"', body):
                x = conditions[int(n)]
                assert x["fill"] != "FFFFFF"
                for s in under:
                    text, fill = x["text"] or cells[s]["text"], x["fill"] or cells[s]["fill"]
                    assert text == fill or contrast(text, fill) >= 4.5, (tab, areas, text, fill)          # the same color: hidden on purpose (Props Team, the team that is not shown)
            assert "FFFFFF" not in body


def test_yellow_is_only_for_cells_to_fill_in(sheets, looks):
    cells, conditions = looks
    yellow, edge = {palette.INPUT[1:], palette.INPUT_2[1:]}, palette.INPUT_EDGE[1:]
    for tab in tab_names.ORDER:
        merged = set()
        for a, r, b in re.findall(r'<mergeCell ref="([A-Z]+)(\d+):([A-Z]+)', sheets[tab]):
            if cells[cells_of(sheets[tab])[int(r), LETTERS[a]]]["open"]:
                merged |= {(int(r), c) for c in range(LETTERS[a], LETTERS[b] + 1)}
        for at, s in cells_of(sheets[tab]).items():
            if "<sheetProtection" in sheets[tab]:        # My Scoring is open as a whole
                assert (cells[s]["fill"] in yellow) == (cells[s]["open"] or at in merged), (tab, at)
            assert cells[s]["fill"] not in yellow or cells[s]["lines"] == {edge}, (tab, at)
    assert not [x for x in conditions if x["fill"] in yellow]


def test_the_tabs_with_the_tables_keep_their_look(sheets, looks):
    for tab in book.DATA_TABS:
        assert not re.search(r"<col [^>]*style=", sheets[tab]) and {looks[0][s]["fill"] for s in cells_of(sheets[tab]).values()}.isdisjoint({palette.PAGE[1:], palette.CARD[1:]})


def test_colors_come_from_the_palette():
    """No color is written down anywhere else, apart from those of the sheet tabs."""
    for path in (CODE / "one_screens.py", CODE / "one_workbook.py", *sorted((CODE / "nba_tabs").glob("*.py"))):
        text = "\n".join(line for line in path.read_text(encoding="utf-8").splitlines() if "tab=" not in line and "tab:" not in line)
        found = [x for x in re.findall(r'"#?(?:FF)?([0-9A-Fa-f]{6})"', text) if not x.isdigit()]
        assert set(found) <= ({"1B1B1B"} if path.name == "one_workbook.py" else set()), path.name       # the text of the tabs with the tables


def test_the_charts_stand_on_a_card_in_the_same_colors(parts):
    known = {v[1:] for k, v in vars(palette).items() if k.isupper() and isinstance(v, str)}
    charts = [v for n, v in parts.items() if re.fullmatch(r"xl/charts/chart\d+\.xml", n)]
    assert len(charts) >= 5
    for x in charts:
        colors = set(re.findall(r'<a:srgbClr val="(\w+)"', x))
        assert colors <= known, colors - known
        assert re.search(rf'</c:chart><c:spPr><a:solidFill><a:srgbClr val="{palette.CARD[1:]}"/>', x)


def test_every_tab_is_one_click_away(parts, sheets, looks):
    """The tabs of one_screens.py, My Scoring, Glossary and Checks: one cell for each link, wide enough for its words (Calibri 9: a digit
    of the default font is 7 pixels wide, a letter of the links 5.2 on average and at most 6). The words may stand on two lines: the
    row has room for them, and the look breaks lines."""
    strings = ["".join(re.findall(r"<t[^>]*>([^<]*)</t>", x)) for x in re.findall(r"<si>(.*?)</si>", parts["xl/sharedStrings.xml"], re.S)]
    styles = re.findall(r"<xf [^>]*?(?:/>|>.*?</xf>)", re.search(r"<cellXfs.*?</cellXfs>", parts["xl/styles.xml"], re.S)[0], re.S)
    for tab in (tab_names.HOME, tab_names.MATCHUP, tab_names.BETS, tab_names.PROPS_ONE, tab_names.HISTORY, tab_names.SCORING, tab_names.GLOSSARY, tab_names.CHECKS):
        sheet = sheets[tab]
        width = {}
        for a, b, w, rest in re.findall(r'<col min="(\d+)" max="(\d+)" width="([\d.]+)"([^>]*)', sheet):
            width |= {c: 0 if "hidden" in rest else float(w) for c in range(int(a), min(int(b), 60) + 1)}
        shown = {a: html.unescape(strings[int(n)]) for a, n in re.findall(r'<c r="([A-Z]+)1" s="\d+" t="s"><v>(\d+)</v>', sheet) if a != "B"}
        assert list(shown.values()) == list(tab_names.NAVIGATION), tab
        targets = dict(re.findall(r"""<hyperlink ref="([A-Z]+)1" location="'([^"]+)'!""", sheet))
        assert targets == {a: t for a, t in shown.items() if t != tab}
        at = {a: int(s) for a, s in re.findall(r'<c r="([A-Z]+)1" s="(\d+)"', sheet)}
        for a, text in shown.items():
            fits = lambda words: width[LETTERS[a]] * 7 + 5 >= len(words) * 5.4 + 4
            if not fits(text):
                assert "wrapText" in styles[at[a]] and float(re.search(r'<row r="1" ht="([\d.]+)"', sheet)[1]) >= 2 * 9 * 1.35, (tab, text)
                assert any(fits(text[:i]) and fits(text[i + 1:]) for i in range(len(text)) if text[i] == " "), (tab, text)


def test_the_version_name_follows_the_rule_and_is_inside_the_file(parts):
    """D-074: <Project-Title>-<Major>.<Minor, 3 digits>.<Bugfix, 2 digits>.<yyyymmdd>, the same in the file name and in the file."""
    name = re.fullmatch(r"NFL-Analysis-[1-9]\d*\.\d{3}\.\d{2}\.(\d{8})", book.TITLE)
    assert name and datetime.strptime(name[1], "%Y%m%d")
    assert f"<dc:title>{book.TITLE}</dc:title>" in parts["docProps/core.xml"]
    assert f"Version: {book.TITLE}" in "".join(v for k, v in parts.items() if k.endswith(".xml") and isinstance(v, str) and k.startswith("xl/"))
