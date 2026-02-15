"""Report routes (PDF generation)."""
from flask import Blueprint, render_template, request, abort, make_response
from flask_login import login_required, current_user
from app.models import get_db
from app.auth.decorators import role_required
from app.reports.pdf_generator import generate_association_report, generate_dentist_report

reports_bp = Blueprint('reports', __name__)

STATUS_LABELS = {
    'draft': '下書き', 'imported': '取込済', 'calculated': '計算済',
    'association_reviewing': '医師会確認中', 'association_approved': '医師会承認済',
    'bank_reviewing': '銀行確認中', 'bank_approved': '銀行承認済', 'exported': '出力済',
}


@reports_bp.route('/settlements/<int:id>/reports')
@login_required
@role_required('bank_admin', 'association_staff', 'dentist')
def reports_page(id):
    db = get_db()
    period = db.execute(
        "SELECT sp.*, a.name as association_name FROM settlement_periods sp "
        "JOIN associations a ON sp.association_id=a.id WHERE sp.id=?", (id,)
    ).fetchone()
    if not period:
        abort(404)
    _check_access(period)

    results = db.execute(
        "SELECT dd.*, d.code as dentist_code, d.name as dentist_name "
        "FROM deduction_details dd JOIN dentists d ON dd.dentist_id=d.id "
        "WHERE dd.settlement_period_id=? ORDER BY d.code", (id,)
    ).fetchall()
    return render_template('reports/list.html', period=period, results=results,
                           status_labels=STATUS_LABELS)


@reports_bp.route('/settlements/<int:id>/reports/association.pdf')
@login_required
@role_required('bank_admin', 'association_staff')
def download_association_report(id):
    db = get_db()
    period = db.execute(
        "SELECT sp.*, a.name as association_name FROM settlement_periods sp "
        "JOIN associations a ON sp.association_id=a.id WHERE sp.id=?", (id,)
    ).fetchone()
    if not period:
        abort(404)
    if current_user.role == 'association_staff' and current_user.association_id != period['association_id']:
        abort(403)

    association = db.execute('SELECT * FROM associations WHERE id=?',
                             (period['association_id'],)).fetchone()
    results = db.execute(
        "SELECT dd.*, d.code as dentist_code, d.name as dentist_name "
        "FROM deduction_details dd JOIN dentists d ON dd.dentist_id=d.id "
        "WHERE dd.settlement_period_id=? ORDER BY d.code", (id,)
    ).fetchall()

    items_by_detail = {}
    for r in results:
        items = db.execute(
            "SELECT ddi.*, d.name as beneficiary_name "
            "FROM deduction_detail_items ddi "
            "LEFT JOIN dentists d ON ddi.beneficiary_dentist_id=d.id "
            "WHERE ddi.deduction_detail_id=?", (r['id'],)
        ).fetchall()
        items_by_detail[r['id']] = items

    buf = generate_association_report(period, results, items_by_detail, association)

    response = make_response(buf.read())
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = \
        f'attachment; filename=deduction_summary_{period["year_month"]}.pdf'
    return response


@reports_bp.route('/settlements/<int:id>/reports/dentist/<int:dentist_id>.pdf')
@login_required
@role_required('bank_admin', 'association_staff', 'dentist')
def download_dentist_report(id, dentist_id):
    db = get_db()
    period = db.execute(
        "SELECT sp.*, a.name as association_name FROM settlement_periods sp "
        "JOIN associations a ON sp.association_id=a.id WHERE sp.id=?", (id,)
    ).fetchone()
    if not period:
        abort(404)
    _check_access(period)
    if current_user.role == 'dentist' and current_user.dentist_id != dentist_id:
        abort(403)

    association = db.execute('SELECT * FROM associations WHERE id=?',
                             (period['association_id'],)).fetchone()
    dentist = db.execute('SELECT * FROM dentists WHERE id=?', (dentist_id,)).fetchone()
    if not dentist:
        abort(404)

    detail = db.execute(
        "SELECT * FROM deduction_details WHERE settlement_period_id=? AND dentist_id=?",
        (id, dentist_id)
    ).fetchone()
    if not detail:
        abort(404)

    items = db.execute(
        "SELECT ddi.*, d.name as beneficiary_name "
        "FROM deduction_detail_items ddi "
        "LEFT JOIN dentists d ON ddi.beneficiary_dentist_id=d.id "
        "WHERE ddi.deduction_detail_id=?", (detail['id'],)
    ).fetchall()

    buf = generate_dentist_report(period, detail, items, dentist, association)

    response = make_response(buf.read())
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = \
        f'attachment; filename=deduction_{dentist["code"]}_{period["year_month"]}.pdf'
    return response


def _check_access(period):
    if current_user.role == 'bank_admin':
        return
    if current_user.role == 'association_staff':
        if current_user.association_id != period['association_id']:
            abort(403)
    elif current_user.role == 'dentist':
        db = get_db()
        dentist = db.execute('SELECT * FROM dentists WHERE id=?',
                             (current_user.dentist_id,)).fetchone()
        if not dentist or dentist['association_id'] != period['association_id']:
            abort(403)
