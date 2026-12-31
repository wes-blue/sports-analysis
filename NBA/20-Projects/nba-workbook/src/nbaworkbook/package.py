"""Adds the Power Query parts to a workbook written by XlsxWriter, which cannot write them itself.

The parts are the ones Excel writes for a query loaded to a table: the queries in one DataMashup package
(MS-QDEFF), a connection, a query table and a hidden name for each table. The structure is that of the NFL
refresh workbook, which was tested in desktop Excel. No permission data is included: Excel asks and writes its own.
"""

from __future__ import annotations

import base64
import io
import re
import struct
import uuid
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from xlsxwriter.utility import xl_col_to_name

from .queries import DATES, TEXT, WHOLE, Query

XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "application/vnd.openxmlformats-officedocument."
ZIP_DATE = (1980, 1, 1, 0, 0, 0)
_BOM_XML = '\ufeff<?xml version="1.0" encoding="utf-8"?>'
_XSD = 'xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
PACKAGE = (f'{_BOM_XML}<Package {_XSD}><Version>2.159.229.0</Version><MinVersion>2.21.0.0</MinVersion>'
           '<Culture>en-US</Culture></Package>')
PACKAGE_TYPES = (f'{_BOM_XML}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                 '<Default Extension="xml" ContentType="text/xml" /><Default Extension="m" ContentType="application/x-ms-m" /></Types>')
PERMISSIONS = (f'{_BOM_XML}<PermissionList {_XSD}><CanEvaluateFuturePackages>false</CanEvaluateFuturePackages>'
               '<FirewallEnabled>true</FirewallEnabled><WorkbookGroupType>Public</WorkbookGroupType></PermissionList>')


def _id(label: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "nba-workbook/" + label))


def _zip(files: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, data in files.items():
            info = zipfile.ZipInfo(name, ZIP_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 0
            info.external_attr = 0
            z.writestr(info, data, compresslevel=9)
    return out.getvalue()


def _column_type(name: str) -> int:
    """Excel's codes: whole number, text, date, decimal number."""
    return 3 if name in WHOLE else 6 if name in TEXT else 9 if name in DATES else 5


def section(queries: list[Query]) -> str:
    body = "section Section1;\n" + "".join(f"\nshared {q.name} = {q.text.strip()};\n" for q in queries)
    return body.replace("\n", "\r\n")


def _mashup(queries: list[Query]) -> bytes:
    package = _zip({"Config/Package.xml": PACKAGE.encode(), "[Content_Types].xml": PACKAGE_TYPES.encode(),
                    "Formulas/Section1.m": section(queries).encode()})
    items = ['<Item><ItemLocation><ItemType>AllFormulas</ItemType><ItemPath /></ItemLocation><StableEntries>'
             '<Entry Type="Relationships" Value="sAAAAAA==" /></StableEntries></Item>']
    for q in queries:
        types = base64.b64encode(bytes(_column_type(c) for c in q.columns)).decode()
        entries = {
            "IsPrivate": "l0", "QueryID": "s" + _id("query/" + q.name), "FillEnabled": "l1", "FillCount": "l0",
            "FillErrorCode": "sUnknown", "NavigationStepName": "sNavigation", "NameUpdatedAfterFill": "l0",
            "ResultType": "sTable", "BufferNextRefresh": "l1", "FilledCompleteResultToWorksheet": "l0",
            "FillTarget": "s" + q.name, "FillColumnTypes": "s" + types,
            "FillColumnNames": "s[" + ",".join(f'"{c}"' for c in q.columns) + "]", "RecoveryTargetRow": "l1",
            "RecoveryTargetColumn": "l1", "RecoveryTargetSheet": "s" + q.name, "FillToDataModelEnabled": "l0",
            "FillObjectType": "sTable", "FillErrorCount": "l0", "AddedToDataModel": "l0",
            "RelationshipInfoContainer": 's{"columnCount":1,"keyColumnNames":[],"queryRelationships":[],"columnIdentities":[%s],'
                                         '"ColumnCount":1,"KeyColumnNames":[],"ColumnIdentities":[%s],"RelationshipInfo":[]}'
                                         % ((f'"Section1/{q.name}/AutoRemovedColumns1.{{Result,0}}"',) * 2),
        }
        lines = "".join(f'<Entry Type="{k}" Value={quoteattr(v)} />' for k, v in entries.items())
        items.append(f"<Item><ItemLocation><ItemType>Formula</ItemType><ItemPath>Section1/{q.name}</ItemPath>"
                     f"</ItemLocation><StableEntries>{lines}</StableEntries></Item>")
    metadata = f"{_BOM_XML}<LocalPackageMetadataFile {_XSD}><Items>{''.join(items)}</Items></LocalPackageMetadataFile>".encode()
    no_content = b"PK\x05\x06" + b"\x00" * 18
    metadata = b"\x00" * 4 + struct.pack("<I", len(metadata)) + metadata + struct.pack("<I", len(no_content)) + no_content
    stream = b"\x00" * 4
    for part in (package, PERMISSIONS.encode(), metadata, b""):
        stream += struct.pack("<I", len(part)) + part
    text = (f'<?xml version="1.0" encoding="utf-16"?><DataMashup sqmid="{_id("sqm")}" '
            f'xmlns="http://schemas.microsoft.com/DataMashup">{base64.b64encode(stream).decode()}</DataMashup>')
    return b"\xff\xfe" + text.encode("utf-16-le")


def _relationships(items: list[tuple[str, str, str]]) -> str:
    rows = "".join(f'<Relationship Id="{i}" Type="{t}" Target="{target}"/>' for i, t, target in items)
    return f'{XML}<Relationships xmlns="{PKG_REL}">{rows}</Relationships>'


def _once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"expected one {old!r}, found {text.count(old)}")
    return text.replace(old, new)


def add_queries(path: Path, queries: list[Query]) -> None:
    """Turn the ordinary tables of the workbook into query tables, in place."""
    with zipfile.ZipFile(path) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    text = {n: parts[n].decode("utf-8") for n in parts if n.endswith((".xml", ".rels"))}
    sheets = re.findall(r'<sheet name="([^"]+)"', text["xl/workbook.xml"])
    types, names, connections = [], [], []

    for k, q in enumerate(queries, start=1):
        part = next(n for n in text if n.startswith("xl/tables/") and f' displayName="{q.name}" ' in text[n])
        table = text[part]
        ref = re.search(r' ref="([A-Z]+\d+:[A-Z]+\d+)"', table).group(1)
        table = _once(table, f' ref="{ref}" totalsRowShown="0">', f' ref="{ref}" tableType="queryTable" totalsRowShown="0">')
        for i, c in enumerate(q.columns, start=1):
            table = _once(table, f'<tableColumn id="{i}" name="{escape(c)}"',
                          f'<tableColumn id="{i}" uniqueName="{i}" name="{escape(c)}" queryTableFieldId="{i}"')
        text[part] = table
        text[f"xl/tables/_rels/{part.rsplit('/', 1)[1]}.rels"] = _relationships(
            [("rId1", REL + "/queryTable", f"../queryTables/queryTable{k}.xml")])
        fields = "".join(f'<queryTableField id="{i}" name="{escape(c)}" tableColumnId="{i}"/>' for i, c in enumerate(q.columns, start=1))
        text[f"xl/queryTables/queryTable{k}.xml"] = (
            f'{XML}<queryTable xmlns="{MAIN}" name="ExternalData_{k}" adjustColumnWidth="0" connectionId="{k}" autoFormatId="16" applyNumberFormats="0" '
            'applyBorderFormats="0" applyFontFormats="0" applyPatternFormats="0" applyAlignmentFormats="0" applyWidthHeightFormats="0">'
            f'<queryTableRefresh nextId="{len(q.columns) + 1}"><queryTableFields count="{len(q.columns)}">{fields}</queryTableFields>'
            '</queryTableRefresh></queryTable>')
        types.append((f"/xl/queryTables/queryTable{k}.xml", CT + "spreadsheetml.queryTable+xml"))
        last_row = ref.split(":")[1].lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
        names.append(f'<definedName name="ExternalData_{k}" localSheetId="{sheets.index(q.name)}" hidden="1">'
                     f'{q.name}!$A$1:${xl_col_to_name(len(q.columns) - 1)}${last_row}</definedName>')
        connections.append(
            f'<connection id="{k}" keepAlive="1" name="Query - {q.name}" description="Connection to the \'{q.name}\' query in the workbook." '
            'type="5" refreshedVersion="8" background="1" saveData="1"><dbPr connection="Provider=Microsoft.Mashup.OleDb.1;Data Source=$Workbook$;'
            f'Location={q.name};Extended Properties=&quot;&quot;" command="SELECT * FROM [{q.name}]"/></connection>')

    for n in text:
        if n.startswith("xl/worksheets/sheet"):         # a formula that shows nothing holds text, not a number
            text[n] = re.sub(r'<c (r="[A-Z]+\d+"(?: s="\d+")?)>(<f(?: [^>]*)?>[^<]*</f>)<v></v></c>', r'<c \1 t="str">\2<v></v></c>', text[n])
        if n.startswith("xl/charts/chart"):             # a missing value is a gap in the line, not a zero
            text[n] = _once(text[n], '<c:plotVisOnly val="1"/>', '<c:plotVisOnly val="1"/><c:dispBlanksAs val="gap"/>')

    text["xl/connections.xml"] = f'{XML}<connections xmlns="{MAIN}">{"".join(connections)}</connections>'
    types.append(("/xl/connections.xml", CT + "spreadsheetml.connections+xml"))
    types.append(("/customXml/itemProps1.xml", CT + "customXmlProperties+xml"))
    parts["customXml/item1.xml"] = _mashup(queries)
    text["customXml/itemProps1.xml"] = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="no"?>\n<ds:datastoreItem ds:itemID="{{{_id("item").upper()}}}" '
        'xmlns:ds="http://schemas.openxmlformats.org/officeDocument/2006/customXml"><ds:schemaRefs><ds:schemaRef '
        'ds:uri="http://schemas.microsoft.com/DataMashup"/></ds:schemaRefs></ds:datastoreItem>')
    text["customXml/_rels/item1.xml.rels"] = _relationships([("rId1", REL + "/customXmlProps", "itemProps1.xml")])
    # Excel keeps names in alphabetical order; ExternalData_10 comes before ExternalData_2
    book = text["xl/workbook.xml"]
    defined = re.findall(r"<definedName .*?</definedName>", book) + names
    defined.sort(key=lambda n: re.search(r'name="([^"]+)"', n).group(1).lower())
    text["xl/workbook.xml"] = re.sub(r"<definedNames>.*</definedNames>", lambda _: f"<definedNames>{''.join(defined)}</definedNames>", book, flags=re.S)
    text["xl/_rels/workbook.xml.rels"] = _once(
        text["xl/_rels/workbook.xml.rels"], "</Relationships>",
        f'<Relationship Id="rId901" Type="{REL}/connections" Target="connections.xml"/>'
        f'<Relationship Id="rId902" Type="{REL}/customXml" Target="../customXml/item1.xml"/></Relationships>')
    text["[Content_Types].xml"] = _once(
        text["[Content_Types].xml"], "</Types>",
        "".join(f'<Override PartName="{p}" ContentType="{c}"/>' for p, c in types) + "</Types>")

    parts |= {n: t.encode("utf-8") for n, t in text.items()}
    first = ["[Content_Types].xml", "_rels/.rels"]
    path.write_bytes(_zip({n: parts[n] for n in first + sorted(set(parts) - set(first))}))
