"""Settlement management routes."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import login_required, current_user
from app.models import get_db
from app.auth.decorators import role_required
from app.settlements.calculator import calculate_deductions
from app.settlements.csv_importer import import_csv

settlements_bp = Blueprint('settlements', __name__, url_prefix='/settlements')

STATUS_LABELS = {
    'draft': '下書き', 'imported': '取込済', 'calculated': '計算済',
    'association_reviewing': '医師会確認中', 'association_approved': '医師会承認済',
    'bank_reviewing': '銀行確認中', 'bank_approved': '銀行承認済', 'exported': '出力済',
}


@settlements_bp.route('/')
@login_required
@role_required('bank_admin', 'association_staff')
def list_settlements():
    db = get_db()
    if current_user.role == 'bank_admin':
        settlements = db.execute(
            "SELECT sp.*, a.name as association_name FROM settlement_periods sp "
            "JOIN associations a ON sp.association_id=a.id ORDER BY sp.year_month DESC, a.name"
        ).fetchall()
    else:
        settlements = db.execute(
            "SELECT sp.*, a.name as association_name FROM settlement_periods sp "
            "JOIN associations a ON sp.association_id=a.id "
            "WHERE sp.association_id=? ORDER BY sp.year_month DESC",
            (current_user.association_id,)
        ).fetchall()
    associations = db.execute('SELECT * FROM associations WHERE is_active=1 ORDER BY name').fetchall()
    return render_template('settlements/list.html', settlements=settlements,
                           associations=associations, status_labels=STATUS_LABELS)


@settlements_bp.route('/create', methods=['POST'])
@login_required
@role_required('bank_admin')
def create_settlement():
    db = get_db()
    association_id = int(request.form['association_id'])
    year_month = request.form['year_month'].strip()
    try:
        db.execute(
            "INSERT INTO settlement_periods (association_id, year_month) VALUES (?,?)",
            (association_id, year_month)
        )
        db.commit()
        flash('精算期間を作成しました。', 'success')
    except Exception as e:
        flash(f'エラー: {e}', 'danger')
    return redirect(url_for('settlements.list_settlements'))


@settlements_bp.route('/<int:id>')
@login_required
@role_required('bank_admin', 'association_staff')
def view_settlement(id):
    db = get_db()
    period = db.execute(
        "SELECT sp.*, a.name as association_name FROM settlement_periods sp "
        "JOIN associations a ON sp.association_id=a.id WHERE sp.id=?", (id,)
    ).fetchone()
    if not period:
        abort(404)
    if current_user.role == 'association_staff' and current_user.association_id != period['association_id']:
        abort(403)
    rewards = db.execute(
        "SELECT rd.*, d.code as dentist_code, d.name as dentist_name "
        "FROM reward_data rd JOIN dentists d ON rd.dentist_id=d.id "
        "WHERE rd.settlement_period_id=? ORDER BY d.code", (id,)
    ).fetchall()
    import_logs = db.execute(
        "SELECT * FROM csv_import_logs WHERE settlement_period_id=? ORDER BY created_at DESC", (id,)
    ).fetchall()
    return render_template('settlements/view.html', period=period, rewards=rewards,
                           import_logs=import_logs, status_labels=STATUS_LABELS)


# --- Import ---

@settlements_bp.route('/<int:id>/import', methods=['GET', 'POST'])
@login_required
@role_required('bank_admin')
def import_rewards(id):
    db = get_db()
    period = db.execute(
        "SELECT sp.*, a.name as association_name FROM settlement_periods sp "
        "JOIN associations a ON sp.association_id=a.id WHERE sp.id=?", (id,)
    ).fetchone()
    if not period:
        abort(404)

    if request.method == 'POST':
        if 'csv_file' in request.files and request.files['csv_file'].filename:
            file = request.files['csv_file']
            result = import_csv(id, file)
            if result['errors']:
                flash(f"取込完了: {result['success']}/{result['total']}件成功, "
                      f"{len(result['errors'])}件エラー", 'warning')
                for err in result['errors'][:10]:
                    flash(err, 'danger')
            else:
                flash(f"取込完了: {result['success']}件成功", 'success')
        else:
            # Manual input
            dentist_id = request.form.get('dentist_id')
            reward_amount = request.form.get('reward_amount')
            if dentist_id and reward_amount:
                try:
                    db.execute(
                        "INSERT OR REPLACE INTO reward_data "
                        "(settlement_period_id, dentist_id, reward_amount, import_source) "
                        "VALUES (?,?,?,'manual')",
                        (id, int(dentist_id), float(reward_amount))
                    )
                    if period['status'] == 'draft':
                        db.execute(
                            "UPDATE settlement_periods SET status='imported', "
                            "updated_at=datetime('now','localtime') WHERE id=?", (id,))
                    db.commit()
                    flash('診療報酬データを登録しました。', 'success')
                except Exception as e:
                    flash(f'エラー: {e}', 'danger')
        return redirect(url_for('settlements.import_rewards', id=id))

    dentists = db.execute(
        "SELECT * FROM dentists WHERE association_id=? AND is_active=1 ORDER BY code",
        (period['association_id'],)
    ).fetchall()
    rewards = db.execute(
        "SELECT rd.*, d.code as dentist_code, d.name as dentist_name "
        "FROM reward_data rd JOIN dentists d ON rd.dentist_id=d.id "
        "WHERE rd.settlement_period_id=? ORDER BY d.code", (id,)
    ).fetchall()
    return render_template('settlements/import.html', period=period, dentists=dentists,
                           rewards=rewards, status_labels=STATUS_LABELS)


# --- Calculate ---

@settlements_bp.route('/<int:id>/calculate', methods=['GET', 'POST'])
@login_required
@role_required('bank_admin')
def calculate(id):
    db = get_db()
    period = db.execute(
        "SELECT sp.*, a.name as association_name FROM settlement_periods sp "
        "JOIN associations a ON sp.association_id=a.id WHERE sp.id=?", (id,)
    ).fetchone()
    if not period:
        abort(404)

    if request.method == 'POST':
        try:
            calculate_deductions(id)
            flash('控除計算が完了しました。', 'success')
        except ValueError as e:
            flash(f'エラー: {e}', 'danger')
        return redirect(url_for('settlements.calculate', id=id))

    results = db.execute(
        "SELECT dd.*, d.code as dentist_code, d.name as dentist_name "
        "FROM deduction_details dd JOIN dentists d ON dd.dentist_id=d.id "
        "WHERE dd.settlement_period_id=? ORDER BY d.code", (id,)
    ).fetchall()
    return render_template('settlements/calculate.html', period=period, results=results,
                           status_labels=STATUS_LABELS)


# --- Results ---

@settlements_bp.route('/<int:id>/results')
@login_required
@role_required('bank_admin', 'association_staff')
def results(id):
    db = get_db()
    period = db.execute(
        "SELECT sp.*, a.name as association_name FROM settlement_periods sp "
        "JOIN associations a ON sp.association_id=a.id WHERE sp.id=?", (id,)
    ).fetchone()
    if not period:
        abort(404)
    if current_user.role == 'association_staff' and current_user.association_id != period['association_id']:
        abort(403)
    results = db.execute(
        "SELECT dd.*, d.code as dentist_code, d.name as dentist_name "
        "FROM deduction_details dd JOIN dentists d ON dd.dentist_id=d.id "
        "WHERE dd.settlement_period_id=? ORDER BY d.code", (id,)
    ).fetchall()
    return render_template('settlements/results.html', period=period, results=results,
                           status_labels=STATUS_LABELS)


@settlements_bp.route('/<int:id>/results/<int:dentist_id>')
@login_required
@role_required('bank_admin', 'association_staff')
def result_detail(id, dentist_id):
    db = get_db()
    period = db.execute(
        "SELECT sp.*, a.name as association_name FROM settlement_periods sp "
        "JOIN associations a ON sp.association_id=a.id WHERE sp.id=?", (id,)
    ).fetchone()
    if not period:
        abort(404)
    if current_user.role == 'association_staff' and current_user.association_id != period['association_id']:
        abort(403)
    detail = db.execute(
        "SELECT dd.*, d.code as dentist_code, d.name as dentist_name, d.clinic_name "
        "FROM deduction_details dd JOIN dentists d ON dd.dentist_id=d.id "
        "WHERE dd.settlement_period_id=? AND dd.dentist_id=?", (id, dentist_id)
    ).fetchone()
    if not detail:
        abort(404)
    items = db.execute(
        "SELECT ddi.*, d.name as beneficiary_name "
        "FROM deduction_detail_items ddi "
        "LEFT JOIN dentists d ON ddi.beneficiary_dentist_id=d.id "
        "WHERE ddi.deduction_detail_id=?", (detail['id'],)
    ).fetchall()
    return render_template('settlements/result_detail.html', period=period,
                           detail=detail, items=items, status_labels=STATUS_LABELS)


# --- Approval ---

@settlements_bp.route('/<int:id>/approve/association', methods=['GET', 'POST'])
@login_required
@role_required('association_staff')
def approve_association(id):
    db = get_db()
    period = db.execute(
        "SELECT sp.*, a.name as association_name FROM settlement_periods sp "
        "JOIN associations a ON sp.association_id=a.id WHERE sp.id=?", (id,)
    ).fetchone()
    if not period:
        abort(404)
    if current_user.association_id != period['association_id']:
        abort(403)

    if request.method == 'POST':
        action = request.form.get('action')
        comment = request.form.get('comment', '').strip()

        if action == 'submit':
            # Submit for association review
            db.execute(
                "UPDATE settlement_periods SET status='association_reviewing', "
                "updated_at=datetime('now','localtime') WHERE id=?", (id,))
            db.commit()
            flash('歯科医師会確認に提出しました。', 'success')
        elif action == 'approve':
            db.execute(
                "INSERT INTO approvals (settlement_period_id, approval_type, action, user_id, comment) "
                "VALUES (?,'association','approve',?,?)",
                (id, current_user.id, comment))
            db.execute(
                "UPDATE settlement_periods SET status='association_approved', "
                "updated_at=datetime('now','localtime') WHERE id=?", (id,))
            db.commit()
            flash('歯科医師会承認しました。', 'success')
        elif action == 'reject':
            db.execute(
                "INSERT INTO approvals (settlement_period_id, approval_type, action, user_id, comment) "
                "VALUES (?,'association','reject',?,?)",
                (id, current_user.id, comment))
            db.execute(
                "UPDATE settlement_periods SET status='calculated', "
                "updated_at=datetime('now','localtime') WHERE id=?", (id,))
            db.commit()
            flash('差戻しました。', 'warning')
        return redirect(url_for('settlements.approve_association', id=id))

    results = db.execute(
        "SELECT dd.*, d.code as dentist_code, d.name as dentist_name "
        "FROM deduction_details dd JOIN dentists d ON dd.dentist_id=d.id "
        "WHERE dd.settlement_period_id=? ORDER BY d.code", (id,)
    ).fetchall()
    approvals = db.execute(
        "SELECT ap.*, u.display_name FROM approvals ap "
        "JOIN users u ON ap.user_id=u.id WHERE ap.settlement_period_id=? ORDER BY ap.created_at DESC",
        (id,)
    ).fetchall()
    return render_template('settlements/approve_association.html', period=period,
                           results=results, approvals=approvals, status_labels=STATUS_LABELS)


@settlements_bp.route('/<int:id>/approve/bank', methods=['GET', 'POST'])
@login_required
@role_required('bank_admin')
def approve_bank(id):
    db = get_db()
    period = db.execute(
        "SELECT sp.*, a.name as association_name FROM settlement_periods sp "
        "JOIN associations a ON sp.association_id=a.id WHERE sp.id=?", (id,)
    ).fetchone()
    if not period:
        abort(404)

    if request.method == 'POST':
        action = request.form.get('action')
        comment = request.form.get('comment', '').strip()

        if action == 'submit':
            db.execute(
                "UPDATE settlement_periods SET status='bank_reviewing', "
                "updated_at=datetime('now','localtime') WHERE id=?", (id,))
            db.commit()
            flash('銀行確認に提出しました。', 'success')
        elif action == 'approve':
            db.execute(
                "INSERT INTO approvals (settlement_period_id, approval_type, action, user_id, comment) "
                "VALUES (?,'bank','approve',?,?)",
                (id, current_user.id, comment))
            db.execute(
                "UPDATE settlement_periods SET status='bank_approved', "
                "updated_at=datetime('now','localtime') WHERE id=?", (id,))
            db.commit()
            flash('銀行承認しました。', 'success')
        elif action == 'reject':
            db.execute(
                "INSERT INTO approvals (settlement_period_id, approval_type, action, user_id, comment) "
                "VALUES (?,'bank','reject',?,?)",
                (id, current_user.id, comment))
            db.execute(
                "UPDATE settlement_periods SET status='association_reviewing', "
                "updated_at=datetime('now','localtime') WHERE id=?", (id,))
            db.commit()
            flash('差戻しました。', 'warning')
        return redirect(url_for('settlements.approve_bank', id=id))

    results = db.execute(
        "SELECT dd.*, d.code as dentist_code, d.name as dentist_name "
        "FROM deduction_details dd JOIN dentists d ON dd.dentist_id=d.id "
        "WHERE dd.settlement_period_id=? ORDER BY d.code", (id,)
    ).fetchall()
    approvals = db.execute(
        "SELECT ap.*, u.display_name FROM approvals ap "
        "JOIN users u ON ap.user_id=u.id WHERE ap.settlement_period_id=? ORDER BY ap.created_at DESC",
        (id,)
    ).fetchall()
    return render_template('settlements/approve_bank.html', period=period,
                           results=results, approvals=approvals, status_labels=STATUS_LABELS)
