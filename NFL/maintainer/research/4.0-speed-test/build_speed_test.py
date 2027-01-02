"""Speed test for the next workbook: raw statistics in, all scoring in Power Query, rules on the sheet My Scoring.

    cd NFL/03-pipeline && python ../maintainer/research/4.0-speed-test/build_speed_test.py

Writes player_games.csv.gz (raw statistics, public nflverse data, CC BY 4.0) and NFL-SpeedTest.xlsx beside this file, and
checks a Python copy of the query's scoring against the published points. A prototype, not part of the pipeline.
"""
import csv, gzip, io, re, struct, sys, zipfile, base64
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

HERE = Path(__file__).resolve().parent
NFL = HERE.parents[2]
sys.path.insert(0, str(NFL / "03-pipeline"))
from nflpipe import refresh_workbook as rw                                                              # noqa: E402
from nflpipe.export_xlsx import AUTHOR, NS_MAIN, NS_REL, XML_DECL, col_letter                           # noqa: E402

LEAGUE = "ESPN_League"
IDS = ["season", "week", "season_type", "player_id", "player", "position", "team", "opponent", "venue"]
QUERIES = [("Games_Raw", False), ("My_Rules", False), ("PlayerGames", True), ("PlayerSeasons", True), ("DefenseAllows", True)]
TEXT = {"season_type", "player", "position", "team", "opponent", "venue", "player_id"}
WHOLE = {"season", "week", "games"}


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load():
    weights = [w for w in read(NFL / "02-config/scoring_weights.csv") if "DL" not in (w["Applies_To"] or "")]
    bonus = [b for b in read(NFL / "02-config/bonus_rules.csv") if b["League"] == LEAGUE]
    metrics = [w["Metric"] for w in weights]
    venue = {(g["season"], g["week"], g["season_type"], g["team"]): g["venue"] for g in read(NFL / "04-data/matchup/team_games.csv")}
    rows = []
    for path in sorted((NFL / "04-data/player_week").glob("*.csv"), reverse=True):
        year = path.stem[-4:]
        points = {(r["week"], r["season_type"], r["player_id"], r["team"]): r["FF_" + LEAGUE] for r in read(NFL / f"04-data/scored/scored_{year}.csv")}
        for r in read(path):
            if not (r["position_group"] in ("QB", "RB", "WR", "TE", "DST") or r["position"] == "K"):
                continue
            head = [r["season"], r["week"], r["season_type"], r["player_id"], r["player_display_name"], r["position"], r["team"], r["opponent_team"],
                    venue[r["season"], r["week"], r["season_type"], r["team"]]]
            if r["position"] == "DST":
                assert all(r[m] != "" for m in metrics if m in {b["Metric"] for b in bonus if b["Applies_To"] == "DST"}), r
            rows.append(head + [r[m] or "0" for m in metrics] + [points[r["week"], r["season_type"], r["player_id"], r["team"]]])
    rows.sort(key=lambda x: (-int(x[0]), -int(x[1])))
    return weights, bonus, metrics, rows


def check(weights, bonus, metrics, rows, change=None):
    """The scoring of PlayerGames.m, step by step. Returns how many rows differ from the published points."""
    head = IDS + metrics
    rule = {w["Metric"]: float(w[LEAGUE] or 0) for w in weights} | (change or {})
    plans = {}
    for g in ("K", "DST", "OTHER"):
        plans[g] = ([(head.index(w["Metric"]), rule[w["Metric"]]) for w in weights if rule[w["Metric"]] and w["Applies_To"] in ("", g)],
                    [(head.index(b["Metric"]), b["Lower"], b["Upper"], float(b["Points"])) for b in bonus if b["Applies_To"] in ("", g)])
    bad = 0
    for r in rows:
        w, b = plans[r[5] if r[5] in ("K", "DST") else "OTHER"]
        t = sum(float(r[i]) * p for i, p in w)
        t += sum(p for i, lo, hi, p in b if (lo == "" or float(r[i]) >= float(lo)) and (hi == "" or float(r[i]) <= float(hi)))
        bad += float(Decimal(repr(round(t, 9))).quantize(Decimal("0.01"), ROUND_HALF_UP)) != float(r[-1])
    return bad


# ------------------------------------------------------------------ the workbook
G, TITLE, BOLD, INPUT, HEAD, WRAP, NUM, RESULT = range(8)


def styles():
    fonts = ('<font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="18"/><color rgb="FF1F4E79"/><name val="Calibri"/></font>'
             '<font><b/><sz val="12"/><color rgb="FF1F4E79"/><name val="Calibri"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>')
    fill = lambda c: f'<fill><patternFill patternType="solid"><fgColor rgb="{c}"/><bgColor indexed="64"/></patternFill></fill>'
    fills = '<fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>' + fill("FFFFF2CC") + fill("FF1F4E79") + fill("FFE2EFDA")
    line = "".join(f'<{s} style="thin"><color rgb="FFBFBFBF"/></{s}>' for s in ("left", "right", "top", "bottom"))
    xf = [(0, 0, 0, 0, ""), (0, 1, 0, 0, ""), (0, 2, 0, 0, ""), (0, 0, 2, 1, ""), (0, 3, 3, 0, ""), (0, 0, 0, 0, '<alignment vertical="top" wrapText="1"/>'),
          (4, 0, 0, 0, ""), (3, 2, 4, 1, "")]
    xfs = "".join(f'<xf numFmtId="{n}" fontId="{f}" fillId="{l}" borderId="{b}" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1"'
                  + (f' applyAlignment="1">{a}</xf>' if a else "/>") for n, f, l, b, a in xf)
    return (f'{XML_DECL}<styleSheet xmlns="{NS_MAIN}"><fonts count="4">{fonts}</fonts><fills count="5">{fills}</fills><borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
            f'<border>{line}<diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="{len(xf)}">{xfs}</cellXfs>'
            '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')


def cell(sst, ref, v, s=G):
    if v is None or v == "":
        return f'<c r="{ref}" s="{s}"/>'
    if isinstance(v, (int, float)):
        return f'<c r="{ref}" s="{s}"><v>{v:g}</v></c>'
    if v.startswith("="):
        return f'<c r="{ref}" s="{s}"><f>{escape(v[1:])}</f></c>'
    return f'<c r="{ref}" s="{s}" t="s"><v>{sst.add(v)}</v></c>'


def sheet(sst, rows, widths, extra="", tab="FF2E75B6", freeze=0):
    body = "".join(f'<row r="{n}">' + "".join(cell(sst, f"{c}{n}", v, s) for c, v, s in sorted(cs)) + "</row>" for n, cs in sorted(rows.items()))
    cols = "".join(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>' for i, w in enumerate(widths, 1))
    pane = f'<pane ySplit="{freeze}" topLeftCell="A{freeze + 1}" activePane="bottomLeft" state="frozen"/>' if freeze else ""
    return (f'{XML_DECL}<worksheet xmlns="{NS_MAIN}" xmlns:r="{NS_REL}"><sheetPr><tabColor rgb="{tab}"/></sheetPr><sheetViews><sheetView showGridLines="0" workbookViewId="0">{pane}</sheetView></sheetViews>'
            f'<sheetFormatPr defaultRowHeight="15"/><cols>{cols}</cols><sheetData>{body}</sheetData>{extra}</worksheet>')


def plain_table(tid, name, ref, heads):
    cols = "".join(f'<tableColumn id="{i}" name={quoteattr(h)}/>' for i, h in enumerate(heads, 1))
    return (f'{XML_DECL}<table xmlns="{NS_MAIN}" id="{tid}" name="{name}" displayName="{name}" ref="{ref}" totalsRowShown="0"><autoFilter ref="{ref}"/>'
            f'<tableColumns count="{len(heads)}">{cols}</tableColumns><tableStyleInfo name="TableStyleLight1" showFirstColumn="0" showLastColumn="0" showRowStripes="0" showColumnStripes="0"/></table>')


def mashup(spec):
    """refresh_workbook.mashup, with the entries Excel writes for a connection-only query."""
    raw = rw.mashup([(n, m, h, t) for n, m, h, t, _ in spec]).decode("utf-16")
    head, b64, tail = re.fullmatch(r"(.*?<DataMashup[^>]*>)(.*?)(</DataMashup>)", raw, re.S).groups()
    data, p, seg = base64.b64decode(b64), 4, []
    while p < len(data):
        k = struct.unpack("<I", data[p:p + 4])[0]; seg.append(data[p + 4:p + 4 + k]); p += 4 + k
    k = struct.unpack("<I", seg[2][4:8])[0]
    xml, rest = seg[2][8:8 + k].decode("utf-8"), seg[2][8 + k:]
    for n, _, _, _, loaded in spec:
        if not loaded:
            entries = [("IsPrivate", "l0"), ("QueryID", "s" + rw.gid("query/" + n)), ("FillEnabled", "l0"), ("FillObjectType", "sConnectionOnly"), ("FillToDataModelEnabled", "l0"),
                       ("BufferNextRefresh", "l1"), ("ResultType", "sTable"), ("NameUpdatedAfterFill", "l0"), ("NavigationStepName", "sNavigation"),
                       ("FilledCompleteResultToWorksheet", "l0"), ("FillErrorCode", "sUnknown"), ("AddedToDataModel", "l0")]
            new = "<StableEntries>" + "".join(f'<Entry Type="{a}" Value="{b}" />' for a, b in entries) + "</StableEntries>"
            xml, count = re.subn(rf"(<ItemPath>Section1/{n}</ItemPath></ItemLocation>)<StableEntries>.*?</StableEntries>", lambda m: m[1] + new, xml)
            assert count == 1
    x = xml.encode("utf-8")
    seg[2] = seg[2][:4] + struct.pack("<I", len(x)) + x + rest
    out = data[:4] + b"".join(struct.pack("<I", len(s)) + s for s in seg)
    return b"\xff\xfe" + (head + base64.b64encode(out).decode() + tail).encode("utf-16-le")


def out_columns(text):
    """The columns a query loads: the last {...} list of names given to Table.SelectColumns."""
    return re.findall(r'"([^"]+)"', re.findall(r"Table\.SelectColumns\(\s*\w+,\s*\{(.*?)\}", text, re.S)[-1])


def build(weights, bonus, total, changed):
    sst = rw.Strings()
    spec = []
    for n, loaded in QUERIES:
        m = (HERE / "pq" / f"{n}.m").read_text(encoding="utf-8")
        heads = out_columns(m) if loaded else ["x"]
        spec.append((n, m, heads, [rw.kind(h, WHOLE, TEXT) for h in heads], loaded))
    home = {2: [("B", "NFL workbook: speed test", TITLE)],
            3: [("B", "This file tests one thing: can Excel load the statistics and score them with your own rules, fast enough?", G)],
            5: [("B", "1. Time the first refresh", BOLD)],
            6: [("B", "Click Data > Refresh All and note the time. If Excel asks how to connect, choose Anonymous. If it asks about privacy, choose Public.", G)],
            7: [("B", "It is finished when the three cells below stop changing and the bar at the bottom of Excel shows no running query.", G)],
            9: [("B", "Games loaded", G), ("C", "=COUNT(PlayerGames[season])", RESULT), ("D", f"Expected: {total:,}", G)],
            10: [("B", "Scores that differ from the published points", G), ("C", "=SUMPRODUCT(--(ABS(PlayerGames[points]-PlayerGames[published_points])>0.004))", RESULT), ("D", "Expected: 0", G)],
            11: [("B", "Player seasons / defense rows loaded", G), ("C", '=COUNT(PlayerSeasons[season])&" / "&COUNT(DefenseAllows[season])', RESULT), ("D", "Expected: both above 0", G)],
            13: [("B", "2. Change a scoring rule", BOLD)],
            14: [("B", "On My Scoring, change Receptions from 1 to 0.5. Click Data > Refresh All again and note the time.", G)],
            15: [("B", f"The second green cell should then show {changed:,}. That is right: those players' points really changed.", G)],
            16: [("B", "Change Receptions back to 1 and refresh once more. The cell should go back to 0.", G)],
            18: [("B", "Data: nflverse (https://github.com/nflverse), CC BY 4.0, modified.", G)]}
    names = {w["Metric"]: w["Description"] for w in weights}
    num = lambda t: "" if t == "" else float(t)
    h1 = ["Statistic", "Points", "ESPN default", "Type", "Counts for", "Column"]
    h2 = ["Statistic", "From", "To", "Points", "Counts for", "Column"]
    score = {1: [("A", "My Scoring", TITLE)], 2: [("A", "Change the yellow cells only, then click Data > Refresh All. An empty cell counts as 0.", G), ("H", "Bonuses: extra points when a statistic is between From and To (empty = no limit).", G)],
             4: [(c, h, HEAD) for c, h in zip("ABCDEF", h1)] + [(c, h, HEAD) for c, h in zip("HIJKLM", h2)]}
    for i, w in enumerate(weights, 5):
        score[i] = [("A", w["Description"], G), ("B", num(w[LEAGUE] or "0"), INPUT), ("C", num(w[LEAGUE] or "0"), G), ("D", w["Category"].split(" (")[0], G), ("E", w["Applies_To"], G), ("F", w["Metric"], G)]
    for i, b in enumerate(bonus, 5):
        score.setdefault(i, []).extend([("H", names[b["Metric"]], G), ("I", num(b["Lower"]), INPUT), ("J", num(b["Upper"]), INPUT), ("K", num(b["Points"]), INPUT), ("L", b["Applies_To"], G), ("M", b["Metric"], G)])
    e1, e2 = 4 + len(weights), 4 + len(bonus)
    parts = {"xl/worksheets/sheet1.xml": sheet(sst, home, [2, 46, 18, 26]),
             "xl/worksheets/sheet2.xml": sheet(sst, score, [44, 10, 13, 16, 11, 28, 3, 44, 8, 8, 9, 11, 28], '<tableParts count="2"><tablePart r:id="rId1"/><tablePart r:id="rId2"/></tableParts>', "FFFFC000", 4),
             "xl/worksheets/_rels/sheet2.xml.rels": rw.rels([("rId1", NS_REL + "/table", "../tables/table1.xml"), ("rId2", NS_REL + "/table", "../tables/table2.xml")]),
             "xl/tables/table1.xml": plain_table(1, "tblScoring", f"A4:F{e1}", h1), "xl/tables/table2.xml": plain_table(2, "tblBonus", f"H4:M{e2}", h2)}
    ss = "application/vnd.openxmlformats-officedocument.spreadsheetml."
    ct = [("/xl/workbook.xml", ss + "sheet.main+xml"), ("/xl/styles.xml", ss + "styles+xml"), ("/xl/sharedStrings.xml", ss + "sharedStrings+xml"), ("/xl/connections.xml", ss + "connections+xml"),
          ("/xl/worksheets/sheet1.xml", ss + "worksheet+xml"), ("/xl/worksheets/sheet2.xml", ss + "worksheet+xml"), ("/xl/tables/table1.xml", ss + "table+xml"), ("/xl/tables/table2.xml", ss + "table+xml"),
          ("/customXml/itemProps1.xml", "application/vnd.openxmlformats-officedocument.customXmlProperties+xml"), ("/docProps/core.xml", "application/vnd.openxmlformats-package.core-properties+xml"),
          ("/docProps/app.xml", "application/vnd.openxmlformats-officedocument.extended-properties+xml")]
    tabs, dn, conns, k = ["Home", "My Scoring"], [], [], 0
    for cid, (n, _, heads, _, loaded) in enumerate(spec, 1):
        ver = 'refreshedVersion="8" background="1" saveData="1"' if loaded else 'refreshedVersion="0" background="1"'
        conns.append(f'<connection id="{cid}" keepAlive="1" name="Query - {n}" description="Connection to the \'{n}\' query in the workbook." type="5" {ver}><dbPr connection="Provider=Microsoft.Mashup.OleDb.1;'
                     f'Data Source=$Workbook$;Location={n};Extended Properties=&quot;&quot;" command="SELECT * FROM [{n}]"/></connection>')
        if not loaded:
            continue
        k += 1
        tabs.append(n); s, t = len(tabs), k + 2
        parts[f"xl/worksheets/sheet{s}.xml"] = rw.table_sheet(sst, heads, [26 if h == "player" else max(11, len(h) + 4) for h in heads], 0)
        parts[f"xl/worksheets/_rels/sheet{s}.xml.rels"] = rw.rels([("rId1", NS_REL + "/table", f"../tables/table{t}.xml")])
        parts[f"xl/tables/table{t}.xml"] = rw.table_xml(t, n, heads)
        parts[f"xl/tables/_rels/table{t}.xml.rels"] = rw.rels([("rId1", NS_REL + "/queryTable", f"../queryTables/queryTable{k}.xml")])
        parts[f"xl/queryTables/queryTable{k}.xml"] = rw.query_table_xml(cid, heads, f"ExternalData_{k}")
        dn.append(f'<definedName name="ExternalData_{k}" localSheetId="{s - 1}" hidden="1">{n}!$A$1:${col_letter(len(heads))}$2</definedName>')
        ct += [(f"/xl/worksheets/sheet{s}.xml", ss + "worksheet+xml"), (f"/xl/tables/table{t}.xml", ss + "table+xml"), (f"/xl/queryTables/queryTable{k}.xml", ss + "queryTable+xml")]
    parts["xl/connections.xml"] = f'{XML_DECL}<connections xmlns="{NS_MAIN}">{"".join(conns)}</connections>'
    parts["xl/styles.xml"], parts["xl/sharedStrings.xml"] = styles(), sst.xml()
    parts["xl/workbook.xml"] = (f'{XML_DECL}<workbook xmlns="{NS_MAIN}" xmlns:r="{NS_REL}"><workbookPr/><bookViews><workbookView xWindow="0" yWindow="0" windowWidth="28800" windowHeight="15000" activeTab="0"/></bookViews><sheets>'
                                + "".join(f'<sheet name="{n}" sheetId="{i}" r:id="rId{i}"/>' for i, n in enumerate(tabs, 1)) + f'</sheets><definedNames>{"".join(dn)}</definedNames><calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>')
    parts["xl/_rels/workbook.xml.rels"] = rw.rels([(f"rId{i}", NS_REL + "/worksheet", f"worksheets/sheet{i}.xml") for i in range(1, len(tabs) + 1)]
        + [("rId20", NS_REL + "/styles", "styles.xml"), ("rId21", NS_REL + "/sharedStrings", "sharedStrings.xml"), ("rId22", NS_REL + "/connections", "connections.xml"), ("rId23", NS_REL + "/customXml", "../customXml/item1.xml")])
    old = rw.build_parts()
    for p in ("customXml/itemProps1.xml", "customXml/_rels/item1.xml.rels", "docProps/app.xml", "_rels/.rels"):
        parts[p] = old[p]
    parts["docProps/core.xml"] = old["docProps/core.xml"].replace("NFL-Analysis Refresh", "NFL speed test")
    parts["customXml/item1.xml"] = mashup(spec)
    parts["[Content_Types].xml"] = (f'{XML_DECL}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>' + "".join(f'<Override PartName="{p}" ContentType="{c}"/>' for p, c in ct) + "</Types>")
    return rw.write_package(HERE / "NFL-SpeedTest.xlsx", parts)


if __name__ == "__main__":
    weights, bonus, metrics, rows = load()
    buf = io.StringIO(newline="")
    csv.writer(buf, lineterminator="\n").writerows([IDS + metrics + ["published_points"], *rows])
    raw = buf.getvalue().encode("utf-8")
    (HERE / "player_games.csv.gz").write_bytes(gzip.compress(raw, 9, mtime=0))
    bad, changed = check(weights, bonus, metrics, rows), check(weights, bonus, metrics, rows, {"receptions": 0.5})
    print(f"{len(rows):,} rows, {len(raw):,} bytes, {(HERE / 'player_games.csv.gz').stat().st_size:,} compressed; differ: {bad}; with half a point per reception: {changed:,}")
    if bad:
        sys.exit("the scoring differs from the published points")
    print("workbook:", build(weights, bonus, len(rows), changed), "bytes")
