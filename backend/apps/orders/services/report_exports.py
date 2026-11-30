"""
Report Export Generators (CSV, Excel XLSX, PDF)
----------------------------------------------
Pure-Python + Pillow exporters for admin analytics reports.
No external Excel/PDF dependencies required.
"""

import csv
import io
import zipfile
from xml.sax.saxutils import escape

from django.http import HttpResponse
from PIL import Image, ImageDraw, ImageFont


def _safe_filename(report_type, ext):
    slug = ''.join(ch if ch.isalnum() or ch in '-_' else '_' for ch in str(report_type).lower())
    return f"peekpage_{slug}_report.{ext}"


def export_report_csv(*, report_type, title, subtitle, summary_items, columns, rows, disclaimer=''):
    buf = io.StringIO()
    # Write UTF-8 BOM so Microsoft Excel renders Bengali & ₹ characters cleanly
    buf.write('\ufeff')
    writer = csv.writer(buf)

    from utils.security_validation import sanitize_csv_cell
    writer.writerow([sanitize_csv_cell(title)])
    writer.writerow([sanitize_csv_cell(subtitle)])
    if disclaimer:
        writer.writerow(['Note:', sanitize_csv_cell(disclaimer)])
    writer.writerow([])

    if summary_items:
        writer.writerow(['Summary Metric', 'Value'])
        for label, value in summary_items:
            writer.writerow([sanitize_csv_cell(label), sanitize_csv_cell(value)])
        writer.writerow([])

    writer.writerow([sanitize_csv_cell(header) for _key, header in columns])
    for row in rows:
        writer.writerow([sanitize_csv_cell(row.get(key, '')) for key, _header in columns])

    response = HttpResponse(buf.getvalue(), content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{_safe_filename(report_type, "csv")}"'
    return response


def _col_letter(idx):
    """1-based column index to Excel column letters (1 -> A, 27 -> AA)."""
    letters = ''
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def _build_xlsx_bytes(*, title, subtitle, summary_items, columns, rows, disclaimer=''):
    sheet_rows = []
    sheet_rows.append([title])
    sheet_rows.append([subtitle])
    if disclaimer:
        sheet_rows.append([f'Notice: {disclaimer}'])
    sheet_rows.append([])

    if summary_items:
        sheet_rows.append(['Summary Metric', 'Value'])
        for label, value in summary_items:
            sheet_rows.append([str(label), str(value)])
        sheet_rows.append([])

    sheet_rows.append([header for _key, header in columns])
    for row in rows:
        sheet_rows.append([row.get(key, '') for key, _header in columns])

    row_xml_parts = []
    for r_idx, row_vals in enumerate(sheet_rows, start=1):
        cells_xml = []
        for c_idx, val in enumerate(row_vals, start=1):
            ref = f"{_col_letter(c_idx)}{r_idx}"
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                cells_xml.append(f'<c r="{ref}" t="n"><v>{val}</v></c>')
            else:
                text = escape(str(val if val is not None else ''))
                cells_xml.append(f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>')
        row_xml_parts.append(f'<row r="{r_idx}">{"".join(cells_xml)}</row>')

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(row_xml_parts)}</sheetData>'
        '</worksheet>'
    )

    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '</Types>'
    )

    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        '</Relationships>'
    )

    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Report" sheetId="1" r:id="rId1"/></sheets>'
        '</workbook>'
    )

    workbook_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet1.xml"/>'
        '</Relationships>'
    )

    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('[Content_Types].xml', content_types_xml)
        zf.writestr('_rels/.rels', rels_xml)
        zf.writestr('xl/workbook.xml', workbook_xml)
        zf.writestr('xl/_rels/workbook.xml.rels', workbook_rels_xml)
        zf.writestr('xl/worksheets/sheet1.xml', sheet_xml)
    return out.getvalue()


def export_report_xlsx(*, report_type, title, subtitle, summary_items, columns, rows, disclaimer=''):
    xlsx_bytes = _build_xlsx_bytes(
        title=title,
        subtitle=subtitle,
        summary_items=summary_items,
        columns=columns,
        rows=rows,
        disclaimer=disclaimer,
    )
    response = HttpResponse(
        xlsx_bytes,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = f'attachment; filename="{_safe_filename(report_type, "xlsx")}"'
    return response


def _ascii_safe(text):
    """Replace unsupported glyphs like ₹ for Pillow default bitmap font."""
    s = str(text if text is not None else '')
    return s.replace('₹', 'INR ').encode('latin-1', errors='replace').decode('latin-1')


def export_report_pdf(*, report_type, title, subtitle, summary_items, columns, rows, disclaimer=''):
    """Generate a multi-page A4 Landscape PDF using Pillow."""
    page_w, page_h = 1190, 842  # A4 landscape @ ~100dpi
    margin = 42
    font = ImageFont.load_default()

    pages = []

    def new_page(page_num):
        img = Image.new('RGB', (page_w, page_h), '#FAF6F0')  # linen background
        draw = ImageDraw.Draw(img)
        draw.rectangle([0, 0, page_w, 64], fill='#1E1B18')
        draw.text((margin, 16), _ascii_safe(f'PeekPage Atelier - {title}'), fill='#FAF6F0', font=font)
        draw.text((margin, 36), _ascii_safe(subtitle), fill='#D6CCC2', font=font)
        draw.text((page_w - margin - 70, 26), f'Page {page_num}', fill='#D6CCC2', font=font)
        return img, draw, 82

    img, draw, y = new_page(1)

    if disclaimer:
        draw.rectangle([margin, y, page_w - margin, y + 28], fill='#FEF3C7', outline='#F59E0B')
        draw.text((margin + 10, y + 8), _ascii_safe(f'NOTE: {disclaimer[:145]}'), fill='#92400E', font=font)
        y += 38

    if summary_items:
        box_cols = min(4, len(summary_items))
        box_w = (page_w - 2 * margin - (box_cols - 1) * 12) // max(1, box_cols)
        for idx, (label, value) in enumerate(summary_items[:8]):
            col_i = idx % box_cols
            row_i = idx // box_cols
            bx = margin + col_i * (box_w + 12)
            by = y + row_i * 54
            draw.rectangle([bx, by, bx + box_w, by + 46], fill='#FFFFFF', outline='#DFD6CA')
            draw.text((bx + 10, by + 8), _ascii_safe(label[:32]), fill='#6B6259', font=font)
            draw.text((bx + 10, by + 24), _ascii_safe(str(value)[:28]), fill='#1E1B18', font=font)
        total_summary_rows = (min(8, len(summary_items)) + box_cols - 1) // box_cols
        y += total_summary_rows * 54 + 12

    num_cols = max(1, len(columns))
    table_w = page_w - 2 * margin
    col_w = table_w // num_cols

    def draw_table_header(cur_draw, cur_y):
        cur_draw.rectangle([margin, cur_y, page_w - margin, cur_y + 26], fill='#EDE4D8', outline='#DFD6CA')
        for c_i, (_key, header) in enumerate(columns):
            cx = margin + c_i * col_w + 6
            max_chars = max(6, col_w // 7)
            cur_draw.text((cx, cur_y + 7), _ascii_safe(header[:max_chars]), fill='#1E1B18', font=font)
        return cur_y + 26

    y = draw_table_header(draw, y)

    for r_idx, row in enumerate(rows):
        if y + 24 > page_h - margin:
            pages.append(img)
            img, draw, y = new_page(len(pages) + 1)
            y = draw_table_header(draw, y)

        bg = '#FFFFFF' if r_idx % 2 == 0 else '#FAF6F0'
        draw.rectangle([margin, y, page_w - margin, y + 22], fill=bg, outline='#EDE4D8')
        for c_i, (key, _header) in enumerate(columns):
            cx = margin + c_i * col_w + 6
            max_chars = max(6, col_w // 7)
            val = str(row.get(key, ''))
            draw.text((cx, y + 5), _ascii_safe(val[:max_chars]), fill='#1E1B18', font=font)
        y += 22

    if not rows:
        draw.text((margin + 10, y + 14), 'No records found for the selected date range.', fill='#6B6259', font=font)

    pages.append(img)

    pdf_buf = io.BytesIO()
    pages[0].save(
        pdf_buf,
        format='PDF',
        resolution=100.0,
        save_all=True,
        append_images=pages[1:],
    )

    response = HttpResponse(pdf_buf.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{_safe_filename(report_type, "pdf")}"'
    return response
