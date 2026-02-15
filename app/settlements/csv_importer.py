"""CSV import for reward data."""
import csv
import io
import json
from app.models import get_db


def import_csv(settlement_period_id, file_storage):
    """Import reward data from CSV file.

    Expected CSV format:
    歯科医コード,診療報酬額
    D001,1500000
    D002,800000
    """
    db = get_db()

    period = db.execute('SELECT * FROM settlement_periods WHERE id=?',
                        (settlement_period_id,)).fetchone()
    if not period:
        raise ValueError('精算期間が見つかりません')

    association_id = period['association_id']
    content = file_storage.read().decode('utf-8-sig')
    reader = csv.DictReader(io.StringIO(content))

    total = 0
    success = 0
    errors = []

    for i, row in enumerate(reader, 1):
        total += 1
        code = row.get('歯科医コード', '').strip()
        amount_str = row.get('診療報酬額', '').strip()

        if not code or not amount_str:
            errors.append(f'行{i}: 歯科医コードまたは診療報酬額が空です')
            continue

        try:
            amount = float(amount_str)
        except ValueError:
            errors.append(f'行{i}: 診療報酬額が数値ではありません: {amount_str}')
            continue

        dentist = db.execute(
            'SELECT id FROM dentists WHERE association_id=? AND code=? AND is_active=1',
            (association_id, code)
        ).fetchone()

        if not dentist:
            errors.append(f'行{i}: 歯科医コード {code} が見つかりません')
            continue

        try:
            db.execute(
                "INSERT OR REPLACE INTO reward_data "
                "(settlement_period_id, dentist_id, reward_amount, import_source) "
                "VALUES (?,?,?,'csv')",
                (settlement_period_id, dentist['id'], amount)
            )
            success += 1
        except Exception as e:
            errors.append(f'行{i}: 登録エラー - {e}')

    # Log import
    db.execute(
        "INSERT INTO csv_import_logs "
        "(settlement_period_id, file_name, total_records, success_records, error_records, error_details) "
        "VALUES (?,?,?,?,?,?)",
        (settlement_period_id, file_storage.filename, total, success, len(errors),
         json.dumps(errors, ensure_ascii=False) if errors else None)
    )

    if success > 0:
        db.execute(
            "UPDATE settlement_periods SET status='imported', "
            "updated_at=datetime('now','localtime') WHERE id=? AND status='draft'",
            (settlement_period_id,)
        )

    db.commit()

    return {'total': total, 'success': success, 'errors': errors}
