"""Transfer data export routes."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, make_response
from flask_login import login_required, current_user
from app.models import get_db
from app.auth.decorators import role_required
from app.transfers.zengin import generate_zengin_file

transfers_bp = Blueprint('transfers', __name__)

STATUS_LABELS = {
    'draft': '下書き', 'imported': '取込済', 'calculated': '計算済',
    'association_reviewing': '医師会確認中', 'association_approved': '医師会承認済',
    'bank_reviewing': '銀行確認中', 'bank_approved': '銀行承認済', 'exported': '出力済',
}


@transfers_bp.route('/settlements/<int:id>/transfer', methods=['GET', 'POST'])
@login_required
@role_required('bank_admin')
def transfer_page(id):
    db = get_db()
    period = db.execute(
        "SELECT sp.*, a.name as association_name FROM settlement_periods sp "
        "JOIN associations a ON sp.association_id=a.id WHERE sp.id=?", (id,)
    ).fetchone()
    if not period:
        abort(404)

    if request.method == 'POST':
        if period['status'] != 'bank_approved':
            flash('銀行承認済のステータスでのみ振込データを出力できます。', 'danger')
            return redirect(url_for('transfers.transfer_page', id=id))

        association = db.execute('SELECT * FROM associations WHERE id=?',
                                 (period['association_id'],)).fetchone()

        # Get deduction details with dentist info
        rows = db.execute(
            "SELECT dd.*, d.code, d.name, d.name_kana, d.bank_code, d.branch_code, "
            "d.account_type, d.account_number, d.account_holder "
            "FROM deduction_details dd JOIN dentists d ON dd.dentist_id=d.id "
            "WHERE dd.settlement_period_id=? ORDER BY d.code", (id,)
        ).fetchall()

        details_with_dentists = [(r, r) for r in rows]

        # Build bank branches lookup
        all_codes = set()
        all_codes.add((association['bank_code'], association['branch_code']))
        for r in rows:
            if r['bank_code'] and r['branch_code']:
                all_codes.add((r['bank_code'], r['branch_code']))

        branches = db.execute('SELECT * FROM bank_branches').fetchall()
        lookup = {}
        for b in branches:
            lookup[(b['bank_code'], b['branch_code'])] = b

        file_content, total_count, total_amount = generate_zengin_file(
            association, details_with_dentists, lookup)

        file_name = f'transfer_{association["code"]}_{period["year_month"]}.dat'

        # Log export
        db.execute(
            "INSERT INTO transfer_data "
            "(settlement_period_id, file_name, total_count, total_amount, exported_by) "
            "VALUES (?,?,?,?,?)",
            (id, file_name, total_count, total_amount, current_user.id)
        )
        db.execute(
            "UPDATE settlement_periods SET status='exported', "
            "updated_at=datetime('now','localtime') WHERE id=?", (id,))
        db.commit()

        response = make_response(file_content)
        response.headers['Content-Type'] = 'application/octet-stream'
        response.headers['Content-Disposition'] = f'attachment; filename={file_name}'
        return response

    transfer_logs = db.execute(
        "SELECT td.*, u.display_name as exported_by_name "
        "FROM transfer_data td JOIN users u ON td.exported_by=u.id "
        "WHERE td.settlement_period_id=? ORDER BY td.exported_at DESC", (id,)
    ).fetchall()

    return render_template('transfers/page.html', period=period,
                           transfer_logs=transfer_logs, status_labels=STATUS_LABELS)
