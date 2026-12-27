"""Charts of the tabs in this folder: columns, lines and points, with a second axis if a series asks for it. Standard library only."""

from __future__ import annotations

import re
from dataclasses import dataclass
from xml.sax.saxutils import escape, quoteattr

from .. import one_workbook as book
from .. import palette
from ..export_xlsx import NS_REL, XML_DECL
from ..one_screens import NA_IS_EMPTY, NS_A, NS_C, NS_XDR, shown

EMU = 9525                                               # per pixel
GRID, EDGE, INK = palette.GRID, palette.GRID, palette.TEXT


@dataclass(frozen=True)
class Series:
    """``values`` and ``labels`` are areas such as ``Column.area``. ``name`` is a text, or a cell with its sheet ("='Trend Charts'!$B$9")."""
    kind: str                                            # "bar", "line", or "points" (needs numbers as labels, also for x)
    name: str
    labels: str
    values: str
    color: str
    edge: str = ""                                       # line around a bar, or around the mark of a line
    width: float = 2.25                                  # of the line in points; 0: only marks
    dash: str = "solid"                                  # solid, dash, sysDot
    marker: str = "none"                                 # circle, square, triangle
    size: int = 6
    numbers: str = ""                                    # number format of the values written into a bar; empty: none
    numbers_color: str = palette.SECTION_TEXT
    second: bool = False                                 # on the axis at the right


@dataclass(frozen=True)
class Chart:
    """All "bar" and "line", or all "points"."""
    title: str                                           # a text, or a cell with its sheet ("='...'!$C$9"); empty: none
    series: list[Series]
    size: tuple[int, int]                                # in pixels
    about: str                                           # what a screen reader says
    legend: bool = True
    hidden: tuple[int, ...] = ()                         # numbers (from 0) of the series that the legend leaves out
    turned: bool = False                                 # labels from bottom to top
    overlap: int = 0                                     # 100: two series of bars take the same place
    y_format: str = "General"
    x_range: tuple[float, float] | None = None           # for "points"
    x_labels: bool = True
    offset: tuple[int, int] = (0, 0)
    plot: tuple[float, float, float, float] | None = None                    # place of the drawing area: left, top, width, height, as parts of the chart
    x_step: float = 0                                    # for "points": distance of the vertical lines, which it also draws
    second_format: str = ""                              # number format of the axis at the right, if it differs
    second_color: str = palette.TEXT
    end: tuple[int, int] | None = None                   # row and column (from 0) before which the chart ends, so that it fits the cells in every program; replaces ``size``


def _color(c: str) -> str:
    return f'<a:solidFill><a:srgbClr val="{c.lstrip("#")}"/></a:solidFill>'


def _text(size: float, bold: bool = False, color: str = INK, tag: str = "a:defRPr", more: str = "") -> str:
    return f'<{tag}{more} sz="{int(size * 100)}" b="{int(bold)}">{_color(color)}<a:latin typeface="Calibri"/></{tag}>'


def _look(size: float, bold: bool = False, color: str = INK, turn: str = "") -> str:
    return f'<c:txPr><a:bodyPr{turn}/><a:lstStyle/><a:p><a:pPr>{_text(size, bold, color)}</a:pPr><a:endParaRPr lang="en-US"/></a:p></c:txPr>'


def _cells(values: dict[str, dict[str, object]], ref: str) -> list[object]:
    sheet, a, first, last = re.fullmatch(r"'?([^'!]+)'?!\$([A-Z]+)\$(\d+)(?::\$[A-Z]+\$(\d+))?", ref).groups()
    return [values[sheet].get(f"{a}{r}") for r in range(int(first), int(last or first) + 1)]


def _texts(ref: str, values) -> str:
    cells = _cells(values, ref)
    return (f'<c:strRef><c:f>{escape(ref)}</c:f><c:strCache><c:ptCount val="{len(cells)}"/>'
            + "".join(f'<c:pt idx="{i}"><c:v>{escape(shown(v))}</c:v></c:pt>' for i, v in enumerate(cells) if v not in (None, "")) + "</c:strCache></c:strRef>")


def _numbers(ref: str, values) -> str:
    cells = _cells(values, ref)
    return (f'<c:numRef><c:f>{escape(ref)}</c:f><c:numCache><c:formatCode>General</c:formatCode><c:ptCount val="{len(cells)}"/>'
            + "".join(f'<c:pt idx="{i}"><c:v>{book.number_text(v)}</c:v></c:pt>' for i, v in enumerate(cells) if isinstance(v, (int, float)) and not isinstance(v, bool)) + "</c:numCache></c:numRef>")


def _name(text: str, values) -> str:
    return _texts(text[1:], values) if text.startswith("=") else f"<c:v>{escape(text)}</c:v>"


def _series(i: int, s: Series, values) -> str:
    head = f'<c:ser><c:idx val="{i}"/><c:order val="{i}"/><c:tx>{_name(s.name, values)}</c:tx>'
    x, y = ("xVal", "yVal") if s.kind == "points" else ("cat", "val")
    data = f'<c:{x}>{_numbers(s.labels, values) if s.kind == "points" else _texts(s.labels, values)}</c:{x}><c:{y}>{_numbers(s.values, values)}</c:{y}>'
    if s.kind == "bar":
        edge = f'<a:ln w="9525">{_color(s.edge)}</a:ln>' if s.edge else ""
        inside = (f'<c:dLbls><c:numFmt formatCode={quoteattr(s.numbers)} sourceLinked="0"/><c:spPr><a:noFill/><a:ln><a:noFill/></a:ln></c:spPr>{_look(9, color=s.numbers_color.lstrip("#"))}<c:dLblPos val="inBase"/>'
                  '<c:showLegendKey val="0"/><c:showVal val="1"/><c:showCatName val="0"/><c:showSerName val="0"/><c:showPercent val="0"/><c:showBubbleSize val="0"/></c:dLbls>' if s.numbers else "")
        return f'{head}<c:spPr>{_color(s.color)}{edge}</c:spPr><c:invertIfNegative val="0"/>{inside}{data}</c:ser>'
    line = f'<a:ln w="{int(s.width * 12700)}" cap="rnd">{_color(s.color)}<a:prstDash val="{s.dash}"/><a:round/></a:ln>' if s.width else '<a:ln w="28575"><a:noFill/></a:ln>'
    mark = '<c:marker><c:symbol val="none"/></c:marker>' if s.marker == "none" else (
        f'<c:marker><c:symbol val="{s.marker}"/><c:size val="{s.size}"/><c:spPr>{_color(s.color)}<a:ln w="9525">{_color(s.edge or s.color)}</a:ln></c:spPr></c:marker>')
    return f'{head}<c:spPr>{line}</c:spPr>{mark}{data}<c:smooth val="0"/></c:ser>'


def chart_xml(chart: Chart, values: dict[str, dict[str, object]]) -> str:
    """The chart with the values of its cells, which Protected View and phones show without calculating."""
    points = [s.kind == "points" for s in chart.series]
    if any(points) != all(points):
        raise ValueError("points cannot share a chart with bars or lines")
    plots, axes = "", ""
    grid = f'<c:majorGridlines><c:spPr><a:ln w="9525">{_color(GRID)}</a:ln></c:spPr></c:majorGridlines>'

    def axis(kind: str, own: int, other: int, side: str, lines: str, number: str, tail: str, delete: int = 0, scale: str = "", labels: str = "low", crosses: str = "autoZero", turn: str = "", line: str = palette.QUIET, color: str = INK) -> str:
        edge = f"<a:ln w=\"9525\">{_color(line)}</a:ln>" if line else "<a:ln><a:noFill/></a:ln>"
        return (f'<c:{kind}><c:axId val="{own}"/><c:scaling><c:orientation val="minMax"/>{scale}</c:scaling><c:delete val="{delete}"/><c:axPos val="{side}"/>{lines}<c:numFmt formatCode={quoteattr(number)} sourceLinked="0"/>'
                f'<c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="{labels}"/><c:spPr>{edge}</c:spPr>{_look(9, color=color.lstrip("#"), turn=turn)}<c:crossAx val="{other}"/><c:crosses val="{crosses}"/>{tail}</c:{kind}>')
    for second in (False, True):
        of = lambda kind: "".join(_series(i, s, values) for i, s in enumerate(chart.series) if s.kind == kind and s.second == second)
        x, y = 50010001 + 10 * second, 50010002 + 10 * second
        ids = f'<c:axId val="{x}"/><c:axId val="{y}"/>'
        bars, lines, dots = of("bar"), of("line"), of("points")
        if bars:
            plots += f'<c:barChart><c:barDir val="col"/><c:grouping val="clustered"/><c:varyColors val="0"/>{bars}<c:gapWidth val="50"/><c:overlap val="{chart.overlap}"/>{ids}</c:barChart>'
        if lines:
            plots += f'<c:lineChart><c:grouping val="standard"/><c:varyColors val="0"/>{lines}<c:marker val="1"/>{ids}</c:lineChart>'
        if dots:
            plots += f'<c:scatterChart><c:scatterStyle val="lineMarker"/><c:varyColors val="0"/>{dots}{ids}</c:scatterChart>'
        if not bars + lines + dots:
            continue
        right = {"crosses": "max", "color": chart.second_color} if second else {}
        if dots:
            low, high = chart.x_range or (None, None)
            scale = f'<c:max val="{high:g}"/><c:min val="{low:g}"/>' if chart.x_range else ""
            step = f'<c:majorUnit val="{chart.x_step:g}"/>' if chart.x_step else ""
            axes += axis("valAx", x, y, "b", "" if second else grid, "General", f'<c:crossBetween val="midCat"/>{step}', int(second), scale, "low" if chart.x_labels else "none")
        else:
            axes += axis("catAx", x, y, "b", "", "General", '<c:auto val="0"/><c:lblAlgn val="ctr"/><c:lblOffset val="100"/><c:noMultiLvlLbl val="0"/>', int(second),
                         turn=' rot="-5400000" vert="horz"' if chart.turned else "")
        axes += axis("valAx", y, x, "r" if second else "l", "" if second else grid, (second and chart.second_format) or chart.y_format, f'<c:crossBetween val="{"midCat" if dots else "between"}"/>', labels="high" if second else "nextTo", line="", **right)
    if chart.title.startswith("="):
        title = f'<c:title><c:tx>{_name(chart.title, values)}</c:tx><c:overlay val="0"/>{_look(12, True)}</c:title><c:autoTitleDeleted val="0"/>'
    elif chart.title:
        run = _text(12, True, tag="a:rPr", more=' lang="en-US"')
        title = (f'<c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:pPr>{_text(12, True)}</a:pPr><a:r>{run}<a:t>{escape(chart.title)}</a:t></a:r></a:p></c:rich></c:tx><c:overlay val="0"/></c:title>'
                 '<c:autoTitleDeleted val="0"/>')
    else:
        title = '<c:autoTitleDeleted val="1"/>'
    place = "<c:layout/>"
    if chart.plot:
        place = '<c:layout><c:manualLayout><c:layoutTarget val="inner"/><c:xMode val="edge"/><c:yMode val="edge"/>' + "".join(f'<c:{t} val="{v:.5f}"/>' for t, v in zip("xywh", chart.plot)) + "</c:manualLayout></c:layout>"
    legend = "".join(f'<c:legendEntry><c:idx val="{i}"/><c:delete val="1"/></c:legendEntry>' for i in chart.hidden)
    return (f'{XML_DECL}<c:chartSpace xmlns:c="{NS_C}" xmlns:a="{NS_A}" xmlns:r="{NS_REL}"><c:date1904 val="0"/><c:roundedCorners val="0"/><c:chart>{title}<c:plotArea>{place}{plots}{axes}</c:plotArea>'
            + (f'<c:legend><c:legendPos val="b"/>{legend}<c:overlay val="0"/>{_look(10)}</c:legend>' if chart.legend else "")
            + f'<c:plotVisOnly val="0"/><c:dispBlanksAs val="gap"/>{NA_IS_EMPTY}</c:chart><c:spPr>{_color(palette.CARD)}<a:ln w="9525">{_color(EDGE)}</a:ln></c:spPr></c:chartSpace>')


def drawing_xml(charts: list[tuple[int, int, Chart]]) -> str:
    """All charts of a tab: (row, column, chart), counted from 0; the relationship of chart n is rId<n>."""
    out = ""
    for n, (row, col, chart) in enumerate(charts, 1):
        (dx, dy), (wide, high) = chart.offset, chart.size
        kind, until = ("one", f'<xdr:ext cx="{wide * EMU}" cy="{high * EMU}"/>') if chart.end is None else (
            "two", f"<xdr:to><xdr:col>{chart.end[1]}</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>{chart.end[0]}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>")
        out += (f'<xdr:{kind}CellAnchor><xdr:from><xdr:col>{col}</xdr:col><xdr:colOff>{dx * EMU}</xdr:colOff><xdr:row>{row}</xdr:row><xdr:rowOff>{dy * EMU}</xdr:rowOff></xdr:from>{until}'
                f'<xdr:graphicFrame macro=""><xdr:nvGraphicFramePr><xdr:cNvPr id="{n + 1}" name="Chart {n}" descr={quoteattr(chart.about)}/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr><xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm>'
                f'<a:graphic><a:graphicData uri="{NS_C}"><c:chart xmlns:c="{NS_C}" xmlns:r="{NS_REL}" r:id="rId{n}"/></a:graphicData></a:graphic></xdr:graphicFrame><xdr:clientData/></xdr:{kind}CellAnchor>')
    return f'{XML_DECL}<xdr:wsDr xmlns:xdr="{NS_XDR}" xmlns:a="{NS_A}">{out}</xdr:wsDr>'
