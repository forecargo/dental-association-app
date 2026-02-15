"""2-pass deduction calculation algorithm."""
import json
from app.models import get_db


def calculate_deductions(settlement_period_id):
    """Execute the 2-pass deduction calculation.

    Pass 1: Calculate deductions for each dentist (association fees + club fees)
    Pass 2: Aggregate club income for club owners and compute net transfer amounts
    """
    db = get_db()

    period = db.execute('SELECT * FROM settlement_periods WHERE id=?',
                        (settlement_period_id,)).fetchone()
    if not period:
        raise ValueError('精算期間が見つかりません')

    association_id = period['association_id']
    year_month = period['year_month']

    # Clear previous calculation results
    old_details = db.execute(
        'SELECT id FROM deduction_details WHERE settlement_period_id=?',
        (settlement_period_id,)).fetchall()
    for d in old_details:
        db.execute('DELETE FROM deduction_detail_items WHERE deduction_detail_id=?', (d['id'],))
    db.execute('DELETE FROM deduction_details WHERE settlement_period_id=?', (settlement_period_id,))

    # Get reward data
    rewards = db.execute(
        'SELECT * FROM reward_data WHERE settlement_period_id=?', (settlement_period_id,)).fetchall()
    if not rewards:
        raise ValueError('診療報酬データがありません')

    # Get fee rules effective for this period
    fee_rules = db.execute(
        "SELECT * FROM association_fee_rules WHERE association_id=? "
        "AND (effective_from IS NULL OR effective_from <= ?) "
        "AND (effective_to IS NULL OR effective_to >= ?) "
        "ORDER BY sort_order",
        (association_id, year_month, year_month)
    ).fetchall()

    # Get active clubs and their fees for this period
    clubs_with_fees = db.execute(
        "SELECT c.id as club_id, c.owner_dentist_id, c.name as club_name, cf.fee_amount "
        "FROM clubs c JOIN club_fees cf ON c.id = cf.club_id "
        "WHERE c.association_id=? AND c.is_active=1 "
        "AND (cf.effective_from IS NULL OR cf.effective_from <= ?) "
        "AND (cf.effective_to IS NULL OR cf.effective_to >= ?)",
        (association_id, year_month, year_month)
    ).fetchall()

    # Build club membership lookup: dentist_id -> [(club_id, owner_dentist_id, club_name, fee_amount)]
    club_memberships = {}
    for cwf in clubs_with_fees:
        members = db.execute(
            "SELECT dentist_id FROM club_members WHERE club_id=? AND is_active=1",
            (cwf['club_id'],)
        ).fetchall()
        for m in members:
            if m['dentist_id'] not in club_memberships:
                club_memberships[m['dentist_id']] = []
            club_memberships[m['dentist_id']].append({
                'club_id': cwf['club_id'],
                'owner_dentist_id': cwf['owner_dentist_id'],
                'club_name': cwf['club_name'],
                'fee_amount': cwf['fee_amount'],
            })

    # --- Pass 1: Calculate deductions for each dentist ---
    for reward in rewards:
        dentist_id = reward['dentist_id']
        reward_amount = reward['reward_amount']
        total_deduction = 0.0

        # Insert deduction detail
        cursor = db.execute(
            "INSERT INTO deduction_details (settlement_period_id, dentist_id, reward_amount, "
            "total_deduction, transfer_amount, club_income, net_transfer_amount) "
            "VALUES (?,?,?,0,0,0,0)",
            (settlement_period_id, dentist_id, reward_amount)
        )
        detail_id = cursor.lastrowid

        # Apply association fee rules
        for rule in fee_rules:
            amount = _calc_fee(rule, reward_amount)
            if amount > 0:
                db.execute(
                    "INSERT INTO deduction_detail_items "
                    "(deduction_detail_id, item_type, item_name, amount, beneficiary_dentist_id) "
                    "VALUES (?,?,?,?,NULL)",
                    (detail_id, 'association_fee', rule['name'], amount)
                )
                total_deduction += amount

        # Apply club fees (member pays, owner receives)
        if dentist_id in club_memberships:
            for cm in club_memberships[dentist_id]:
                db.execute(
                    "INSERT INTO deduction_detail_items "
                    "(deduction_detail_id, item_type, item_name, amount, beneficiary_dentist_id) "
                    "VALUES (?,?,?,?,?)",
                    (detail_id, 'club_fee', cm['club_name'], cm['fee_amount'],
                     cm['owner_dentist_id'])
                )
                total_deduction += cm['fee_amount']

        transfer_amount = reward_amount - total_deduction
        db.execute(
            "UPDATE deduction_details SET total_deduction=?, transfer_amount=? WHERE id=?",
            (total_deduction, transfer_amount, detail_id)
        )

    # --- Pass 2: Aggregate club income for owners ---
    # Sum all club_fee items grouped by beneficiary_dentist_id
    club_incomes = db.execute(
        "SELECT ddi.beneficiary_dentist_id, SUM(ddi.amount) as total_income "
        "FROM deduction_detail_items ddi "
        "JOIN deduction_details dd ON ddi.deduction_detail_id=dd.id "
        "WHERE dd.settlement_period_id=? AND ddi.item_type='club_fee' "
        "AND ddi.beneficiary_dentist_id IS NOT NULL "
        "GROUP BY ddi.beneficiary_dentist_id",
        (settlement_period_id,)
    ).fetchall()

    for ci in club_incomes:
        db.execute(
            "UPDATE deduction_details SET club_income=?, "
            "net_transfer_amount = transfer_amount + ? "
            "WHERE settlement_period_id=? AND dentist_id=?",
            (ci['total_income'], ci['total_income'],
             settlement_period_id, ci['beneficiary_dentist_id'])
        )

    # For dentists without club income, net_transfer_amount = transfer_amount
    db.execute(
        "UPDATE deduction_details SET net_transfer_amount = transfer_amount "
        "WHERE settlement_period_id=? AND club_income = 0",
        (settlement_period_id,)
    )

    # Update settlement status
    db.execute(
        "UPDATE settlement_periods SET status='calculated', "
        "updated_at=datetime('now','localtime') WHERE id=?",
        (settlement_period_id,)
    )
    db.commit()


def _calc_fee(rule, reward_amount):
    """Calculate fee based on rule type."""
    fee_type = rule['fee_type']
    fee_value = rule['fee_value']

    if fee_type == 'fixed':
        return fee_value
    elif fee_type == 'rate':
        return round(reward_amount * fee_value, 0)
    elif fee_type == 'tiered':
        # tier_config is JSON: [{"up_to": 500000, "rate": 0.01}, {"up_to": null, "rate": 0.02}]
        try:
            tiers = json.loads(rule['tier_config'] or '[]')
        except (json.JSONDecodeError, TypeError):
            return 0
        total = 0.0
        prev_limit = 0
        for tier in tiers:
            up_to = tier.get('up_to')
            rate = tier.get('rate', 0)
            if up_to is None:
                taxable = reward_amount - prev_limit
            else:
                taxable = min(reward_amount, up_to) - prev_limit
            if taxable > 0:
                total += taxable * rate
            if up_to is not None:
                prev_limit = up_to
            if up_to is not None and reward_amount <= up_to:
                break
        return round(total, 0)
    return 0
