"""PDF layout and shared pagination. No network or browser is needed to export."""

from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, Table, TableStyle

WIDTH, HEIGHT = A4
MARGIN = 32
CONTENT = WIDTH - 2 * MARGIN
BALANCE_WIDTHS = [CONTENT * .36] + [CONTENT * .16] * 4
STOCK_WIDTHS = [(CONTENT - 18) / 2 * .57, (CONTENT - 18) / 2 * .43]
BODY_HEIGHT = HEIGHT - 180
INK = colors.HexColor('#252333')
BRAND = colors.HexColor('#7240a8')


def font_setup():
    if 'Inventory' not in pdfmetrics.getRegisteredFontNames():
        folder = Path(__file__).with_name('fonts')
        pdfmetrics.registerFont(TTFont('Inventory', str(folder / 'LiberationSans-Regular.ttf')))
        pdfmetrics.registerFont(TTFont('InventoryBold', str(folder / 'LiberationSans-Bold.ttf')))


def paragraph(text, right=False, bold=False, size=8):
    font_setup()
    style = ParagraphStyle('inventory', fontName='InventoryBold' if bold else 'Inventory',
                           fontSize=size, leading=size * 1.3, textColor=INK,
                           alignment=TA_RIGHT if right else 0, wordWrap='CJK')
    if isinstance(text, list):
        text = '<br/>'.join(escape(('' if n == 0 else '+ ') + part) for n, part in enumerate(text))
    else:
        text = escape(str(text))
    return Paragraph(text, style)


def cells(row, kind):
    if kind == 'balances':
        return [row['name'], row['opening'], row['incoming'], row['outgoing'], row['closing']]
    return [row['name'], row['stock']]


def chunks(rows, kind):
    """Keep category headers with their first row and repeat them on new pages."""
    widths = BALANCE_WIDTHS if kind == 'balances' else STOCK_WIDTHS
    headers = ['Item', 'Opening', 'In', 'Out', 'Closing'] if kind == 'balances' else ['Item', 'Stock']
    header_height = max(paragraph(header, n > 0, bold=True).wrap(widths[n] - 12, 100000)[1]
                        for n, header in enumerate(headers)) + 10
    current, used, category = [], header_height, None
    for row in rows:
        height = max(paragraph(value, n > 0).wrap(widths[n] - 12, 100000)[1]
                     for n, value in enumerate(cells(row, kind))) + 10
        category_height = paragraph(row['category'], bold=True).wrap(sum(widths) - 12, 100000)[1] + 10
        if height + header_height + category_height > BODY_HEIGHT:
            raise ValueError('An item is too long to fit on a report page. Shorten its name or attributes.')
        group_height = category_height if row['category'] != category else 0
        if current and used + height + group_height > BODY_HEIGHT:
            yield current
            current, used, category = [], header_height, None
            group_height = category_height
        current.append(row)
        used += height + group_height
        category = row['category']
    if current:
        yield current


def paginate_report(report):
    font_setup()
    pages = [{'kind': 'summary', 'title': 'Inventory & Purchasing Summary'}]
    balances = list(chunks(report['balances'], 'balances')) or [[]]
    pages.extend({'kind': 'balances', 'title': 'Reconciliation', 'rows': rows} for rows in balances)
    columns = list(chunks(report['register'], 'stock')) or [[]]
    pages.extend({'kind': 'stock', 'title': 'Current stock', 'left': columns[n],
                  'right': columns[n + 1] if n + 1 < len(columns) else []}
                 for n in range(0, len(columns), 2))
    return pages


def draw_table(pdf, headers, rows, widths, x, top, grouped=False):
    data = [[paragraph(h, n > 0, True) for n, h in enumerate(headers)]]
    group_indexes, category = [], None
    for row in rows:
        if grouped and row['category'] != category:
            category = row['category']
            group_indexes.append(len(data))
            data.append([paragraph(category, bold=True)] + [''] * (len(headers) - 1))
        values = cells(row, 'balances' if len(headers) == 5 else 'stock') if grouped else row
        data.append([paragraph(v, n > 0) for n, v in enumerate(values)])
    if len(data) == 1:
        data.append([paragraph('No records')] + [''] * (len(headers) - 1))
    table = Table(data, colWidths=widths)
    styles = [('VALIGN', (0, 0), (-1, -1), 'TOP'),
              ('LEFTPADDING', (0, 0), (-1, -1), 6), ('RIGHTPADDING', (0, 0), (-1, -1), 6),
              ('TOPPADDING', (0, 0), (-1, -1), 5), ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
              ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f4f2f6')),
              ('LINEBELOW', (0, 0), (-1, -1), .35, colors.HexColor('#dedce5'))]
    for index in group_indexes:
        styles.extend([('SPAN', (0, index), (-1, index)),
                       ('BACKGROUND', (0, index), (-1, index), colors.HexColor('#f4f2f6'))])
    table.setStyle(TableStyle(styles))
    _, height = table.wrap(sum(widths), 100000)
    table.drawOn(pdf, x, top - height)
    return top - height


def report_pdf(report, output):
    """Write all planned pages to a seekable file (spooled to disk for large reports)."""
    font_setup()
    pdf = canvas.Canvas(output, pagesize=A4, pageCompression=1)
    pdf.setTitle('Inventory report')
    pdf.setAuthor('PrintSys')
    for index, page in enumerate(report['pages'], 1):
        pdf.setFillColor(BRAND)
        pdf.setFont('InventoryBold', 9)
        pdf.drawString(MARGIN, HEIGHT - 34, 'PrintSys')
        title = paragraph(page['title'], bold=True, size=18)
        _, title_height = title.wrap(CONTENT, 1000)
        title.drawOn(pdf, MARGIN, HEIGHT - 50 - title_height)
        pdf.setFillColor(INK)
        pdf.setFont('Inventory', 8)
        scope = f"{report['start']:%d %b %Y} - {report['end']:%d %b %Y} | {report['scope']}"
        if page['kind'] == 'stock':
            scope = f"All categories | As of {report['generated']:%d %b %Y, %H:%M %Z}"
        # Keep scope in the downloaded file even though dashboard filters already
        # provide this context around the on-screen preview.
        scope_text = paragraph(scope, size=8)
        _, scope_height = scope_text.wrap(CONTENT, 1000)
        scope_text.drawOn(pdf, MARGIN, HEIGHT - 58 - title_height - scope_height)
        top = HEIGHT - 104 - max(0, title_height - 24) - max(0, scope_height - 11)
        if page['kind'] == 'balances':
            draw_table(pdf, ['Item', 'Opening', 'In', 'Out', 'Closing'], page['rows'], BALANCE_WIDTHS, MARGIN, top, True)
        elif page['kind'] == 'stock':
            for column, rows in enumerate([page['left'], page['right']]):
                if column and not rows:
                    continue
                draw_table(pdf, ['Item', 'Stock'], rows, STOCK_WIDTHS, MARGIN + column * (sum(STOCK_WIDTHS) + 18), top, True)
        else:
            summary(pdf, report, top)
        pdf.setStrokeColor(colors.HexColor('#dedce5'))
        pdf.line(MARGIN, 39, WIDTH - MARGIN, 39)
        pdf.setFillColor(INK)
        pdf.setFont('Inventory', 7)
        pdf.drawString(MARGIN, 26, f"Generated {report['generated']:%d %b %Y, %H:%M %Z}")
        pdf.drawRightString(WIDTH - MARGIN, 26, f"Page {index} of {len(report['pages'])}")
        pdf.showPage()
    pdf.save()
    output.seek(0)


def heading(pdf, text, x, y):
    pdf.setFont('InventoryBold', 10)
    pdf.setFillColor(INK)
    pdf.drawString(x, y, text)


def summary(pdf, report, top):
    from math import cos, sin, pi
    left_width = (CONTENT - 18) / 2
    heading(pdf, 'Transactions by category', MARGIN, top)
    cx, cy, radius = MARGIN + left_width / 2, top - 78, 58
    chart = report['categories']
    for part in chart:
        pdf.setFillColor(colors.HexColor(part['color']))
        pdf.wedge(cx - radius, cy - radius, cx + radius, cy + radius,
                  startAng=-part['start'] * 180 / pi, extent=-part['sweep'] * 180 / pi, stroke=0, fill=1)
        mid = part['start'] + part['sweep'] / 2
        label_radius = 0 if part['single'] else radius * .61
        if part['sweep'] > .14:
            pdf.setFillColor(colors.white)
            pdf.setFont('InventoryBold', 8)
            pdf.drawCentredString(cx + label_radius*cos(mid), cy - label_radius*sin(mid) - 3, part['percent'] + '%')
    if not chart:
        heading(pdf, 'No transactions', MARGIN, top - 45)
    legend_y = top - 150
    for part in chart:
        pdf.setFillColor(colors.HexColor(part['color']))
        pdf.rect(MARGIN, legend_y, 6, 6, fill=1, stroke=0)
        text = paragraph(part['name'], size=8)
        _, height = text.wrap(left_width - 15, 1000)
        text.drawOn(pdf, MARGIN + 12, legend_y + 6 - height)
        legend_y -= height + 6
    x = MARGIN + left_width + 18
    supplier_bottom = top
    if report.get('can_view_suppliers', True):
        heading(pdf, 'Top 10 suppliers', x, top)
        supplier_bottom = draw_table(pdf, ['Supplier', 'Purchases (₱)'],
                                    [[r['supplier__name'], r['value_display']] for r in report['suppliers']],
                                    [left_width * .60, left_width * .40], x, top - 12)
        if report['missing_prices']:
            note = paragraph(f"{report['missing_prices']} unpriced deposits excluded", size=7)
            _, h = note.wrap(left_width, 1000)
            note.drawOn(pdf, x, supplier_bottom - h - 8)
            supplier_bottom -= h + 8
    items_top = min(top - 230, legend_y - 28, supplier_bottom - 28)
    heading(pdf, 'Top 10 items', MARGIN, items_top)
    draw_table(pdf, ['Item', 'In', 'Out', 'Transactions'],
               [[r['name'], r['incoming'], r['outgoing'], str(r['transactions'])] for r in report['top_items']],
               [CONTENT * .40, CONTENT * .23, CONTENT * .23, CONTENT * .14], MARGIN, items_top - 12)
