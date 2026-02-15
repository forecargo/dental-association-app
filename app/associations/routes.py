"""Association management routes."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import login_required, current_user
from app.models import get_db
from app.auth.decorators import role_required

associations_bp = Blueprint('associations', __name__, url_prefix='/associations')


@associations_bp.route('/')
@login_required
@role_required('bank_admin', 'association_staff')
def list_associations():
    db = get_db()
    if current_user.role == 'bank_admin':
        associations = db.execute('SELECT * FROM associations ORDER BY code').fetchall()
    else:
        associations = db.execute('SELECT * FROM associations WHERE id=?',
                                  (current_user.association_id,)).fetchall()
    return render_template('associations/list.html', associations=associations)


@associations_bp.route('/create', methods=['GET', 'POST'])
@login_required
@role_required('bank_admin')
def create_association():
    if request.method == 'POST':
        db = get_db()
        try:
            db.execute(
                "INSERT INTO associations (code, name, bank_code, branch_code, account_type, "
                "account_number, account_holder, postal_code, address, tel) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (request.form['code'].strip(), request.form['name'].strip(),
                 request.form.get('bank_code', '').strip(), request.form.get('branch_code', '').strip(),
                 request.form.get('account_type', ''), request.form.get('account_number', '').strip(),
                 request.form.get('account_holder', '').strip(), request.form.get('postal_code', '').strip(),
                 request.form.get('address', '').strip(), request.form.get('tel', '').strip())
            )
            db.commit()
            flash('歯科医師会を作成しました。', 'success')
            return redirect(url_for('associations.list_associations'))
        except Exception as e:
            flash(f'エラー: {e}', 'danger')
    return render_template('associations/form.html', association=None)


@associations_bp.route('/<int:id>')
@login_required
@role_required('bank_admin', 'association_staff')
def view_association(id):
    db = get_db()
    association = db.execute('SELECT * FROM associations WHERE id=?', (id,)).fetchone()
    if not association:
        abort(404)
    if current_user.role == 'association_staff' and current_user.association_id != id:
        abort(403)
    dentists_count = db.execute(
        'SELECT COUNT(*) FROM dentists WHERE association_id=? AND is_active=1', (id,)).fetchone()[0]
    fee_rules = db.execute(
        'SELECT * FROM association_fee_rules WHERE association_id=? ORDER BY sort_order', (id,)).fetchall()
    return render_template('associations/view.html', association=association,
                           dentists_count=dentists_count, fee_rules=fee_rules)


@associations_bp.route('/<int:id>/edit', methods=['GET', 'POST'])
@login_required
@role_required('bank_admin')
def edit_association(id):
    db = get_db()
    association = db.execute('SELECT * FROM associations WHERE id=?', (id,)).fetchone()
    if not association:
        abort(404)
    if request.method == 'POST':
        try:
            db.execute(
                "UPDATE associations SET code=?, name=?, bank_code=?, branch_code=?, account_type=?, "
                "account_number=?, account_holder=?, postal_code=?, address=?, tel=?, is_active=?, "
                "updated_at=datetime('now','localtime') WHERE id=?",
                (request.form['code'].strip(), request.form['name'].strip(),
                 request.form.get('bank_code', '').strip(), request.form.get('branch_code', '').strip(),
                 request.form.get('account_type', ''), request.form.get('account_number', '').strip(),
                 request.form.get('account_holder', '').strip(), request.form.get('postal_code', '').strip(),
                 request.form.get('address', '').strip(), request.form.get('tel', '').strip(),
                 1 if request.form.get('is_active') else 0, id)
            )
            db.commit()
            flash('歯科医師会を更新しました。', 'success')
            return redirect(url_for('associations.view_association', id=id))
        except Exception as e:
            flash(f'エラー: {e}', 'danger')
    return render_template('associations/form.html', association=association)


# --- Fee Rules ---

@associations_bp.route('/<int:id>/fee-rules')
@login_required
@role_required('bank_admin', 'association_staff')
def fee_rules(id):
    db = get_db()
    association = db.execute('SELECT * FROM associations WHERE id=?', (id,)).fetchone()
    if not association:
        abort(404)
    if current_user.role == 'association_staff' and current_user.association_id != id:
        abort(403)
    rules = db.execute(
        'SELECT * FROM association_fee_rules WHERE association_id=? ORDER BY sort_order', (id,)).fetchall()
    return render_template('associations/fee_rules.html', association=association, rules=rules)


@associations_bp.route('/<int:id>/fee-rules/create', methods=['POST'])
@login_required
@role_required('bank_admin', 'association_staff')
def fee_rule_create(id):
    if current_user.role == 'association_staff' and current_user.association_id != id:
        abort(403)
    db = get_db()
    try:
        db.execute(
            "INSERT INTO association_fee_rules (association_id, name, fee_type, fee_value, "
            "tier_config, sort_order, effective_from, effective_to) VALUES (?,?,?,?,?,?,?,?)",
            (id, request.form['name'].strip(), request.form['fee_type'],
             float(request.form.get('fee_value', 0)),
             request.form.get('tier_config', '').strip() or None,
             int(request.form.get('sort_order', 0)),
             request.form.get('effective_from', '').strip() or None,
             request.form.get('effective_to', '').strip() or None)
        )
        db.commit()
        flash('会費ルールを追加しました。', 'success')
    except Exception as e:
        flash(f'エラー: {e}', 'danger')
    return redirect(url_for('associations.fee_rules', id=id))


@associations_bp.route('/<int:id>/fee-rules/<int:rule_id>/edit', methods=['POST'])
@login_required
@role_required('bank_admin', 'association_staff')
def fee_rule_edit(id, rule_id):
    if current_user.role == 'association_staff' and current_user.association_id != id:
        abort(403)
    db = get_db()
    try:
        db.execute(
            "UPDATE association_fee_rules SET name=?, fee_type=?, fee_value=?, tier_config=?, "
            "sort_order=?, effective_from=?, effective_to=?, updated_at=datetime('now','localtime') "
            "WHERE id=? AND association_id=?",
            (request.form['name'].strip(), request.form['fee_type'],
             float(request.form.get('fee_value', 0)),
             request.form.get('tier_config', '').strip() or None,
             int(request.form.get('sort_order', 0)),
             request.form.get('effective_from', '').strip() or None,
             request.form.get('effective_to', '').strip() or None,
             rule_id, id)
        )
        db.commit()
        flash('会費ルールを更新しました。', 'success')
    except Exception as e:
        flash(f'エラー: {e}', 'danger')
    return redirect(url_for('associations.fee_rules', id=id))


@associations_bp.route('/<int:id>/fee-rules/<int:rule_id>/delete', methods=['POST'])
@login_required
@role_required('bank_admin', 'association_staff')
def fee_rule_delete(id, rule_id):
    if current_user.role == 'association_staff' and current_user.association_id != id:
        abort(403)
    db = get_db()
    db.execute('DELETE FROM association_fee_rules WHERE id=? AND association_id=?', (rule_id, id))
    db.commit()
    flash('会費ルールを削除しました。', 'success')
    return redirect(url_for('associations.fee_rules', id=id))
