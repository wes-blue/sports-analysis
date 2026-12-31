"""The parts of the published file: complete, consistent, free of data and of personal details."""

import base64
import io
import re
import shutil
import struct
import zipfile

import pytest

from nbaworkbook import FILE_NAME, VERSION
from nbaworkbook.__main__ import build
from nbaworkbook.package import section
from nbaworkbook.queries import ORDER, PIPELINE, TEXT, queries
from nbaworkbook.sheets import SHEETS, names

DELIVERED = PIPELINE.parents[1] / "30-Deliverables" / FILE_NAME
# Functions that Excel 2019 has
CLASSIC = set("""ABS AND AVERAGEIFS CHOOSE COLUMN COLUMNS COUNT COUNTA COUNTIF COUNTIFS EXACT FIND IF IFERROR INDEX INT ISNA ISNUMBER LARGE LEFT LEN LOOKUP LOWER MATCH MAX
    MID MIN MMULT MOD MONTH N NA NOT OR RIGHT ROUND ROUNDUP ROW ROWS SEARCH SMALL SUBSTITUTE SUBTOTAL SUM SUMIF SUMIFS SUMPRODUCT
    TEXT TODAY TRIM UPPER VALUE""".split()) | {".MAXIFS", ".TEXTJOIN", ".UNICHAR", ".UNICODE"}       # in the file: _xlfn.MAXIFS


@pytest.fixture(scope="session")
def file(tmp_path_factory):
    path = tmp_path_factory.mktemp("package") / FILE_NAME
    build(path)
    return path


@pytest.fixture(scope="session")
def parts(file):
    with zipfile.ZipFile(file) as z:
        assert z.testzip() is None
        return {n: z.read(n) for n in z.namelist()}


def mashup(parts) -> list[bytes]:
    xml = parts["customXml/item1.xml"].decode("utf-16")
    stream = base64.b64decode(re.search(r">([A-Za-z0-9+/=]+)</DataMashup>", xml).group(1))
    assert stream[:4] == b"\0" * 4
    blocks, at = [], 4
    while at < len(stream):
        size = struct.unpack_from("<I", stream, at)[0]
        blocks.append(stream[at + 4:at + 4 + size])
        at += 4 + size
    assert at == len(stream) and len(blocks) == 4
    return blocks


def test_the_file_holds_the_query_texts(parts):
    package, permissions, metadata, bindings = mashup(parts)
    with zipfile.ZipFile(io.BytesIO(package)) as z:
        assert z.read("Formulas/Section1.m").decode() == section(queries())
    assert bindings == b"" and b"<FirewallEnabled>true" in permissions
    for name in ORDER:
        assert f"Section1/{name}<".encode() in metadata


def test_every_query_has_its_sheet_table_and_connection(parts):
    text = {n: b.decode("utf-8") for n, b in parts.items() if not n.startswith("customXml/item1")}
    book, tables = text["xl/workbook.xml"], {}
    for n, xml in text.items():
        if n.startswith("xl/tables/table"):
            tables[re.search(r' name="(\w+)"', xml).group(1)] = (n, xml)
    assert sorted(tables) == sorted(ORDER)
    sheets = re.findall(r'<sheet name="([^"]+)"', book)
    for k, q in enumerate(queries(), start=1):
        n, xml = tables[q.name]
        assert 'tableType="queryTable"' in xml
        assert re.findall(r'uniqueName="\d+" name="([^"]+)"', xml) == q.columns
        assert f"queryTable{k}.xml" in text[f"xl/tables/_rels/{n.rsplit('/', 1)[1]}.rels"]
        assert re.findall(r'queryTableField id="\d+" name="([^"]+)"', text[f"xl/queryTables/queryTable{k}.xml"]) == q.columns
        assert f'connectionId="{k}"' in text[f"xl/queryTables/queryTable{k}.xml"]
        assert f'<connection id="{k}" keepAlive="1" name="Query - {q.name}"' in text["xl/connections.xml"]
        assert re.search(rf'name="ExternalData_{k}" localSheetId="{sheets.index(q.name)}" hidden="1">{q.name}!\$A\$1:', book)
    listed = set(re.findall(r'PartName="/([^"]+)"', text["[Content_Types].xml"]))
    assert listed <= set(parts)
    assert {n for n in parts if n.endswith(".xml") and n not in ("[Content_Types].xml", "customXml/item1.xml")} == listed


def test_formulas_name_only_columns_and_names_that_exist(parts):
    columns = {q.name: q.columns for q in queries()}
    book = parts["xl/workbook.xml"].decode()
    names = set(re.findall(r'<definedName name="(\w+)"', book))
    # Cells, conditional formats and lists to pick from
    formulas = [f for n, b in parts.items() if n.startswith("xl/worksheets/sheet") for f in re.findall(r"<f(?:ormula1?)?(?: [^>]*)?>(.*?)</f", b.decode())]
    assert len(formulas) > 1500
    for f in set(formulas) | set(re.findall(r"<definedName [^>]*>([^<]*)<", book)):
        for table, column in re.findall(r"(\w+)\[([^\]]+)\]", f):
            assert column in ("#Data", "#Headers") or column in columns[table], f
        bare = re.sub(r'&quot;.*?&quot;|"[^"]*"|\x27[^\x27]+\x27!|\w+\[[^\]]+\]|\w+!', " ", f)
        assert {w for w in re.findall(r"([A-Z.]+)\(", bare)} <= CLASSIC, f
        assert {w for w in re.findall(r"\b[A-Z][a-z]\w+\b", bare)} <= names, f


def test_colors_and_lists_to_pick_from_hold_simple_formulas(parts):
    """Excel may repair the file and drop the rule when a conditional format or a dropdown joins the results of functions to a
    range, as in INDEX(...):INDEX(...), or holds an array in braces or a table. A name for such a formula is fine."""
    found = {"cfRule": 0, "dataValidation": 0}
    for n, b in parts.items():
        if not n.startswith("xl/worksheets/sheet"):
            continue
        for kind, inside in re.findall(r"<(cfRule|dataValidation) [^>]*[^/]>(.*?)</\1>", b.decode(), re.S):
            for formula in re.findall(r"<formula[12]?>(.*?)</formula", inside, re.S):
                found[kind] += 1
                bare = re.sub(r"\$?[A-Z]{1,3}\$?\d+:\$?[A-Z]{1,3}\$?\d+(?![\w(.])", " ", re.sub(r"\"[^\"]*\"|&quot;.*?&quot;|\x27[^\x27]+\x27!", " ", formula))
                assert not re.search(r"[:{}\[\]]", bare), (n, kind, formula)
    assert found["cfRule"] > 100 and found["dataValidation"] > 200


def test_an_empty_result_is_a_text(parts):
    """An empty number is not a valid cell."""
    cells = [c for n, b in parts.items() if n.startswith("xl/worksheets/sheet") for c in re.findall(r"<c ([^>]*)><f[ >][^<]*</f><v></v>", b.decode())]
    assert len(cells) > 5000 and all(' t="str"' in c for c in cells)
    # Sorting on two sheets, a key for each name of the data, and three steps for each cell to type a name in
    typed = sum(len(t.cells) for sheet in SHEETS for t in sheet.typed)
    assert typed == 1 + 2 + 16 + 12 + 3 + 1 + 16 + 150 + 16 + 150
    assert sum(b.count(b'<f t="array"') for b in parts.values()) == 120 + names.ACTIVE + names.EVERYONE + 3 * typed


def test_no_data_and_no_personal_details_inside(file, parts):
    # Without the sheets of the draft about 1,310,000. Draft, DraftCalc and the 166 cells for names on Lists need about 320,000, the four views 70,000
    assert file.stat().st_size < 1_800_000
    for n, b in parts.items():
        if n.startswith("xl/worksheets/sheet") and b"<tableParts" in b:
            assert re.findall(rb'<row r="(\d+)"', b) == [b"1"], n
    core, app = parts["docProps/core.xml"].decode(), parts["docProps/app.xml"].decode()
    assert f"<dc:title>NBA-Analysis {VERSION}</dc:title>" in core
    assert re.findall(r"<(?:dc:creator|cp:lastModifiedBy)>([^<]*)<", core) == ["NBA-Analysis"] * 2
    assert "<Company></Company>" in app or "Company" not in app
    package, *rest = mashup(parts)
    with zipfile.ZipFile(io.BytesIO(package)) as z:
        everything = b"".join([*parts.values(), *rest, *(z.read(n) for n in z.namelist())])
    assert not re.search(rb"/home/|/Users/|[A-Za-z]:\\\\|@[a-z]+\.(com|org)", everything)
    assert set(re.findall(rb"github(?:usercontent)?\.com/([\w-]+)", everything)) <= {b"wes-blue", b"sportsdataverse"}


def test_the_same_input_gives_the_same_file(file, tmp_path):
    build(tmp_path / "again.xlsx")
    assert (tmp_path / "again.xlsx").read_bytes() == file.read_bytes()


def test_the_delivered_workbook_is_what_this_code_builds(parts):
    with zipfile.ZipFile(DELIVERED) as z:
        assert {n: z.read(n) for n in z.namelist()} == parts


def test_a_second_scoring_set_is_carried_along(tmp_path):
    """The column names come from the published files, so a rebuilt workbook has the new set at once."""
    pipeline = tmp_path / "nba-pipeline"
    shutil.copytree(PIPELINE / "config", pipeline / "config")
    shutil.copytree(PIPELINE / "data", pipeline / "data")
    files = [(pipeline / "data" / f"{n}.csv", "_pg") for n in ("player_seasons", "player_form", "defense_by_position")]
    for f, end in files + [(f, "") for f in (pipeline / "data" / "player_games").iterdir()]:
        head, rest = f.read_text(encoding="utf-8").split("\n", 1)
        f.write_text(f"{head},fp_My_League{end}\n{rest}", encoding="utf-8")
    scoring = pipeline / "config" / "fantasy_scoring.csv"
    scoring.write_text("\n".join(f"{line},{'My_League' if i == 0 else 1}" for i, line in enumerate(scoring.read_text(encoding="utf-8").splitlines())), encoding="utf-8")
    build(tmp_path / "two.xlsx", pipeline=pipeline)
    with zipfile.ZipFile(tmp_path / "two.xlsx") as z:
        assert any(b'name="fp_My_League"' in z.read(n) for n in z.namelist() if n.startswith("xl/tables/table"))
        lists = max((n for n in z.namelist() if n.startswith("xl/worksheets/sheet")), key=lambda n: int(re.search(r"\d+", n).group()))
        assert b"<v>My_League</v>" in z.read(lists)                             # the last sheet has the list to pick from
    assert TEXT.isdisjoint({"fp_My_League", "fp_My_League_pg"})
