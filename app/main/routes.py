"""Main routes: dashboard, history, user management, personal settlements."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import login_required, current_user
from werkzeug.security import generate_password_hash
from app.models import get_db
from app.auth.decorators import role_required

main_bp = Blueprint('main', __name__)

STATUS_LABELS = {
    'draft': '下書き', 'imported': '取込済', 'calculated': '計算済',
    'association_reviewing': '医師会確認中', 'association_approved': '医師会承認済',
    'bank_reviewing': '銀行確認中', 'bank_approved': '銀行承認済', 'exported': '出力済',
}


@main_bp.route('/')
def index():
    return redirect(url_for('auth.login'))


@main_bp.route('/dashboard')
@login_required
def dashboard():
    db = get_db()
    ctx = {'status_labels': STATUS_LABELS}

    if current_user.role == 'bank_admin':
        ctx['associations_count'] = db.execute(
            'SELECT COUNT(*) FROM associations WHERE is_active=1').fetchone()[0]
        ctx['dentists_count'] = db.execute(
            'SELECT COUNT(*) FROM dentists WHERE is_active=1').fetchone()[0]
        ctx['pending_settlements'] = db.execute(
            "SELECT sp.*, a.name as association_name FROM settlement_periods sp "
            "JOIN associations a ON sp.association_id=a.id "
            "WHERE sp.status NOT IN ('bank_approved','exported') ORDER BY sp.year_month DESC"
        ).fetchall()

    elif current_user.role == 'association_staff':
        aid = current_user.association_id
        ctx['association'] = db.execute(
            'SELECT * FROM associations WHERE id=?', (aid,)).fetchone()
        ctx['dentists_count'] = db.execute(
            'SELECT COUNT(*) FROM dentists WHERE association_id=? AND is_active=1', (aid,)).fetchone()[0]
        ctx['pending_settlements'] = db.execute(
            "SELECT * FROM settlement_periods WHERE association_id=? "
            "AND status NOT IN ('bank_approved','exported') ORDER BY year_month DESC", (aid,)
        ).fetchall()

    elif current_user.role == 'dentist':
        ctx['recent_results'] = db.execute(
            "SELECT dd.*, sp.year_month, a.name as association_name "
            "FROM deduction_details dd "
            "JOIN settlement_periods sp ON dd.settlement_period_id=sp.id "
            "JOIN associations a ON sp.association_id=a.id "
            "WHERE dd.dentist_id=? ORDER BY sp.year_month DESC LIMIT 6",
            (current_user.dentist_id,)
        ).fetchall()

    return render_template('main/dashboard.html', **ctx)


@main_bp.route('/history')
@login_required
@role_required('bank_admin', 'association_staff', 'dentist')
def history():
    db = get_db()
    if current_user.role == 'bank_admin':
        settlements = db.execute(
            "SELECT sp.*, a.name as association_name FROM settlement_periods sp "
            "JOIN associations a ON sp.association_id=a.id ORDER BY sp.year_month DESC, a.name"
        ).fetchall()
    elif current_user.role == 'association_staff':
        settlements = db.execute(
            "SELECT sp.*, a.name as association_name FROM settlement_periods sp "
            "JOIN associations a ON sp.association_id=a.id "
            "WHERE sp.association_id=? ORDER BY sp.year_month DESC",
            (current_user.association_id,)
        ).fetchall()
    else:
        settlements = db.execute(
            "SELECT sp.*, a.name as association_name FROM settlement_periods sp "
            "JOIN associations a ON sp.association_id=a.id "
            "JOIN deduction_details dd ON dd.settlement_period_id=sp.id "
            "WHERE dd.dentist_id=? ORDER BY sp.year_month DESC",
            (current_user.dentist_id,)
        ).fetchall()
    return render_template('main/history.html', settlements=settlements, status_labels=STATUS_LABELS)


@main_bp.route('/my/settlements')
@login_required
@role_required('dentist')
def my_settlements():
    db = get_db()
    results = db.execute(
        "SELECT dd.*, sp.year_month, sp.status, a.name as association_name "
        "FROM deduction_details dd "
        "JOIN settlement_periods sp ON dd.settlement_period_id=sp.id "
        "JOIN associations a ON sp.association_id=a.id "
        "WHERE dd.dentist_id=? ORDER BY sp.year_month DESC",
        (current_user.dentist_id,)
    ).fetchall()
    return render_template('main/my_settlements.html', results=results, status_labels=STATUS_LABELS)


@main_bp.route('/my/settlements/<int:period_id>')
@login_required
@role_required('dentist')
def my_settlement_detail(period_id):
    db = get_db()
    detail = db.execute(
        "SELECT dd.*, sp.year_month, a.name as association_name "
        "FROM deduction_details dd "
        "JOIN settlement_periods sp ON dd.settlement_period_id=sp.id "
        "JOIN associations a ON sp.association_id=a.id "
        "WHERE dd.settlement_period_id=? AND dd.dentist_id=?",
        (period_id, current_user.dentist_id)
    ).fetchone()
    if not detail:
        abort(404)
    items = db.execute(
        "SELECT ddi.*, d.name as beneficiary_name "
        "FROM deduction_detail_items ddi "
        "LEFT JOIN dentists d ON ddi.beneficiary_dentist_id=d.id "
        "WHERE ddi.deduction_detail_id=?", (detail['id'],)
    ).fetchall()
    return render_template('main/my_settlement_detail.html', detail=detail, items=items)


# --- User Management ---

@main_bp.route('/users')
@login_required
@role_required('bank_admin', 'association_staff')
def user_list():
    db = get_db()
    if current_user.role == 'bank_admin':
        users = db.execute(
            "SELECT u.*, a.name as association_name FROM users u "
            "LEFT JOIN associations a ON u.association_id=a.id ORDER BY u.role, u.login_id"
        ).fetchall()
    else:
        users = db.execute(
            "SELECT u.*, a.name as association_name FROM users u "
            "LEFT JOIN associations a ON u.association_id=a.id "
            "WHERE u.association_id=? ORDER BY u.role, u.login_id",
            (current_user.association_id,)
        ).fetchall()
    associations = db.execute('SELECT * FROM associations WHERE is_active=1 ORDER BY name').fetchall()
    dentists = db.execute('SELECT * FROM dentists WHERE is_active=1 ORDER BY name').fetchall()
    return render_template('main/users.html', users=users, associations=associations, dentists=dentists)


@main_bp.route('/users/create', methods=['POST'])
@login_required
@role_required('bank_admin', 'association_staff')
def user_create():
    db = get_db()
    login_id = request.form['login_id'].strip()
    password = request.form['password']
    role = request.form['role']
    display_name = request.form['display_name'].strip()
    association_id = request.form.get('association_id') or None
    dentist_id = request.form.get('dentist_id') or None

    if current_user.role == 'association_staff':
        if role == 'bank_admin':
            abort(403)
        association_id = current_user.association_id

    try:
        db.execute(
            "INSERT INTO users (login_id, password_hash, role, display_name, association_id, dentist_id) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (login_id, generate_password_hash(password), role, display_name, association_id, dentist_id)
        )
        db.commit()
        flash('ユーザーを作成しました。', 'success')
    except Exception as e:
        flash(f'エラー: {e}', 'danger')
    return redirect(url_for('main.user_list'))


@main_bp.route('/users/<int:id>/edit', methods=['GET', 'POST'])
@login_required
@role_required('bank_admin', 'association_staff')
def user_edit(id):
    db = get_db()
    user = db.execute('SELECT * FROM users WHERE id=?', (id,)).fetchone()
    if not user:
        abort(404)
    if current_user.role == 'association_staff' and user['association_id'] != current_user.association_id:
        abort(403)

    if request.method == 'POST':
        display_name = request.form['display_name'].strip()
        is_active = 1 if request.form.get('is_active') else 0
        password = request.form.get('password', '').strip()

        if password:
            db.execute("UPDATE users SET display_name=?, is_active=?, password_hash=?, "
                       "updated_at=datetime('now','localtime') WHERE id=?",
                       (display_name, is_active, generate_password_hash(password), id))
        else:
            db.execute("UPDATE users SET display_name=?, is_active=?, "
                       "updated_at=datetime('now','localtime') WHERE id=?",
                       (display_name, is_active, id))
        db.commit()
        flash('ユーザーを更新しました。', 'success')
        return redirect(url_for('main.user_list'))

    associations = db.execute('SELECT * FROM associations WHERE is_active=1 ORDER BY name').fetchall()
    return render_template('main/user_edit.html', user=user, associations=associations)
