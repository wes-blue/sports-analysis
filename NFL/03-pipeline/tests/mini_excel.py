"""A small formula calculator for the tests of the sheet Compare, so that they need no Excel and no LibreOffice.

It knows only the functions and operators those formulas use and stops with ``NotImplementedError`` at anything else. The
rules are Excel's: an empty cell equals both "" and 0, text compares without case, COUNTIFS and AVERAGEIFS skip empty cells,
LARGE beyond the end is ``#NUM!``, and a formula whose result is an empty cell shows 0.
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


class ExcelError(Exception):
    """An error value such as #DIV/0!; ``args[0]`` is its text."""


class Package:
    """The cells, tables and names of an .xlsx file, read from its XML."""

    def __init__(self, path: Path) -> None:
        with zipfile.ZipFile(path) as z:
            self.parts = {n: z.read(n) for n in z.namelist()}
        strings = ["".join(t.text or "" for t in si.iter(NS + "t")) for si in ElementTree.fromstring(self.parts["xl/sharedStrings.xml"])]
        book = ElementTree.fromstring(self.parts["xl/workbook.xml"])
        target = {r.get("Id"): r.get("Target") for r in ElementTree.fromstring(self.parts["xl/_rels/workbook.xml.rels"])}
        self.sheets = {s.get("name"): "xl/" + target[s.get(REL_ID)] for s in book.iter(NS + "sheet")}
        self.names = {d.get("name"): d.text for d in book.iter(NS + "definedName") if not d.get("localSheetId")}
        self.values: dict[str, dict[str, object]] = {}          # sheet: cell: stored value (constants and cached results)
        self.formulas: dict[str, dict[str, str]] = {}
        for sheet, part in self.sheets.items():
            values, formulas = self.values.setdefault(sheet, {}), self.formulas.setdefault(sheet, {})
            for c in ElementTree.fromstring(self.parts[part]).iter(NS + "c"):
                f, v, kind = c.find(NS + "f"), c.find(NS + "v"), c.get("t")
                if f is not None:
                    formulas[c.get("r")] = f.text
                if v is not None:
                    text = v.text or ""
                    values[c.get("r")] = (strings[int(text)] if kind == "s" else text if kind in ("str", "e") else text == "1" if kind == "b"
                                          else float(text))
        self.columns: dict[str, dict[str, list]] = {}           # table: column: its cells
        for sheet, part in self.sheets.items():
            for n, data in self.parts.items():
                if re.fullmatch(r"xl/tables/table\d+\.xml", n):
                    t = ElementTree.fromstring(data)
                    if t.get("name") == sheet:                  # in this workbook a table's sheet has its name
                        last = int(re.fullmatch(r"A1:[A-Z]+(\d+)", t.get("ref")).group(1))
                        self.columns[sheet] = {
                            col.get("name"): [self.values[sheet].get(f"{letters(i)}{r}") for r in range(2, last + 1)]
                            for i, col in enumerate(t.iter(NS + "tableColumn"), start=1)}


def letters(n: int) -> str:
    out = ""
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


TOKEN = re.compile(r"""\s*(?:(?P<text>"(?:[^"]|"")*")|(?P<number>\d+(?:\.\d+)?)|(?P<column>[A-Za-z]+\[[^\[\]]+\])
    |(?P<cell>(?:[A-Za-z]+!)?\$?[A-Z]{1,2}\$?\d+(?::\$?[A-Z]{1,2}\$?\d+)?)(?![A-Za-z(])|(?P<name>[A-Za-z_][A-Za-z_.0-9]*)
    |(?P<op><>|<=|>=|[-+*&=<>(),]))""", re.X)


def tokens(formula: str) -> list[tuple[str, str]]:
    out, pos = [], 0
    while pos < len(formula):
        m = TOKEN.match(formula, pos)
        if not m:
            raise SyntaxError(f"cannot read {formula[pos:pos + 30]!r} in {formula!r}")
        out.append((m.lastgroup, m.group(m.lastgroup)))
        pos = m.end()
    return out


def number(v) -> float:
    if v is None:
        return 0.0
    if isinstance(v, (bool, int, float)):
        return float(v)
    try:
        return float(v)
    except ValueError:
        raise ExcelError("#VALUE!") from None


def shown(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(v).upper()
    return f"{v:.15g}" if isinstance(v, (int, float)) else v


def is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def equal(a, b) -> bool:
    if a is None or b is None:
        return (a or b) in (None, "", 0) and not isinstance(a or b, bool)
    if isinstance(a, str) and isinstance(b, str):
        return a.lower() == b.lower()
    return type(a) is bool and type(b) is bool and a == b or is_number(a) and is_number(b) and a == b


def order(a, b) -> int:
    a, b = 0.0 if a is None else a, 0.0 if b is None else b
    if not (is_number(a) and is_number(b)):
        raise NotImplementedError(f"comparing {a!r} with {b!r}")
    return (a > b) - (a < b)


BINARY = {
    "=": equal, "<>": lambda a, b: not equal(a, b), "<": lambda a, b: order(a, b) < 0, ">": lambda a, b: order(a, b) > 0,
    "<=": lambda a, b: order(a, b) <= 0, ">=": lambda a, b: order(a, b) >= 0, "&": lambda a, b: shown(a) + shown(b),
    "+": lambda a, b: number(a) + number(b), "-": lambda a, b: number(a) - number(b), "*": lambda a, b: number(a) * number(b),
}
LEVELS = (("=", "<>", "<", ">", "<=", ">="), ("&",), ("+", "-"), ("*",))


def spread(op, a, b):
    """An operator over scalars or whole columns."""
    if isinstance(a, list) or isinstance(b, list):
        n = len(a) if isinstance(a, list) else len(b)
        a, b = (x if isinstance(x, list) else [x] * n for x in (a, b))
        assert len(a) == len(b)
        return [op(x, y) for x, y in zip(a, b)]
    return op(a, b)


def criterion(c):
    """The test a COUNTIFS or AVERAGEIFS criterion stands for."""
    if is_number(c):
        return lambda v: is_number(v) and v == c
    if not isinstance(c, str) or not c:
        raise NotImplementedError(f"criterion {c!r}")
    m = re.match(r"(<=|>=|<>|<|>|=)(.*)", c)
    if m:
        op, limit = m.group(1), float(m.group(2))
        return lambda v: is_number(v) and BINARY[op](v, limit)
    pattern = re.compile("".join(".*" if x == "*" else "." if x == "?" else re.escape(x) for x in c), re.I | re.S)
    return lambda v: isinstance(v, str) and pattern.fullmatch(v) is not None


def matching(args) -> list[int]:
    keep = range(len(args[0]))
    for column, c in zip(args[::2], args[1::2]):
        test = criterion(c)
        keep = [i for i in keep if test(column[i])]
    return list(keep)


class Calculator:
    """Calculates cells of a Package from its formulas, never from the stored results."""

    def __init__(self, package: Package) -> None:
        self.p = package
        self.cache: dict[tuple[str, str], object] = {}
        self.functions_used: set[str] = set()

    def cell(self, sheet: str, ref: str):
        """The value of a cell; an error value is raised as ExcelError."""
        key = (sheet, ref)
        if key not in self.cache:
            formula = self.p.formulas[sheet].get(ref)
            if formula is None:
                self.cache[key] = self.p.values[sheet].get(ref)
            else:
                self.cache[key] = RecursionError(f"{sheet}!{ref} refers to itself")
                try:
                    v = self.formula(formula, sheet)
                    self.cache[key] = 0.0 if v is None else v
                except ExcelError as exc:
                    self.cache[key] = exc
        v = self.cache[key]
        if isinstance(v, Exception):
            raise v
        return v

    def sheet(self, sheet: str) -> dict[str, object]:
        """Every formula cell's value; an error value as its text."""
        out = {}
        for ref in self.p.formulas[sheet]:
            try:
                out[ref] = self.cell(sheet, ref)
            except ExcelError as exc:
                out[ref] = exc.args[0]
        return out

    def formula(self, text: str, sheet: str):
        toks, end = tokens(text), object()
        pos = 0

        def peek():
            return toks[pos] if pos < len(toks) else (end, end)

        def take(value=None):
            nonlocal pos
            kind, v = toks[pos]
            if value is not None and v != value:
                raise SyntaxError(f"expected {value!r}, found {v!r} in {text!r}")
            pos += 1
            return kind, v

        # The parser gives a function without arguments per expression, so that IF and IFERROR calculate only what they need.
        def binary(level: int):
            if level == len(LEVELS):
                return unary()
            left = binary(level + 1)
            while peek()[0] == "op" and peek()[1] in LEVELS[level]:
                op = BINARY[take()[1]]
                left = (lambda op, a, b: lambda: spread(op, a(), b()))(op, left, binary(level + 1))
            return left

        def unary():
            kind, v = take()
            if kind == "text":
                return lambda: v[1:-1].replace('""', '"')
            if kind == "number":
                return lambda: float(v)
            if kind == "column":
                table, column = v[:-1].split("[")
                return lambda: self.p.columns[table][column]
            if kind == "cell":
                return lambda: self.reference(v, sheet)
            if (kind, v) == ("op", "("):
                inner = binary(0)
                take(")")
                return inner
            if kind == "name" and peek() == ("op", "("):
                take("(")
                args = []
                while peek() != ("op", ")"):
                    args.append(binary(0))
                    if peek() == ("op", ","):
                        take(",")
                take(")")
                self.functions_used.add(v)
                return lambda: getattr(self, "f_" + v.lower(), self.unknown(v))(*args)
            if kind == "name":
                return lambda: self.reference(self.p.names[v], "")
            raise SyntaxError(f"unexpected {v!r} in {text!r}")

        result = binary(0)
        if pos != len(toks):
            raise SyntaxError(f"unread text after {toks[:pos][-3:]} in {text!r}")
        return result()

    def reference(self, ref: str, sheet: str):
        if "[" in ref:
            table, column = ref[:-1].split("[")
            return self.p.columns[table][column]
        if "!" in ref:
            sheet, ref = ref.split("!")
        ref = ref.replace("$", "")
        if ":" not in ref:
            return self.cell(sheet, ref)
        (c1, r1), (c2, r2) = (re.fullmatch(r"([A-Z]+)(\d+)", x).groups() for x in ref.split(":"))
        assert c1 == c2, "only one-column ranges are used"
        return [self.cell(sheet, f"{c1}{r}") for r in range(int(r1), int(r2) + 1)]

    @staticmethod
    def unknown(name):
        def stop(*_):
            raise NotImplementedError(f"function {name}")
        return stop

    # -- the functions; arguments are the parser's zero-argument functions
    def f_if(self, test, yes, no):
        return yes() if number(test()) else no()

    def f_iferror(self, value, otherwise):
        try:
            return value()
        except ExcelError:
            return otherwise()

    def f_and(self, *args):
        return all([bool(number(a())) for a in args])          # a list: Excel calculates every argument

    def f_or(self, *args):
        return any([bool(number(a())) for a in args])

    def f_not(self, a):
        return not number(a())

    def f_na(self):
        raise ExcelError("#N/A")

    def f_isnumber(self, a):
        try:
            return is_number(a())
        except ExcelError:
            return False

    def f_count(self, a):
        return float(sum(map(is_number, a())))

    def f_max(self, *args):
        return max((v for a in args for v in self.many(a()) if is_number(v)), default=0.0)

    def f_min(self, *args):
        return min((v for a in args for v in self.many(a()) if is_number(v)), default=0.0)

    @staticmethod
    def many(v):
        return v if isinstance(v, list) else [v]

    def f_sumproduct(self, a):
        return float(sum(v for v in self.many(a()) if is_number(v)))

    def f_large(self, a, k):
        values = sorted(filter(is_number, self.many(a())), reverse=True)
        k = int(number(k()))
        if not 1 <= k <= len(values):
            raise ExcelError("#NUM!")
        return values[k - 1]

    def f_index(self, a, k):
        values, k = a(), int(number(k()))
        if k == 0:
            return values
        if not 1 <= k <= len(values):
            raise ExcelError("#REF!")
        return values[k - 1]

    def f_match(self, value, a, mode):
        assert number(mode()) == 0, "only exact matches are used"
        value = value()
        for i, v in enumerate(a(), start=1):
            if v is not None and value is not None and equal(v, value):
                return float(i)
        raise ExcelError("#N/A")

    def f_countifs(self, *args):
        return float(len(matching([a() for a in args])))

    def f_averageifs(self, column, *args):
        column = column()
        found = [column[i] for i in matching([a() for a in args]) if is_number(column[i])]
        if not found:
            raise ExcelError("#DIV/0!")
        return sum(found) / len(found)
