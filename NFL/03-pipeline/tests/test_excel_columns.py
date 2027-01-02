"""No formula of the workbook gives a column to something that takes one value, unless Excel calculates arrays there.

Excel then silently takes the cell in the row of the formula (implicit intersection): no error, only wrong numbers.
LibreOffice, which runs the other tests, calculates the whole column, so it hides the mistake.

The file is written without array marks, and Excel 365 reads such formulas as Excel 2019 does, with implicit intersection:
https://support.microsoft.com/en-us/office/implicit-intersection-operator-ce3be07b-0101-4450-a24e-c1c999be2b34

What is allowed:

* A plain range where Office takes one. RANGES below is a part of Microsoft's list in [MS-OI29500], Part 1 Section 18.17.2:
  "Implicit intersection is performed on all arguments to functions except for those that allow a range."
  https://learn.microsoft.com/en-us/openspecs/office_standards/ms-oi29500/c45b0396-bc38-4fd6-abf7-9782b7d6f926
  An argument that takes a range does not calculate one: SUM(ROUND(column,0)) and SMALL(column*2,1) are mistakes.
* Calculating with ranges directly in SUMPRODUCT, which "does not have to be array-entered by using Ctrl+Shift+Enter":
  https://learn.microsoft.com/en-us/office/vba/excel/concepts/excel-performance/excel-tips-for-optimizing-performance-obstructions
  It ends at the next function that takes a range: SUMPRODUCT(SMALL(ROUND(column,0),1)) is a mistake.

Everything else is refused, also what people report to work (INDEX(column*2,0), LOOKUP(2,1/(column=x)), AGGREGATE(14,6,...),
MMULT): Microsoft's pages do not promise it without Ctrl+Shift+Enter, and the workbook does not need it.
"""

from __future__ import annotations

import html
import re
from pathlib import Path

import pytest
from openpyxl.formula.tokenizer import Token, Tokenizer

from nflpipe import one_workbook
from nflpipe.config import load_config

NFL = Path(__file__).resolve().parents[2]
ALL, ODD, EVEN = range(99), range(1, 99, 2), range(0, 99, 2)
# The arguments that take a range, counted from 0. Left out although Microsoft lists them: IFERROR, N and T, because they
# hand on a range or its first cell. SUMPRODUCT is not on the list, but takes arrays only.
RANGES = {
    **dict.fromkeys(("SUM", "MIN", "MAX", "COUNT", "COUNTA", "AVERAGE", "MEDIAN", "AND", "OR", "ROW", "ROWS", "COLUMN", "COLUMNS"), ALL),
    "INDEX": [0], "MATCH": [1], "SMALL": [0], "LARGE": [0], "COUNTIF": [0], "SUMIF": [0, 2],
    "COUNTIFS": EVEN, "SUMIFS": [0, *ODD], "AVERAGEIFS": [0, *ODD], "SUMPRODUCT": ALL,
    "CHOOSE": range(1, 99),
}
NEVER = ("IF", "IFERROR", "CHOOSE")  # one value at a time, even in SUMPRODUCT


class Reader:
    """Reads one formula. `faults`: what Excel would calculate for one row only. `wide`: the result has many values."""

    def __init__(self, formula: str, wide_names: frozenset[str] = frozenset()) -> None:
        self.tokens = [t for t in Tokenizer("=" + formula.lstrip("=")).items if t.type != Token.WSPACE]
        self.at, self.names, self.faults = 0, wide_names, []
        self.wide = self.expression(False)[0]
        assert self.at == len(self.tokens), formula

    def many(self, text: str) -> bool:
        """Whether a reference, or a name, is more than one cell."""
        text = text.split("!")[-1]
        if "[" in text:
            inside = text[text.index("["):]
            one_row = inside.startswith("[@") or re.search(r"#(Headers|Totals|This Row)\]", inside)
            return not one_row or "]:[" in inside
        ends = text.replace("$", "").upper().split(":")
        if len(ends) == 2:
            return ends[0] != ends[1] or not re.fullmatch(r"[A-Z]+\d+", ends[0])
        return text.upper() in self.names

    def expression(self, arrays: bool) -> tuple[bool, str]:
        """Up to the next comma or closing bracket. `arrays`: it stands directly in SUMPRODUCT."""
        wide, operators, text = False, False, ""
        while self.at < len(self.tokens):
            t = self.tokens[self.at]
            if t.type == Token.SEP or t.subtype == Token.CLOSE:
                break
            self.at += 1
            text += t.value
            if t.subtype == Token.OPEN:
                if t.type == Token.ARRAY:
                    wide = True
                    while self.tokens[self.at].type != Token.ARRAY:
                        text += self.tokens[self.at].value
                        self.at += 1
                    inner = ""
                elif t.type == Token.FUNC:
                    before, _, name = t.value[:-1].rpartition(":")  # the reader gives "A1:INDEX(" and ":INDEX(" in one piece
                    many, inner = self.function(name.upper(), arrays)
                    wide |= many or before != "" or t.value.startswith(":")
                else:
                    many, inner = self.expression(arrays)
                    wide |= many
                text += inner + self.tokens[self.at].value
                self.at += 1  # the closing bracket
            elif t.type in (Token.OP_IN, Token.OP_PRE, Token.OP_POST):
                if t.value == ":":
                    wide = True
                else:
                    operators = True
            elif t.type == Token.OPERAND and t.subtype == Token.RANGE:
                wide |= self.many(t.value) or t.value.startswith(":") or t.value.endswith(":")
        if wide and operators and not arrays:
            self.faults.append(f"calculates with a column: {text}")
        return wide, text

    def function(self, name: str, arrays: bool) -> tuple[bool, str]:
        takes, wide, texts = RANGES.get(name, ()), False, []
        while True:
            i = len(texts)
            many, text = self.expression(name == "SUMPRODUCT" or arrays and i not in takes)
            texts.append(text)
            if many and i not in takes:
                wide = True
                if not arrays or name in NEVER:
                    self.faults.append(f"{name} gets a column: {text}")
            elif many and name in ("ROW", "COLUMN", "CHOOSE"):
                wide = True  # one number for each row or column; CHOOSE hands on the range
            if self.at >= len(self.tokens) or self.tokens[self.at].type != Token.SEP:
                break
            self.at += 1
        if name == "INDEX":  # row or column 0, or left out between commas: all of them
            wide |= any(x in ("", "0") for x in texts[1:])
        return wide, ",".join(texts)


def faults(formula: str, wide_names: frozenset[str] = frozenset(), one_value: bool = True) -> list[str]:
    """`one_value`: false for a name, the list of a data validation or a chart, whose result may be a range."""
    read = Reader(formula, wide_names)
    return read.faults + ["a column in one cell"] * (read.wide and one_value)


@pytest.mark.parametrize("formula", [
    "SUMPRODUCT(SMALL(1E3*(T[a]<>B1)+ROUND(T[b],0),1))",  # the pattern that listed wrong players in the NBA workbook
    "SUMPRODUCT(SMALL(MOD(T[a],7),1))",
    "SUMPRODUCT(MAX(LEN(T[a])))",
    "SUMPRODUCT(LARGE((T[a]=B1)*T[b],1))",
    "SUMPRODUCT(IF(T[a]=B1,T[b],0))",
    "SUMPRODUCT(IFERROR(T[a],0))",
    "MATCH(1,(T[a]=B1)*(T[b]=B2),0)",
    "MATCH(1,INDEX((T[a]=B1)*(T[b]=B2),0),0)",
    "LOOKUP(2,1/(T[a]=B1),T[b])",
    "AGGREGATE(14,6,T[a]/(T[b]=B1),1)",
    "INDEX(T[a],MATCH(T[b],T[c],0))",
    "INDEX(T[a],0)",
    "ROUND(INDEX(T[#Data],0,2),1)",
    "ROUND(INDEX(T[[a]:[c]],2,),1)",
    "SUM(ROUND(T[a],0))", "SUM(T[a]*2)", "SUM(-A1:A9)", "SUM(A1:A9%)", "OR(A1:A9=B1)", "AND(A1:A9>0)", "MAX(ABS(A1:A9))", "MIN(INT(A1:A9))",
    "LEFT(A1:A9,1)", "A1:A9&B1", "ROUND(B:B,0)", "ROUND(3:3,0)", "ROUND('My tab'!$A$1:$A$9,0)",
    "COUNTIFS(T[a],T[b])", "SUMIF(T[a],A1:A9,T[b])", "SUM(COUNTIF(A1:A9,A1:A9))",
    "IF(A1:A9>1,1,0)", "IF(A1,T[a],0)", "ISNUMBER(T[a])", "N(T[a])",
    "ROUND(Names,0)", "Names", "names+1", "T[a]", "A1:A9", "ROW(A1:A9)", "SMALL(T[a],ROW(A1:A9))", "CHOOSE(B1,T[a],T[b])", "CHOOSE(A1:A9,1,2)",
    "SUM({1,2}*A1)",
    "ABS(INDEX(T[a],1):INDEX(T[a],B1))", "SUM(INDEX(T[a],1):INDEX(T[a],B1)*2)", "ABS(A1:INDEX(T[a],B1))",
])
def test_a_column_where_excel_takes_one_value_is_found(formula):
    assert faults(formula, frozenset({"NAMES"}))


@pytest.mark.parametrize("formula", [
    "SUMPRODUCT(ROUND(T[a],0)*(T[b]>1))",
    "SUMPRODUCT(--(ABS(T[a]-T[b])>0.004))",
    "SUMPRODUCT(MOD((ROW(T[a])-ROW(T[[#Headers],[a]]))^3,7))",
    "SUMPRODUCT(SUMIF(T[a],B1:B9,T[b]),D1:D9)",
    "SUMPRODUCT(T[a]*(T[b]=MAX(T[b])))",
    "SUMIFS(T[a],T[b],ROUND(B1,0))+COUNTIFS(INDEX(Names,1):INDEX(Names,B1),1)",
    "ROUND(INDEX(Names,2),0)", "ROUND(INDEX(T[[a]:[c]],2,B1),0)",
    "ROUND(AVERAGEIFS(T[a],T[b],\"<=\"&B1),1)", "IF(MATCH(B1,T[a],0)>ROWS(T[a])/2,\"A1:A9\",'My tab'!$A$1)",
    "SUM(CHOOSE(B1,T[a],T[b]))", "COUNTIF('My tab'!$A$3:INDEX('My tab'!$A$3:$A$9,MIN(5,B1)),\">=\"&B1)",
    "T[[#Headers],[a]]&A1:A1", "SMALL(A1:A9,ROW()-3)", "ROUND(OneCell,0)",
])
def test_what_excel_does_calculate_is_accepted(formula):
    assert not faults(formula, frozenset({"NAMES"}))


def test_an_array_result_behind_a_name_is_accepted_but_not_what_it_calculates():
    assert not faults("INDEX(T[a],1):INDEX(T[a],B1)", one_value=False)
    assert faults("ROUND(T[a],0)", one_value=False)


CELL = re.compile(r'<c r="([A-Z]+\d+)"[^>]*><f([^>]*)>([^<]*)</f>')
RULE = re.compile(r"<(conditionalFormatting|dataValidation)\b([^>]*[^/>])>(.*?)</\1>", re.S)
STRINGS = re.compile(r'("(?:[^"]|"")*")')
ROWS = re.compile(r"(?<![\w.\[])(\$?[A-Z]{1,3}\$?)(\d+)(?![\w(.])")


def shape(formula: str) -> str:
    """The formula with its row numbers counted from 1 in the order met, so that a filled-down formula is read once."""
    seen: dict[str, int] = {}
    parts = STRINGS.split(formula)
    return "".join('""' if p.startswith('"') else ROWS.sub(lambda m: m[1] + str(seen.setdefault(m[2], len(seen) + 1)), p) for p in parts)


@pytest.fixture(scope="module")
def formulas() -> dict[str, list[tuple[str, str]]]:
    """Every formula of the built workbook, by kind: where it stands and its text."""
    built = {k: v if isinstance(v, str) else v.decode("utf-8", "ignore") for k, v in one_workbook.build_parts(load_config(NFL / "02-config"), None).items()}
    book = built["xl/workbook.xml"]
    links = dict(re.findall(r'<Relationship Id="([^"]+)"[^>]*Target="/?(?:xl/)?([^"]+)"', built["xl/_rels/workbook.xml.rels"]))
    tabs = {"xl/" + links[rid]: html.unescape(n) for n, rid in re.findall(r'<sheet name="([^"]+)"[^>]*r:id="([^"]+)"', book)}
    assert len(tabs) == book.count("<sheet ") == sum(k.startswith("xl/worksheets/sheet") for k in built)
    found: dict[str, list[tuple[str, str]]] = {"cell": [], "format": [], "validation": [], "name": [], "column": [], "chart": []}
    for part, text in built.items():
        if part in tabs:
            cells = CELL.findall(text)
            assert len(cells) == len(re.findall(r"<f[ >]", text)), part
            assert not any(marks for _, marks, _ in cells), f"{part}: an array or shared formula needs its own rule"
            found["cell"] += [(f"{tabs[part]}!{cell}", html.unescape(f)) for cell, _, f in cells]
            rules = [(kind, attributes, f) for kind, attributes, inside in RULE.findall(text) for f in re.findall(r"<formula[12]?>([^<]*)<", inside)]
            assert len(rules) == len(re.findall(r"<formula[12]?>", text)), part
            for kind, attributes, f in rules:
                where = tabs[part] + "!" + re.search(r'sqref="([^ "]+)', attributes)[1]
                found["format" if kind[0] == "c" else "validation"].append((where, html.unescape(f)))
        else:
            found["column"] += [(part, html.unescape(f)) for f in re.findall(r"<calculatedColumnFormula[^>]*>([^<]*)<", text)]
            found["chart"] += [(part, html.unescape(f)) for f in re.findall(r"<c:f>([^<]*)<", text)]
    found["name"] = [(html.unescape(n), html.unescape(f)) for n, f in re.findall(r'<definedName name="([^"]+)"[^>]*>([^<]*)<', book)]
    return found


# On a present tab, so left as they are: MATCH(TRUE,INDEX(column="",0),0). H15 showed the right game in Excel, because INDEX
# takes an array, but Microsoft's pages do not say so. Nothing may be added here.
KNOWN = {
    f"cell Checks!{cell}: calculates with a column: TeamGames[{column}]=\"\"" for cell, column in (("H14", "points_for"), ("H15", "fp_dst"))
}


def hits(formulas: dict[str, list[tuple[str, str]]]) -> list[str]:
    names, wide = {n.upper(): f for n, f in formulas["name"]}, frozenset()
    while True:  # a name can refer to a name
        more = frozenset(n for n, f in names.items() if Reader(f, wide).wide)
        if more == wide:
            break
        wide = more
    read: dict[tuple[str, bool], list[str]] = {}
    out = []
    for kind, listed in formulas.items():
        one_value = kind in ("cell", "format", "column")
        for where, f in listed:
            key = shape(f), one_value
            if key not in read:
                read[key] = faults(f, wide, one_value)
            out += [f"{kind} {where}: {fault} | {f}" for fault in dict.fromkeys(read[key])]
    return out


def test_no_formula_of_the_workbook_silently_gets_one_row_of_a_column(formulas):
    counts = {kind: len(listed) for kind, listed in formulas.items()}
    assert counts["cell"] > 100_000 and counts["name"] > 400 and counts["format"] > 250 and counts["validation"] > 80, counts
    found = {h.split(" | ")[0]: h for h in hits(formulas)}
    assert KNOWN <= found.keys(), "corrected: take it out of KNOWN"
    wrong = [h for where, h in found.items() if where not in KNOWN]
    assert not wrong, f"{len(wrong)} formulas, first: " + "\n".join(wrong[:20])


def test_the_check_reaches_every_kind_of_formula(formulas):
    """The NBA pattern, planted in each kind of place, is found."""
    bad = "SUMPRODUCT(SMALL(1E3*(PlayerGames[season]<>1)+ROUND(PlayerGames[week],0),1))"
    for kind in formulas:
        assert any(h.startswith(f"{kind} planted: ") for h in hits({**{k: [] for k in formulas}, kind: [("planted", bad)]})), kind
