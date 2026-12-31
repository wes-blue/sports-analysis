"""The names of the tabs: as the owner approved them (D-071), in one place in the code, and everywhere the same in the workbook."""

from __future__ import annotations

import ast
import html
import re
import subprocess
import sys

import pytest

from nflpipe import one_workbook as book, tab_names
from nflpipe.config import load_config
from test_one_screens import NFL

CODE = NFL / "03-pipeline" / "nflpipe"
OLD = r"NBA|Player Props|(?<!Team )\bMatchup\b|(?<!12 )\bPlayers'?!"


@pytest.fixture(scope="module")
def parts() -> dict[str, str]:
    made = book.build_parts(load_config(NFL / "02-config"), None)
    return {n: v if isinstance(v, str) else v.decode("utf-8", "ignore") for n, v in made.items()}


@pytest.fixture(scope="module")
def sheets(parts) -> dict[str, str]:
    """Tab: its XML, with the texts in place of their numbers."""
    strings = ["".join(re.findall(r"<t[^>]*>([^<]*)</t>", x)) for x in re.findall(r"<si>(.*?)</si>", parts["xl/sharedStrings.xml"], re.S)]
    show = lambda x: re.sub(r't="s"><v>(\d+)</v>', lambda m: f't="s"><v>{strings[int(m[1])]}</v>', x)
    return {n: show(parts[f"xl/worksheets/sheet{i}.xml"]) for n, i in re.findall(r'<sheet name="([^"]+)" sheetId="(\d+)"', parts["xl/workbook.xml"])}


def cell(sheet: str, ref: str) -> str:
    return html.unescape("".join(re.findall(r"<(?:v|t)[^>]*>([^<]*)<", re.search(rf'<c r="{ref}"[^>]*>(.*?)</c>', sheet, re.S)[1])))


def links(sheet: str) -> dict[str, str]:
    return {ref: html.unescape(tab) for ref, tab in re.findall(r"""<hyperlink ref="([A-Z]+\d+)" location="'([^"]+)'!""", sheet)}


def test_the_approved_order_and_colors(sheets):
    assert list(sheets)[:17] == ["Home", "Team Matchup", "Team Strengths", "Game Bets", "Props 1 Player", "Props 12 Players", "Props Team", "Player Milestones", "Player History", "Player Form", "Trend Charts",
                                 "My Fantasy Team", "Draft Day", "Draft Board", "My Scoring", "Glossary", "Checks"] == list(tab_names.ORDER)
    assert list(sheets)[17:23] == book.DATA_TABS
    for group in tab_names.GROUPS:
        assert {re.search(r'<tabColor rgb="(\w+)"', sheets[t])[1] for t in group.tabs} == {group.color}
    assert len({g.color for g in tab_names.GROUPS} | {tab_names.HOME_COLOR, tab_names.DATA_COLOR}) == 7
    assert all(len(t) <= 24 and not re.search(r"['\[\]:*?/\\]", t) for t in tab_names.ORDER)


def test_no_old_name_is_left(parts, sheets):
    seen = {**{f"part {n}": v for n, v in parts.items()}, **sheets}
    found = {n: re.findall(rf".{{0,40}}(?:{OLD}).{{0,40}}", v)[:3] for n, v in seen.items() if re.search(OLD, v)}
    assert not found


def test_every_tab_says_what_it_is_and_leads_to_home_and_its_group(sheets):
    for tab in tab_names.ORDER:
        title = cell(sheets[tab], "B1")
        assert title.startswith(tab) and title.removeprefix(tab).strip() in tab_names.QUESTIONS[tab]
        targets = links(sheets[tab])
        full = {tab_names.DRAFT, tab_names.DRAFT_BOARD} if tab == tab_names.SCORING else set()            # row 1 there has one cell for each tab of NAVIGATION, and no room for the draft
        near = {t for ref, t in targets.items() if re.fullmatch(r"[A-Z]+[12]", ref)}
        assert near >= {tab_names.HOME, *tab_names.mates(tab)} - {tab} - {tab_names.GLOSSARY, tab_names.CHECKS} - full, tab
        assert set(targets.values()) <= set(tab_names.ORDER)
        for ref, target in targets.items():
            if re.fullmatch(r"[A-Z]+[12]", ref):
                assert cell(sheets[tab], ref) == target


def test_home_lists_every_tab_with_its_question(sheets):
    home, seen = sheets[tab_names.HOME], []
    at = {t: ref for ref, t in links(home).items() if ref[0] == "B"}
    for group in tab_names.GROUPS:
        first = int(at[group.tabs[0]][1:])
        assert cell(home, f"B{first - 1}") == group.name
        for r, tab in enumerate(group.tabs, first):
            assert at[tab] == f"B{r}" and cell(home, f"B{r}") == f"{tab}  →" and cell(home, f"C{r}") == tab_names.QUESTIONS[tab][0]
            seen.append(tab)
    assert seen == list(tab_names.ORDER[1:]) and len({q for q, _ in tab_names.QUESTIONS.values()}) == len(tab_names.ORDER)


def test_the_names_stand_in_one_place_in_the_code():
    """``Home`` and ``Lists`` are also other words there, so they are left out."""
    names = [t for t in (*tab_names.ORDER, tab_names.PLAYER_LISTS) if t != tab_names.HOME]
    for path in (*CODE.glob("one_*.py"), *(CODE / "nba_tabs").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        told = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef)) and n.body and isinstance(n.body[0], ast.Expr)}
        texts = [(n.lineno, n.value) for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in told]
        found = [(path.name, line, t) for line, text in texts for t in names if re.search(rf"\b{t}\b", text)]
        assert [f for f in found if f[2] != tab_names.SCORING or f[0] != "one_workbook.py"] == []
        assert len(found) <= 1                           # the queries say "My Scoring"; query_text puts the name there


def test_a_new_name_is_one_line(tmp_path):
    """Every name changed in ``tab_names.py`` alone: no formula, link or text keeps an old one."""
    code = (CODE / "tab_names.py").read_text(encoding="utf-8")
    old = [t for t in tab_names.ORDER if t not in (tab_names.HOME, tab_names.CHECKS)]
    for i, t in enumerate(old):
        assert code.count(f'"{t}"') == 1, t
        code = code.replace(f'"{t}"', f'"Tab no {i}"')
    script = f"""
import re, sys, types
sys.path.insert(0, {str(CODE.parent)!r})
import nflpipe
new = types.ModuleType("nflpipe.tab_names")
exec(compile(open({str(tmp_path / "new.py")!r}, encoding="utf-8").read(), "new.py", "exec"), new.__dict__)
sys.modules["nflpipe.tab_names"] = nflpipe.tab_names = new
from pathlib import Path
from nflpipe import one_workbook as book
from nflpipe.config import load_config
for name, part in book.build_parts(load_config(Path({str(NFL / "02-config")!r})), None).items():
    text = part if isinstance(part, str) else part.decode("utf-8", "ignore")
    for t in {old!r}:
        for m in re.finditer(rf"\\b{{t}}\\b", text):
            print(name, text[max(0, m.start() - 40):m.end() + 40])
print("built")
"""
    (tmp_path / "new.py").write_text(code, encoding="utf-8")
    seen = subprocess.run([sys.executable, "-c", script], check=True, capture_output=True, text=True, timeout=600).stdout.splitlines()
    assert seen == ["built"]
