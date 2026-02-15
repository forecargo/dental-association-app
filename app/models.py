"""Database models and schema for all 15 tables."""
import sqlite3
from flask import g, current_app
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    login_id TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('bank_admin', 'association_staff', 'dentist')),
    display_name TEXT NOT NULL,
    association_id INTEGER,
    dentist_id INTEGER,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (association_id) REFERENCES associations(id),
    FOREIGN KEY (dentist_id) REFERENCES dentists(id)
);

CREATE TABLE IF NOT EXISTS associations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    bank_code TEXT,
    branch_code TEXT,
    account_type TEXT,
    account_number TEXT,
    account_holder TEXT,
    postal_code TEXT,
    address TEXT,
    tel TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS dentists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    association_id INTEGER NOT NULL,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    name_kana TEXT,
    clinic_name TEXT,
    bank_code TEXT,
    branch_code TEXT,
    account_type TEXT,
    account_number TEXT,
    account_holder TEXT,
    postal_code TEXT,
    address TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (association_id) REFERENCES associations(id),
    UNIQUE (association_id, code)
);

CREATE TABLE IF NOT EXISTS association_fee_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    association_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    fee_type TEXT NOT NULL CHECK(fee_type IN ('fixed', 'rate', 'tiered')),
    fee_value REAL NOT NULL DEFAULT 0,
    tier_config TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0,
    effective_from TEXT,
    effective_to TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (association_id) REFERENCES associations(id)
);

CREATE TABLE IF NOT EXISTS clubs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    association_id INTEGER NOT NULL,
    owner_dentist_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (association_id) REFERENCES associations(id),
    FOREIGN KEY (owner_dentist_id) REFERENCES dentists(id)
);

CREATE TABLE IF NOT EXISTS club_members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    club_id INTEGER NOT NULL,
    dentist_id INTEGER NOT NULL,
    joined_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    left_at TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (club_id) REFERENCES clubs(id),
    FOREIGN KEY (dentist_id) REFERENCES dentists(id),
    UNIQUE (club_id, dentist_id)
);

CREATE TABLE IF NOT EXISTS club_fees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    club_id INTEGER NOT NULL,
    fee_amount REAL NOT NULL,
    effective_from TEXT,
    effective_to TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (club_id) REFERENCES clubs(id)
);

CREATE TABLE IF NOT EXISTS settlement_periods (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    association_id INTEGER NOT NULL,
    year_month TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK(status IN ('draft','imported','calculated','association_reviewing',
                         'association_approved','bank_reviewing','bank_approved','exported')),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (association_id) REFERENCES associations(id),
    UNIQUE (association_id, year_month)
);

CREATE TABLE IF NOT EXISTS reward_data (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    settlement_period_id INTEGER NOT NULL,
    dentist_id INTEGER NOT NULL,
    reward_amount REAL NOT NULL DEFAULT 0,
    import_source TEXT NOT NULL DEFAULT 'manual' CHECK(import_source IN ('csv', 'manual')),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (settlement_period_id) REFERENCES settlement_periods(id),
    FOREIGN KEY (dentist_id) REFERENCES dentists(id),
    UNIQUE (settlement_period_id, dentist_id)
);

CREATE TABLE IF NOT EXISTS deduction_details (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    settlement_period_id INTEGER NOT NULL,
    dentist_id INTEGER NOT NULL,
    reward_amount REAL NOT NULL DEFAULT 0,
    total_deduction REAL NOT NULL DEFAULT 0,
    transfer_amount REAL NOT NULL DEFAULT 0,
    club_income REAL NOT NULL DEFAULT 0,
    net_transfer_amount REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (settlement_period_id) REFERENCES settlement_periods(id),
    FOREIGN KEY (dentist_id) REFERENCES dentists(id),
    UNIQUE (settlement_period_id, dentist_id)
);

CREATE TABLE IF NOT EXISTS deduction_detail_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    deduction_detail_id INTEGER NOT NULL,
    item_type TEXT NOT NULL CHECK(item_type IN ('association_fee', 'club_fee')),
    item_name TEXT NOT NULL,
    amount REAL NOT NULL DEFAULT 0,
    beneficiary_dentist_id INTEGER,
    FOREIGN KEY (deduction_detail_id) REFERENCES deduction_details(id),
    FOREIGN KEY (beneficiary_dentist_id) REFERENCES dentists(id)
);

CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    settlement_period_id INTEGER NOT NULL,
    approval_type TEXT NOT NULL CHECK(approval_type IN ('association', 'bank')),
    action TEXT NOT NULL CHECK(action IN ('approve', 'reject')),
    user_id INTEGER NOT NULL,
    comment TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (settlement_period_id) REFERENCES settlement_periods(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS transfer_data (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    settlement_period_id INTEGER NOT NULL,
    file_name TEXT NOT NULL,
    total_count INTEGER NOT NULL DEFAULT 0,
    total_amount REAL NOT NULL DEFAULT 0,
    exported_by INTEGER NOT NULL,
    exported_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (settlement_period_id) REFERENCES settlement_periods(id),
    FOREIGN KEY (exported_by) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS csv_import_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    settlement_period_id INTEGER NOT NULL,
    file_name TEXT NOT NULL,
    total_records INTEGER NOT NULL DEFAULT 0,
    success_records INTEGER NOT NULL DEFAULT 0,
    error_records INTEGER NOT NULL DEFAULT 0,
    error_details TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (settlement_period_id) REFERENCES settlement_periods(id)
);

CREATE TABLE IF NOT EXISTS bank_branches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bank_code TEXT NOT NULL,
    bank_name TEXT NOT NULL,
    bank_name_kana TEXT,
    branch_code TEXT NOT NULL,
    branch_name TEXT NOT NULL,
    branch_name_kana TEXT,
    UNIQUE (bank_code, branch_code)
);
"""


def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(current_app.config['DATABASE'])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(e=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.executescript(SCHEMA)
    db.commit()


class User(UserMixin):
    def __init__(self, row):
        self.id = row['id']
        self.login_id = row['login_id']
        self.password_hash = row['password_hash']
        self.role = row['role']
        self.display_name = row['display_name']
        self.association_id = row['association_id']
        self.dentist_id = row['dentist_id']
        self.is_active_flag = row['is_active']

    @property
    def is_active(self):
        return bool(self.is_active_flag)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @staticmethod
    def get_by_id(user_id):
        db = get_db()
        row = db.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
        return User(row) if row else None

    @staticmethod
    def get_by_login_id(login_id):
        db = get_db()
        row = db.execute('SELECT * FROM users WHERE login_id = ?', (login_id,)).fetchone()
        return User(row) if row else None
