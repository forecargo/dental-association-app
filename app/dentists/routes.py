"""Dentist management routes."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import login_required, current_user
from app.models import get_db
from app.auth.decorators import role_required

dentists_bp = Blueprint('dentists', __name__)


@dentists_bp.route('/associations/<int:association_id>/dentists')
@login_required
@role_required('bank_admin', 'association_staff')
def list_dentists(association_id):
    db = get_db()
    if current_user.role == 'association_staff' and current_user.association_id != association_id:
        abort(403)
    association = db.execute('SELECT * FROM associations WHERE id=?', (association_id,)).fetchone()
    if not association:
        abort(404)
    dentists = db.execute(
        'SELECT * FROM dentists WHERE association_id=? ORDER BY code', (association_id,)).fetchall()
    return render_template('dentists/list.html', association=association, dentists=dentists)


@dentists_bp.route('/associations/<int:association_id>/dentists/create', methods=['GET', 'POST'])
@login_required
@role_required('bank_admin', 'association_staff')
def create_dentist(association_id):
    if current_user.role == 'association_staff' and current_user.association_id != association_id:
        abort(403)
    db = get_db()
    association = db.execute('SELECT * FROM associations WHERE id=?', (association_id,)).fetchone()
    if not association:
        abort(404)
    if request.method == 'POST':
        try:
            db.execute(
                "INSERT INTO dentists (association_id, code, name, name_kana, clinic_name, "
                "bank_code, branch_code, account_type, account_number, account_holder, "
                "postal_code, address) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (association_id, request.form['code'].strip(), request.form['name'].strip(),
                 request.form.get('name_kana', '').strip(), request.form.get('clinic_name', '').strip(),
                 request.form.get('bank_code', '').strip(), request.form.get('branch_code', '').strip(),
                 request.form.get('account_type', ''), request.form.get('account_number', '').strip(),
                 request.form.get('account_holder', '').strip(),
                 request.form.get('postal_code', '').strip(), request.form.get('address', '').strip())
            )
            db.commit()
            flash('歯科医を登録しました。', 'success')
            return redirect(url_for('dentists.list_dentists', association_id=association_id))
        except Exception as e:
            flash(f'エラー: {e}', 'danger')
    return render_template('dentists/form.html', association=association, dentist=None)


@dentists_bp.route('/associations/<int:association_id>/dentists/<int:id>/edit', methods=['GET', 'POST'])
@login_required
@role_required('bank_admin', 'association_staff')
def edit_dentist(association_id, id):
    if current_user.role == 'association_staff' and current_user.association_id != association_id:
        abort(403)
    db = get_db()
    association = db.execute('SELECT * FROM associations WHERE id=?', (association_id,)).fetchone()
    dentist = db.execute('SELECT * FROM dentists WHERE id=? AND association_id=?',
                         (id, association_id)).fetchone()
    if not association or not dentist:
        abort(404)
    if request.method == 'POST':
        try:
            db.execute(
                "UPDATE dentists SET code=?, name=?, name_kana=?, clinic_name=?, "
                "bank_code=?, branch_code=?, account_type=?, account_number=?, account_holder=?, "
                "postal_code=?, address=?, is_active=?, updated_at=datetime('now','localtime') WHERE id=?",
                (request.form['code'].strip(), request.form['name'].strip(),
                 request.form.get('name_kana', '').strip(), request.form.get('clinic_name', '').strip(),
                 request.form.get('bank_code', '').strip(), request.form.get('branch_code', '').strip(),
                 request.form.get('account_type', ''), request.form.get('account_number', '').strip(),
                 request.form.get('account_holder', '').strip(),
                 request.form.get('postal_code', '').strip(), request.form.get('address', '').strip(),
                 1 if request.form.get('is_active') else 0, id)
            )
            db.commit()
            flash('歯科医を更新しました。', 'success')
            return redirect(url_for('dentists.list_dentists', association_id=association_id))
        except Exception as e:
            flash(f'エラー: {e}', 'danger')
    return render_template('dentists/form.html', association=association, dentist=dentist)
