"""Reports as files. Each is given its rows already worked out, so the file and the screen cannot differ."""

from __future__ import annotations

import io
from datetime import date
from xml.sax.saxutils import escape

from core.ledger import today

Table = tuple[list[str], list[list]]                    # headings; rows, the last of them the total


def indian(value, places: int = 2) -> str:
    """A number in lakhs and crores: 12,34,567.89, with a proper minus."""
    s = f"{abs(value):.{places}f}"
    whole, dot, part = s.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while head:
            groups.insert(0, head[-2:])
            head = head[:-2]
        whole = ",".join([*groups, tail])
    minus = "\u2212" if value < 0 and any(c in "123456789" for c in s) else ""
    return f"{minus}{whole}{dot}{part}"


def excel(title: str, about: list[str], firm: dict[str, str], table: Table, formats: list[str], total: bool = True,
          strong: frozenset[int] | set[int] = frozenset()) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    ws.sheet_view.showGridLines = False
    n = 1
    for text, bold in [(firm.get("firm", ""), True), (firm.get("address", ""), False), (firm.get("contact", ""), False),
                       (title, True), *((a, False) for a in about)]:
        if text:
            c = ws.cell(n, 1, text)
            c.data_type = "s"
            c.font = Font(bold=bold, size=14 if text == title else 10)
            n += 1
    n += 1
    head, rows = table
    rule = Side(style="thin", color="C9D0DA")
    for i, h in enumerate(head, 1):
        c = ws.cell(n, i, h)
        c.font, c.fill = Font(bold=True, size=9), PatternFill("solid", fgColor="EEF1F5")
        c.alignment = Alignment(horizontal="left" if i == 1 else "right", wrap_text=True, vertical="top")
        c.border = Border(bottom=rule)
    ws.freeze_panes = ws.cell(n + 1, 2)
    plain, bold_one, above = Font(size=10), Font(bold=True, size=10), Border(top=rule)      # one of each for all cells: a long report has a hundred thousand
    for r, row in enumerate(rows, n + 1):
        last = total and r == n + len(rows)
        for i, v in enumerate(row, 1):
            c = ws.cell(r, i, v if v is None or isinstance(v, (str, date)) else float(v))
            if isinstance(v, str):
                c.data_type = "s"               # a name that begins like a formula stays a name
            c.number_format = "DD/MM/YYYY" if isinstance(v, date) else formats[i - 1]
            c.font = bold_one if last or r - n - 1 in strong else plain
            if last:
                c.border = above
    ws.column_dimensions["A"].width = 46
    for i in range(2, len(head) + 1):
        ws.column_dimensions[get_column_letter(i)].width = 15
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _fit(head: list[str], rows: list[list], places: list[int], width: float) -> tuple[float, list[float]]:
    """The size of type, and each column's width: no figure, date or word is broken, and names get what room is left."""
    from reportlab.pdfbase.pdfmetrics import stringWidth

    def wide(words: str, size: float) -> float:
        return stringWidth(words, "Helvetica-Bold", size)
    size = 8.0
    while True:
        least, best = [], []
        for i, h in enumerate(head):
            need = most = max(wide(w, size) for w in h.split() or [""])
            for v in {row[i] for row in rows}:
                if isinstance(v, str):
                    need = max(need, *(min(wide(w, size), 110) for w in v.split() or [""]))
                    most = max(most, min(wide(v, size), 260 if i == 0 else 150))
                elif v is not None:
                    need = max(need, wide("00/00/0000" if isinstance(v, date) else indian(v, places[i]).replace("\u2212", "-"), size))
            least.append(need + 14)
            best.append(max(need, most) + 14)
        if sum(least) <= width or size <= 5.5:
            break
        size -= 0.5
    if (spare := width - sum(least)) < 0:
        return size, [w * width / sum(least) for w in least]
    want = sum(b - n for b, n in zip(best, least))
    share = min(1.0, spare / want) if want else 0.0
    out = [n + (b - n) * share for n, b in zip(least, best)]
    rest = (width - sum(out)) / len(out)
    return size, [w + rest for w in out]


def pdf(title: str, about: list[str], firm: dict[str, str], table: Table, places: list[int], total: bool = True,
        strong: frozenset[int] | set[int] = frozenset()) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A3, A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, TableStyle
    from reportlab.platypus import Table as Grid

    ink, dim = colors.HexColor("#141920"), colors.HexColor("#5E6979")
    head, rows = table
    sheet = landscape(A3 if len(head) > 11 else A4)         # so that a long row of figures is not broken
    size, widths = _fit(head, rows, places, sheet[0] - 24 * mm)
    base = ParagraphStyle("b", fontName="Helvetica", fontSize=8, leading=10.5, textColor=ink)
    right, bold = ParagraphStyle("r", base, alignment=2), ParagraphStyle("h", base, fontName="Helvetica-Bold")
    story = [Paragraph(escape(firm[k]), bold if k == "firm" else base) for k in ("firm", "address", "contact") if firm.get(k)]
    story += [Spacer(1, 4 * mm), Paragraph(escape(title), ParagraphStyle("t", bold, fontSize=14, leading=18))]
    story += [Paragraph(escape(a), ParagraphStyle("a", base, textColor=dim)) for a in about] + [Spacer(1, 4 * mm)]
    base = ParagraphStyle("c", base, fontSize=size, leading=size + 2.5)
    right, bold = ParagraphStyle("cr", base, alignment=2), ParagraphStyle("ch", base, fontName="Helvetica-Bold")
    words = [i == 0 or any(isinstance(row[i], str) and row[i] for row in rows) for i in range(len(head))]

    def show(v, i, last):
        if isinstance(v, date):
            return Paragraph(f"{v:%d/%m/%Y}", right if i else base)
        if i == 0 or isinstance(v, str):
            return Paragraph(escape(str(v or "")).replace("\u2003", "&nbsp;" * 4), bold if last else base)
        text = "" if v is None else indian(v, places[i]).replace("\u2212", "-")
        return Paragraph(f"<b>{text}</b>" if last else text, right)

    data = [[Paragraph(f"<b>{escape(h)}</b>", base if words[i] else right) for i, h in enumerate(head)]]
    data += [[show(v, i, total and n == len(rows) or n - 1 in strong) for i, v in enumerate(row)] for n, row in enumerate(rows, 1)]
    grid = Grid(data, colWidths=widths, repeatRows=1)
    grid.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF1F5")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                              ("LINEBELOW", (0, 0), (-1, -2), 0.25, colors.HexColor("#DDE2E9")), ("LINEABOVE", (0, -1), (-1, -1), 0.8, dim),
                              ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    story.append(grid)

    def foot(canvas, doc):
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(dim)
        canvas.drawString(12 * mm, 8 * mm, f"Samhita · {today():%d %b %Y}")
        canvas.drawRightString(sheet[0] - 12 * mm, 8 * mm, f"Page {doc.page}")

    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=sheet, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=14 * mm,
                      title=title, author="Samhita").build(story, onFirstPage=foot, onLaterPages=foot)
    return out.getvalue()
