"""Club management routes (勉強会・ゴルフ会等)."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import login_required, current_user
from app.models import get_db
from app.auth.decorators import role_required

clubs_bp = Blueprint('clubs', __name__, url_prefix='/clubs')


def _get_dentist_clubs_query(db):
    """Get clubs visible to the current user."""
    if current_user.role == 'bank_admin':
        return db.execute(
            "SELECT c.*, d.name as owner_name, a.name as association_name "
            "FROM clubs c JOIN dentists d ON c.owner_dentist_id=d.id "
            "JOIN associations a ON c.association_id=a.id ORDER BY a.name, c.name"
        ).fetchall()
    elif current_user.role == 'association_staff':
        return db.execute(
            "SELECT c.*, d.name as owner_name, a.name as association_name "
            "FROM clubs c JOIN dentists d ON c.owner_dentist_id=d.id "
            "JOIN associations a ON c.association_id=a.id "
            "WHERE c.association_id=? ORDER BY c.name",
            (current_user.association_id,)
        ).fetchall()
    else:  # dentist
        return db.execute(
            "SELECT c.*, d.name as owner_name, a.name as association_name "
            "FROM clubs c JOIN dentists d ON c.owner_dentist_id=d.id "
            "JOIN associations a ON c.association_id=a.id "
            "WHERE c.owner_dentist_id=? ORDER BY c.name",
            (current_user.dentist_id,)
        ).fetchall()


@clubs_bp.route('/')
@login_required
def list_clubs():
    db = get_db()
    clubs = _get_dentist_clubs_query(db)
    return render_template('clubs/list.html', clubs=clubs)


@clubs_bp.route('/create', methods=['GET', 'POST'])
@login_required
@role_required('dentist')
def create_club():
    db = get_db()
    dentist = db.execute('SELECT * FROM dentists WHERE id=?', (current_user.dentist_id,)).fetchone()
    if not dentist:
        abort(404)
    if request.method == 'POST':
        try:
            db.execute(
                "INSERT INTO clubs (association_id, owner_dentist_id, name) VALUES (?,?,?)",
                (dentist['association_id'], current_user.dentist_id, request.form['name'].strip())
            )
            db.commit()
            flash('会を作成しました。', 'success')
            return redirect(url_for('clubs.list_clubs'))
        except Exception as e:
            flash(f'エラー: {e}', 'danger')
    return render_template('clubs/form.html', club=None)


@clubs_bp.route('/<int:id>')
@login_required
def view_club(id):
    db = get_db()
    club = db.execute(
        "SELECT c.*, d.name as owner_name, a.name as association_name "
        "FROM clubs c JOIN dentists d ON c.owner_dentist_id=d.id "
        "JOIN associations a ON c.association_id=a.id WHERE c.id=?", (id,)
    ).fetchone()
    if not club:
        abort(404)
    _check_club_access(club)
    members = db.execute(
        "SELECT cm.*, d.name as dentist_name, d.code as dentist_code "
        "FROM club_members cm JOIN dentists d ON cm.dentist_id=d.id "
        "WHERE cm.club_id=? ORDER BY d.code", (id,)
    ).fetchall()
    fees = db.execute(
        "SELECT * FROM club_fees WHERE club_id=? ORDER BY effective_from DESC", (id,)
    ).fetchall()
    available_dentists = db.execute(
        "SELECT d.* FROM dentists d WHERE d.association_id=? AND d.is_active=1 "
        "AND d.id NOT IN (SELECT dentist_id FROM club_members WHERE club_id=? AND is_active=1) "
        "ORDER BY d.code",
        (club['association_id'], id)
    ).fetchall()
    return render_template('clubs/view.html', club=club, members=members, fees=fees,
                           available_dentists=available_dentists)


@clubs_bp.route('/<int:id>/edit', methods=['GET', 'POST'])
@login_required
@role_required('dentist')
def edit_club(id):
    db = get_db()
    club = db.execute('SELECT * FROM clubs WHERE id=? AND owner_dentist_id=?',
                      (id, current_user.dentist_id)).fetchone()
    if not club:
        abort(404)
    if request.method == 'POST':
        db.execute("UPDATE clubs SET name=?, is_active=?, updated_at=datetime('now','localtime') WHERE id=?",
                   (request.form['name'].strip(), 1 if request.form.get('is_active') else 0, id))
        db.commit()
        flash('会を更新しました。', 'success')
        return redirect(url_for('clubs.view_club', id=id))
    return render_template('clubs/form.html', club=club)


@clubs_bp.route('/<int:id>/members/add', methods=['POST'])
@login_required
@role_required('dentist')
def add_member(id):
    db = get_db()
    club = db.execute('SELECT * FROM clubs WHERE id=? AND owner_dentist_id=?',
                      (id, current_user.dentist_id)).fetchone()
    if not club:
        abort(404)
    dentist_id = int(request.form['dentist_id'])
    try:
        db.execute("INSERT OR REPLACE INTO club_members (club_id, dentist_id, is_active) VALUES (?,?,1)",
                   (id, dentist_id))
        db.commit()
        flash('メンバーを追加しました。', 'success')
    except Exception as e:
        flash(f'エラー: {e}', 'danger')
    return redirect(url_for('clubs.view_club', id=id))


@clubs_bp.route('/<int:id>/members/<int:member_id>/remove', methods=['POST'])
@login_required
@role_required('dentist')
def remove_member(id, member_id):
    db = get_db()
    club = db.execute('SELECT * FROM clubs WHERE id=? AND owner_dentist_id=?',
                      (id, current_user.dentist_id)).fetchone()
    if not club:
        abort(404)
    db.execute("UPDATE club_members SET is_active=0, left_at=datetime('now','localtime') "
               "WHERE id=? AND club_id=?", (member_id, id))
    db.commit()
    flash('メンバーを除外しました。', 'success')
    return redirect(url_for('clubs.view_club', id=id))


@clubs_bp.route('/<int:id>/fees/add', methods=['POST'])
@login_required
@role_required('dentist')
def add_fee(id):
    db = get_db()
    club = db.execute('SELECT * FROM clubs WHERE id=? AND owner_dentist_id=?',
                      (id, current_user.dentist_id)).fetchone()
    if not club:
        abort(404)
    try:
        db.execute(
            "INSERT INTO club_fees (club_id, fee_amount, effective_from, effective_to) VALUES (?,?,?,?)",
            (id, float(request.form['fee_amount']),
             request.form.get('effective_from', '').strip() or None,
             request.form.get('effective_to', '').strip() or None)
        )
        db.commit()
        flash('会費を設定しました。', 'success')
    except Exception as e:
        flash(f'エラー: {e}', 'danger')
    return redirect(url_for('clubs.view_club', id=id))


@clubs_bp.route('/<int:id>/fees/<int:fee_id>/delete', methods=['POST'])
@login_required
@role_required('dentist')
def delete_fee(id, fee_id):
    db = get_db()
    club = db.execute('SELECT * FROM clubs WHERE id=? AND owner_dentist_id=?',
                      (id, current_user.dentist_id)).fetchone()
    if not club:
        abort(404)
    db.execute('DELETE FROM club_fees WHERE id=? AND club_id=?', (fee_id, id))
    db.commit()
    flash('会費を削除しました。', 'success')
    return redirect(url_for('clubs.view_club', id=id))


def _check_club_access(club):
    if current_user.role == 'bank_admin':
        return
    if current_user.role == 'association_staff':
        if current_user.association_id != club['association_id']:
            abort(403)
    elif current_user.role == 'dentist':
        if current_user.dentist_id != club['owner_dentist_id']:
            abort(403)
