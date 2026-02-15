"""PDF report generation using ReportLab."""
import io
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont

# Register Japanese font
pdfmetrics.registerFont(UnicodeCIDFont('HeiseiKakuGo-W5'))

FONT_NAME = 'HeiseiKakuGo-W5'


def _get_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name='JpTitle', fontName=FONT_NAME, fontSize=14, leading=18,
                              alignment=1, spaceAfter=10))
    styles.add(ParagraphStyle(name='JpSubTitle', fontName=FONT_NAME, fontSize=10, leading=14,
                              spaceAfter=6))
    styles.add(ParagraphStyle(name='JpNormal', fontName=FONT_NAME, fontSize=8, leading=10))
    styles.add(ParagraphStyle(name='JpSmall', fontName=FONT_NAME, fontSize=7, leading=9))
    return styles


def _fmt(amount):
    """Format amount with comma separator."""
    if amount is None:
        return '0'
    return f'{int(amount):,}'


def generate_association_report(period, results, items_by_detail, association):
    """Generate association-wide deduction summary report (A4 landscape)."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4),
                            leftMargin=15*mm, rightMargin=15*mm,
                            topMargin=15*mm, bottomMargin=15*mm)
    styles = _get_styles()
    elements = []

    # Title
    elements.append(Paragraph(f'控除結果明細書', styles['JpTitle']))
    elements.append(Paragraph(
        f'{association["name"]}　{period["year_month"]}分', styles['JpSubTitle']))
    elements.append(Spacer(1, 5*mm))

    # Collect all unique deduction item names
    all_item_names = []
    for detail_id, items in items_by_detail.items():
        for item in items:
            if item['item_name'] not in all_item_names:
                all_item_names.append(item['item_name'])

    # Table header
    header = ['コード', '氏名', '診療報酬額']
    header.extend(all_item_names)
    header.extend(['控除合計', '振込額', '徴収額', '最終振込額'])

    # Table data
    data = [header]
    total_reward = 0
    total_deduction = 0
    total_transfer = 0
    total_club_income = 0
    total_net_transfer = 0

    for r in results:
        row = [r['dentist_code'], r['dentist_name'], _fmt(r['reward_amount'])]
        # Fill in each deduction item
        detail_items = items_by_detail.get(r['id'], [])
        for item_name in all_item_names:
            amount = sum(it['amount'] for it in detail_items if it['item_name'] == item_name)
            row.append(_fmt(amount) if amount else '')
        row.extend([_fmt(r['total_deduction']), _fmt(r['transfer_amount']),
                     _fmt(r['club_income']), _fmt(r['net_transfer_amount'])])
        data.append(row)

        total_reward += r['reward_amount'] or 0
        total_deduction += r['total_deduction'] or 0
        total_transfer += r['transfer_amount'] or 0
        total_club_income += r['club_income'] or 0
        total_net_transfer += r['net_transfer_amount'] or 0

    # Total row
    total_row = ['', '合計', _fmt(total_reward)]
    total_row.extend([''] * len(all_item_names))
    total_row.extend([_fmt(total_deduction), _fmt(total_transfer),
                      _fmt(total_club_income), _fmt(total_net_transfer)])
    data.append(total_row)

    col_count = len(header)
    col_widths = [35, 60, 55] + [45] * len(all_item_names) + [55, 55, 45, 55]

    table = Table(data, colWidths=col_widths[:col_count])
    table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), FONT_NAME),
        ('FONTSIZE', (0, 0), (-1, -1), 7),
        ('ALIGN', (2, 0), (-1, -1), 'RIGHT'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('BACKGROUND', (0, 0), (-1, 0), colors.Color(0.85, 0.9, 0.95)),
        ('BACKGROUND', (0, -1), (-1, -1), colors.Color(0.95, 0.95, 0.95)),
        ('FONTSIZE', (0, 0), (-1, 0), 7),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
    ]))
    elements.append(table)

    doc.build(elements)
    buf.seek(0)
    return buf


def generate_dentist_report(period, detail, items, dentist, association):
    """Generate individual dentist deduction report (A4 portrait)."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                            leftMargin=20*mm, rightMargin=20*mm,
                            topMargin=20*mm, bottomMargin=20*mm)
    styles = _get_styles()
    elements = []

    # Title
    elements.append(Paragraph('控除結果通知書', styles['JpTitle']))
    elements.append(Paragraph(
        f'{association["name"]}　{period["year_month"]}分', styles['JpSubTitle']))
    elements.append(Spacer(1, 5*mm))

    elements.append(Paragraph(f'{dentist["name"]} 様　（{dentist["clinic_name"] or ""}）',
                              styles['JpSubTitle']))
    elements.append(Spacer(1, 5*mm))

    # Reward amount
    data = [['診療報酬額', _fmt(detail['reward_amount'])]]

    # Deduction items
    for item in items:
        label = item['item_name']
        if item['item_type'] == 'club_fee' and item['beneficiary_name']:
            label = f'{item["item_name"]}（{item["beneficiary_name"]}）'
        data.append([f'　控除: {label}', _fmt(item['amount'])])

    data.append(['控除合計', _fmt(detail['total_deduction'])])
    data.append(['差引振込額', _fmt(detail['transfer_amount'])])

    if detail['club_income'] > 0:
        data.append(['会費徴収額（加算）', _fmt(detail['club_income'])])

    data.append(['最終振込額', _fmt(detail['net_transfer_amount'])])

    table = Table(data, colWidths=[100*mm, 50*mm])
    table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), FONT_NAME),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('BACKGROUND', (0, 0), (-1, 0), colors.Color(0.85, 0.9, 0.95)),
        ('BACKGROUND', (0, -1), (-1, -1), colors.Color(0.9, 0.95, 0.9)),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    elements.append(table)

    elements.append(Spacer(1, 10*mm))

    # Transfer account info
    if dentist['bank_code'] and dentist['account_number']:
        elements.append(Paragraph('振込先口座', styles['JpSubTitle']))
        acct_data = [
            ['銀行コード', dentist['bank_code']],
            ['支店コード', dentist['branch_code'] or ''],
            ['預金種目', dentist['account_type'] or ''],
            ['口座番号', dentist['account_number']],
            ['口座名義', dentist['account_holder'] or ''],
        ]
        acct_table = Table(acct_data, colWidths=[60*mm, 90*mm])
        acct_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), FONT_NAME),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('TOPPADDING', (0, 0), (-1, -1), 3),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ]))
        elements.append(acct_table)

    doc.build(elements)
    buf.seek(0)
    return buf
