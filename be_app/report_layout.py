"""Shared report pagination, navigation and publication tables."""

import io
import math
import re
from functools import lru_cache
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import Image, LongTable, PageBreak, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from be_app.report_fonts import register_pdf_font


class OutlinePDF(SimpleDocTemplate):
    """Use emitted heading paragraphs, so destinations follow pagination."""

    def afterFlowable(self, flowable):
        if isinstance(flowable, Paragraph):
            match = re.fullmatch(r"Heading([1-4])", flowable.style.name)
            if match:
                self.add_heading_outline(int(match[1]) - 1, flowable.getPlainText(), flowable)

    def add_heading_outline(self, level, title, heading=None):
        previous = getattr(self, "_outline_level", -1)
        level = min(level, previous + 1)
        self._outline_level = level
        key = f"heading_{getattr(self, '_outline_count', 0)}"
        self._outline_count = getattr(self, "_outline_count", 0) + 1
        if heading is None:
            self.canv.bookmarkPage(key)
        else:
            top = self.frame._y + heading.height + heading.getSpaceAfter()
            self.canv.bookmarkPage(key, fit="FitH", top=top)
        self.canv.addOutlineEntry(title, key, level=level, closed=level > 0)
        return key


def style_word(doc, *, vietnamese=True):
    """Use native heading styles and consistent A4 margins."""
    font = "Times New Roman" if vietnamese else "Arial"
    for section in doc.sections:
        section.page_width, section.page_height = Cm(21), Cm(29.7)
        section.left_margin, section.right_margin = Cm(3), Cm(1.8)
        section.top_margin = section.bottom_margin = Cm(2)
    for name in ("Normal", "Title", "Caption", *(f"Heading {n}" for n in range(1, 5))):
        style = doc.styles[name]
        style.font.name = font
        style.font.color.rgb = RGBColor(0, 0, 0)
        fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for attr in list(fonts.attrib):
            if "theme" in attr.lower():
                del fonts.attrib[attr]
        for attr in ("eastAsia", "cs"):
            fonts.set(qn(f"w:{attr}"), font)
        style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        properties = style.element.get_or_add_pPr()
        for border in properties.findall(qn("w:pBdr")):
            properties.remove(border)
    doc.styles["Title"].font.size = Pt(19)
    doc.styles["Title"].font.bold = True
    for level, size in enumerate((14, 12, 11, 10), 1):
        style = doc.styles[f"Heading {level}"]
        style.font.size = Pt(size)
        style.font.bold = True
        style.paragraph_format.keep_with_next = True


def format_word_table(table, *, header=True):
    for index, row in enumerate(table.rows):
        prop = row._tr.get_or_add_trPr()
        if index == 0 and header and prop.find(qn("w:tblHeader")) is None:
            prop.append(OxmlElement("w:tblHeader"))
        if prop.find(qn("w:cantSplit")) is None:
            prop.append(OxmlElement("w:cantSplit"))
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
                if index == 0 and header:
                    for run in paragraph.runs:
                        run.bold = True


def word_table(doc, headers, rows):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    for index, values in enumerate((headers, *rows)):
        row = table.rows[0] if index == 0 else table.add_row()
        properties = row._tr.get_or_add_trPr()
        properties.append(OxmlElement("w:cantSplit"))
        if index == 0:
            properties.append(OxmlElement("w:tblHeader"))
        for cell, value in zip(row.cells, values, strict=True):
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.space_after = Pt(3)
            paragraph.paragraph_format.space_before = Pt(3)
            run = paragraph.add_run(str(value))
            run.font.size = Pt(9)
            if index == 0:
                run.bold = True
            if index == 0:
                fill = OxmlElement("w:shd")
                fill.set(qn("w:fill"), "E8EEF2")
                cell._tc.get_or_add_tcPr().append(fill)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def word_figure(doc, png, caption):
    section = doc.sections[-1]
    width = section.page_width - section.left_margin - section.right_margin
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.keep_with_next = True
    paragraph.add_run().add_picture(io.BytesIO(png), width=width)
    label = doc.add_paragraph(caption, style="Caption")
    label.paragraph_format.keep_together = True


def pdf_table(headers, rows, width, font, *, repeat=True, widths=None):
    style = ParagraphStyle("TableCell", fontName=font, fontSize=8, leading=10)
    widths = widths or [width / len(headers)] * len(headers)

    @lru_cache(maxsize=1024)
    def text_width(value):
        return stringWidth(value, font, 8)

    def cell(value, column_width):
        value = str(value)
        if "\n" not in value and text_width(value) <= column_width - 12:
            return value
        return Paragraph(escape(value).replace("\n", "<br/>"), style)

    values = [
        [cell(value, column_width) for value, column_width in zip(row, widths, strict=True)]
        for row in (headers, *rows)
    ]
    table = LongTable(values, colWidths=widths, repeatRows=int(repeat), splitInRow=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), font, 8, 10),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF2") if repeat else colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D3D9DF")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return table


def pdf_picture(png, width, *, max_height=340):
    picture = Image(io.BytesIO(png))
    ratio = min(width / picture.imageWidth, max_height / picture.imageHeight)
    picture.drawWidth, picture.drawHeight = picture.imageWidth * ratio, picture.imageHeight * ratio
    return picture


def standard_template_pdf(word, title, *, footer=""):
    """Render the paragraphs, data tables and images produced by the standard templates."""
    source = Document(io.BytesIO(word))
    font = register_pdf_font("BEUnicode")
    output = io.BytesIO()
    report = OutlinePDF(output, pagesize=A4, leftMargin=3 * cm, rightMargin=1.8 * cm,
                        topMargin=2 * cm, bottomMargin=2 * cm, title=title)
    body_width = report.width - 12
    blocks = []
    for block in source.iter_inner_content():
        if hasattr(block, "rows"):
            rows = [[cell.text for cell in row.cells] for row in block.rows]
            if not rows:
                continue
            repeat = block.rows[0]._tr.xpath("./w:trPr/w:tblHeader") != []
            weights = [cell.width or column.width or 1
                       for cell, column in zip(block.rows[0].cells, block.columns, strict=True)]
            widths = [body_width * value / sum(weights) for value in weights]
            blocks.extend([pdf_table(rows[0], rows[1:], body_width, font, repeat=repeat, widths=widths),
                           Spacer(1, 5)])
            continue
        if block._p.xpath('.//w:br[@w:type="page"]'):
            blocks.append(PageBreak())
            continue
        for image in block._p.xpath(".//a:blip"):
            blob = block.part.related_parts[image.get(qn("r:embed"))].blob
            picture = pdf_picture(blob, body_width)
            picture.keepWithNext = bool(block.paragraph_format.keep_with_next)
            blocks.append(picture)
        if not block.text.strip():
            continue
        match = re.fullmatch(r"Heading ([1-4])", block.style.name)
        level = int(match[1]) if match else None
        points = [r.font.size.pt for r in block.runs if r.font.size is not None]
        size = max(8, min(max(points, default=10), 17))
        bold = bool(level) or bool(block.runs and all(r.bold for r in block.runs))
        alignment = {
            WD_ALIGN_PARAGRAPH.CENTER: TA_CENTER, WD_ALIGN_PARAGRAPH.RIGHT: TA_RIGHT,
        }.get(block.alignment, TA_LEFT)
        style = ParagraphStyle(
            f"Heading{level}" if level else "Body", fontName=font, fontSize=size, leading=size * 1.26,
            alignment=alignment, spaceBefore=6 if level else 0, spaceAfter=4,
            keepWithNext=bool(level or block.paragraph_format.keep_with_next),
        )
        value = escape(block.text).replace("\n", "<br/>")
        blocks.append(Paragraph(f"<b>{value}</b>" if bold else value, style))

    def page(canvas, document):
        canvas.setFont(font, 8)
        canvas.drawString(document.leftMargin, 32, footer)
        canvas.drawRightString(A4[0] - document.rightMargin, 32, str(document.page))

    report.build(blocks, onFirstPage=page, onLaterPages=page)
    return output.getvalue()


def table_panels(frame, *, keys=(), max_columns=8):
    """Split wide listings across panels, repeating identifiers for row alignment."""
    identifiers = [key for key in keys if key in frame.columns]
    payload = [column for column in frame.columns if column not in identifiers]
    count = max_columns - len(identifiers)
    groups = [identifiers + payload[i:i + count] for i in range(0, len(payload), count)]
    for columns in groups or [identifiers]:
        if not columns:
            continue
        def display(value):
            if value is None or str(value) in ("<NA>", "NaT"):
                return "—"
            if isinstance(value, float):
                return f"{value:.9g}" if math.isfinite(value) else "—"
            return str(value)

        yield [str(c) for c in columns], [
            [display(value) for value in row]
            for row in frame[columns].itertuples(index=False, name=None)
        ]
