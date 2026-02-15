"""Zengin (全銀) format file generation.

Fixed-length 120 bytes/record, half-width kana + alphanumeric.
Structure: Header(1) + Data(2) x N + Trailer(8) + End(9)
"""


def _to_half_kana(text):
    """Convert full-width kana to half-width kana (simple mapping)."""
    if not text:
        return ''
    FULL_TO_HALF = str.maketrans(
        'アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲンァィゥェォッャュョ゛゜ー　',
        'ｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾅﾆﾇﾈﾉﾊﾋﾌﾍﾎﾏﾐﾑﾒﾓﾔﾕﾖﾗﾘﾙﾚﾛﾜｦﾝｧｨｩｪｫｯｬｭｮﾞﾟｰ '
    )
    # Handle dakuten/handakuten combinations
    result = text.translate(FULL_TO_HALF)
    # Process voiced/semi-voiced marks: ガ→ｶﾞ etc
    replacements = {
        'ガ': 'ｶﾞ', 'ギ': 'ｷﾞ', 'グ': 'ｸﾞ', 'ゲ': 'ｹﾞ', 'ゴ': 'ｺﾞ',
        'ザ': 'ｻﾞ', 'ジ': 'ｼﾞ', 'ズ': 'ｽﾞ', 'ゼ': 'ｾﾞ', 'ゾ': 'ｿﾞ',
        'ダ': 'ﾀﾞ', 'ヂ': 'ﾁﾞ', 'ヅ': 'ﾂﾞ', 'デ': 'ﾃﾞ', 'ド': 'ﾄﾞ',
        'バ': 'ﾊﾞ', 'ビ': 'ﾋﾞ', 'ブ': 'ﾌﾞ', 'ベ': 'ﾍﾞ', 'ボ': 'ﾎﾞ',
        'パ': 'ﾊﾟ', 'ピ': 'ﾋﾟ', 'プ': 'ﾌﾟ', 'ペ': 'ﾍﾟ', 'ポ': 'ﾎﾟ',
        'ヴ': 'ｳﾞ',
    }
    for full, half in replacements.items():
        result = result.replace(full, half)
    return result


def _pad_right(s, length):
    """Pad string with spaces to the right, encode in shift_jis."""
    encoded = s.encode('shift_jis', errors='replace')
    if len(encoded) > length:
        encoded = encoded[:length]
    return encoded.ljust(length)


def _pad_left_zero(s, length):
    """Pad string with zeros to the left."""
    return s.zfill(length)[:length].encode('ascii', errors='replace')


def _num_field(value, length):
    """Format number as zero-padded field."""
    return str(int(value)).zfill(length)[:length].encode('ascii', errors='replace')


def generate_zengin_file(association, details_with_dentists, bank_branches_lookup):
    """Generate Zengin format transfer file.

    Args:
        association: Association record
        details_with_dentists: List of (deduction_detail, dentist) tuples
        bank_branches_lookup: Dict of (bank_code, branch_code) -> branch record

    Returns:
        bytes: The complete Zengin format file content
    """
    def _get_branch(bank_code, branch_code):
        b = bank_branches_lookup.get((bank_code, branch_code))
        if b is None:
            return '', ''
        return b['bank_name_kana'] or '', b['branch_name_kana'] or ''

    records = []

    # --- Header Record (区分1) ---
    header = bytearray(120)
    header[0:1] = b'1'                    # データ区分
    header[1:3] = b'21'                   # 種別コード（総合振込）
    header[3:4] = b'0'                    # コード区分(0:JIS)

    # 委託者コード（10桁）- use association code padded
    header[4:14] = _pad_right(association['code'] or '', 10)

    # 委託者名（40桁）
    holder_kana = _to_half_kana(association['account_holder'] or association['name'] or '')
    header[14:54] = _pad_right(holder_kana, 40)

    # 振込日（4桁 MMDD）- use current month last day placeholder
    header[54:58] = b'0000'

    # 仕向銀行（4桁+15桁カナ名）
    header[58:62] = _pad_left_zero(association['bank_code'] or '0000', 4)
    assoc_bank_kana, assoc_branch_kana = _get_branch(
        association['bank_code'], association['branch_code'])
    header[62:77] = _pad_right(_to_half_kana(assoc_bank_kana), 15)

    # 仕向支店（3桁+15桁カナ名）
    header[77:80] = _pad_left_zero(association['branch_code'] or '000', 3)
    header[80:95] = _pad_right(_to_half_kana(assoc_branch_kana), 15)

    # 預金種目(1桁) + 口座番号(7桁)
    acct_type = '1' if (association['account_type'] or '') in ('普通', '1') else '2'
    header[95:96] = acct_type.encode('ascii')
    header[96:103] = _pad_left_zero(association['account_number'] or '0000000', 7)

    # ダミー
    header[103:120] = b' ' * 17

    records.append(bytes(header))

    # --- Data Records (区分2) ---
    total_count = 0
    total_amount = 0

    for detail, dentist in details_with_dentists:
        if detail['net_transfer_amount'] <= 0:
            continue

        data = bytearray(120)
        data[0:1] = b'2'  # データ区分

        # 被仕向銀行（4桁+15桁カナ名）
        data[1:5] = _pad_left_zero(dentist['bank_code'] or '0000', 4)
        d_bank_kana, d_branch_kana = _get_branch(
            dentist['bank_code'], dentist['branch_code'])
        data[5:20] = _pad_right(_to_half_kana(d_bank_kana), 15)

        # 被仕向支店（3桁+15桁カナ名）
        data[20:23] = _pad_left_zero(dentist['branch_code'] or '000', 3)
        data[23:38] = _pad_right(_to_half_kana(d_branch_kana), 15)

        # 手形交換所番号（4桁ダミー）
        data[38:42] = b'0000'

        # 預金種目(1桁) + 口座番号(7桁)
        d_acct_type = '1' if (dentist['account_type'] or '') in ('普通', '1') else '2'
        data[42:43] = d_acct_type.encode('ascii')
        data[43:50] = _pad_left_zero(dentist['account_number'] or '0000000', 7)

        # 受取人名（30桁）
        holder = _to_half_kana(dentist['account_holder'] or dentist['name_kana'] or dentist['name'] or '')
        data[50:80] = _pad_right(holder, 30)

        # 振込金額（10桁）
        amount = int(detail['net_transfer_amount'])
        data[80:90] = _num_field(amount, 10)

        # 新規コード(1桁) + 顧客コード1(10桁) + 顧客コード2(10桁) + 振込区分(1桁)
        data[90:91] = b'0'
        data[91:101] = _pad_right(dentist['code'] or '', 10)
        data[101:111] = b' ' * 10
        data[111:112] = b'7'  # 電信扱

        # ダミー
        data[112:120] = b' ' * 8

        records.append(bytes(data))
        total_count += 1
        total_amount += amount

    # --- Trailer Record (区分8) ---
    trailer = bytearray(120)
    trailer[0:1] = b'8'
    trailer[1:7] = _num_field(total_count, 6)
    trailer[7:19] = _num_field(total_amount, 12)
    trailer[19:120] = b' ' * 101
    records.append(bytes(trailer))

    # --- End Record (区分9) ---
    end = bytearray(120)
    end[0:1] = b'9'
    end[1:120] = b' ' * 119
    records.append(bytes(end))

    return b'\r\n'.join(records), total_count, total_amount
