"""Seed script to populate test data."""
import sqlite3
import os
from werkzeug.security import generate_password_hash

DB_PATH = os.path.join(os.path.dirname(__file__), 'ishikai.db')


def seed():
    # First, run the app to create tables
    from app import create_app
    app = create_app()

    with app.app_context():
        from app.models import get_db
        db = get_db()

        # Check if already seeded
        if db.execute('SELECT COUNT(*) FROM users').fetchone()[0] > 0:
            print('Database already has data. Skipping seed.')
            return

        # --- Associations ---
        db.execute(
            "INSERT INTO associations (code, name, bank_code, branch_code, account_type, "
            "account_number, account_holder, postal_code, address, tel) VALUES "
            "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ('A001', '東京都歯科医師会', '0001', '001', '普通', '1234567',
             'ﾄｳｷｮｳﾄｼｶｲｼｶｲ', '100-0001', '東京都千代田区千代田1-1', '03-1234-5678')
        )
        db.execute(
            "INSERT INTO associations (code, name, bank_code, branch_code, account_type, "
            "account_number, account_holder, postal_code, address, tel) VALUES "
            "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ('A002', '大阪府歯科医師会', '0001', '002', '普通', '2345678',
             'ｵｵｻｶﾌｼｶｲｼｶｲ', '530-0001', '大阪府大阪市北区梅田1-1', '06-1234-5678')
        )

        # --- Dentists (Tokyo) ---
        tokyo_dentists = [
            ('D001', '田中太郎', 'ﾀﾅｶﾀﾛｳ', '田中歯科医院', '0001', '101', '普通', '1111111', 'ﾀﾅｶﾀﾛｳ'),
            ('D002', '鈴木花子', 'ｽｽﾞｷﾊﾅｺ', '鈴木デンタルクリニック', '0001', '101', '普通', '2222222', 'ｽｽﾞｷﾊﾅｺ'),
            ('D003', '佐藤次郎', 'ｻﾄｳｼﾞﾛｳ', '佐藤歯科', '0001', '102', '普通', '3333333', 'ｻﾄｳｼﾞﾛｳ'),
            ('D004', '高橋美咲', 'ﾀｶﾊｼﾐｻｷ', '高橋歯科医院', '0001', '102', '普通', '4444444', 'ﾀｶﾊｼﾐｻｷ'),
            ('D005', '伊藤健一', 'ｲﾄｳｹﾝｲﾁ', '伊藤デンタル', '0001', '103', '普通', '5555555', 'ｲﾄｳｹﾝｲﾁ'),
        ]
        for d in tokyo_dentists:
            db.execute(
                "INSERT INTO dentists (association_id, code, name, name_kana, clinic_name, "
                "bank_code, branch_code, account_type, account_number, account_holder) "
                "VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)", d
            )

        # --- Dentists (Osaka) ---
        osaka_dentists = [
            ('D001', '山田一郎', 'ﾔﾏﾀﾞｲﾁﾛｳ', '山田歯科', '0001', '201', '普通', '6666666', 'ﾔﾏﾀﾞｲﾁﾛｳ'),
            ('D002', '中村恵子', 'ﾅｶﾑﾗｹｲｺ', '中村デンタル', '0001', '201', '普通', '7777777', 'ﾅｶﾑﾗｹｲｺ'),
            ('D003', '小林誠', 'ｺﾊﾞﾔｼﾏｺﾄ', '小林歯科医院', '0001', '202', '普通', '8888888', 'ｺﾊﾞﾔｼﾏｺﾄ'),
        ]
        for d in osaka_dentists:
            db.execute(
                "INSERT INTO dentists (association_id, code, name, name_kana, clinic_name, "
                "bank_code, branch_code, account_type, account_number, account_holder) "
                "VALUES (2, ?, ?, ?, ?, ?, ?, ?, ?, ?)", d
            )

        # --- Fee Rules ---
        # Tokyo: 会費 5,000円 + 共済費 0.5%
        db.execute(
            "INSERT INTO association_fee_rules (association_id, name, fee_type, fee_value, sort_order, "
            "effective_from) VALUES (1, '会費', 'fixed', 5000, 1, '2026-01')")
        db.execute(
            "INSERT INTO association_fee_rules (association_id, name, fee_type, fee_value, sort_order, "
            "effective_from) VALUES (1, '共済費', 'rate', 0.005, 2, '2026-01')")

        # Osaka: 会費 4,000円
        db.execute(
            "INSERT INTO association_fee_rules (association_id, name, fee_type, fee_value, sort_order, "
            "effective_from) VALUES (2, '会費', 'fixed', 4000, 1, '2026-01')")

        # --- Clubs ---
        # 田中太郎(D001)が勉強会を主宰
        db.execute("INSERT INTO clubs (association_id, owner_dentist_id, name) VALUES (1, 1, '歯科技術勉強会')")
        # 鈴木花子(D002)がゴルフ会を主宰
        db.execute("INSERT INTO clubs (association_id, owner_dentist_id, name) VALUES (1, 2, 'ゴルフ同好会')")

        # Club members
        # 勉強会: D002, D003, D004 が参加
        for did in [2, 3, 4]:
            db.execute("INSERT INTO club_members (club_id, dentist_id) VALUES (1, ?)", (did,))
        # ゴルフ会: D001, D003 が参加
        for did in [1, 3]:
            db.execute("INSERT INTO club_members (club_id, dentist_id) VALUES (2, ?)", (did,))

        # Club fees
        db.execute("INSERT INTO club_fees (club_id, fee_amount, effective_from) VALUES (1, 3000, '2026-01')")
        db.execute("INSERT INTO club_fees (club_id, fee_amount, effective_from) VALUES (2, 5000, '2026-01')")

        # --- Bank Branches ---
        branches = [
            ('0001', 'みずほ銀行', 'ﾐｽﾞﾎ', '001', '本店', 'ﾎﾝﾃﾝ'),
            ('0001', 'みずほ銀行', 'ﾐｽﾞﾎ', '002', '大阪支店', 'ｵｵｻｶ'),
            ('0001', 'みずほ銀行', 'ﾐｽﾞﾎ', '101', '新宿支店', 'ｼﾝｼﾞｭｸ'),
            ('0001', 'みずほ銀行', 'ﾐｽﾞﾎ', '102', '渋谷支店', 'ｼﾌﾞﾔ'),
            ('0001', 'みずほ銀行', 'ﾐｽﾞﾎ', '103', '池袋支店', 'ｲｹﾌﾞｸﾛ'),
            ('0001', 'みずほ銀行', 'ﾐｽﾞﾎ', '201', '梅田支店', 'ｳﾒﾀﾞ'),
            ('0001', 'みずほ銀行', 'ﾐｽﾞﾎ', '202', '難波支店', 'ﾅﾝﾊﾞ'),
        ]
        for b in branches:
            db.execute(
                "INSERT INTO bank_branches (bank_code, bank_name, bank_name_kana, "
                "branch_code, branch_name, branch_name_kana) VALUES (?,?,?,?,?,?)", b
            )

        # --- Users ---
        users = [
            ('admin', generate_password_hash('admin123'), 'bank_admin', '銀行太郎', None, None),
            ('tokyo_staff', generate_password_hash('staff123'), 'association_staff', '東京事務員', 1, None),
            ('osaka_staff', generate_password_hash('staff123'), 'association_staff', '大阪事務員', 2, None),
            ('tanaka', generate_password_hash('dentist123'), 'dentist', '田中太郎', 1, 1),
            ('suzuki', generate_password_hash('dentist123'), 'dentist', '鈴木花子', 1, 2),
            ('sato', generate_password_hash('dentist123'), 'dentist', '佐藤次郎', 1, 3),
            ('takahashi', generate_password_hash('dentist123'), 'dentist', '高橋美咲', 1, 4),
            ('ito', generate_password_hash('dentist123'), 'dentist', '伊藤健一', 1, 5),
            ('yamada', generate_password_hash('dentist123'), 'dentist', '山田一郎', 2, 6),
        ]
        for u in users:
            db.execute(
                "INSERT INTO users (login_id, password_hash, role, display_name, association_id, dentist_id) "
                "VALUES (?, ?, ?, ?, ?, ?)", u
            )

        db.commit()
        print('Seed data inserted successfully!')
        print()
        print('Login accounts:')
        print('  Bank admin:        admin / admin123')
        print('  Tokyo staff:       tokyo_staff / staff123')
        print('  Osaka staff:       osaka_staff / staff123')
        print('  Dentist (Tanaka):  tanaka / dentist123')
        print('  Dentist (Suzuki):  suzuki / dentist123')
        print('  Dentist (Yamada):  yamada / dentist123')


if __name__ == '__main__':
    seed()
