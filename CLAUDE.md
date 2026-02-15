# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## プロジェクト概要

銀行が受託している歯科医師会の診療報酬精算業務をWeb化するシステム。国からの診療報酬データ取込→控除計算→承認→帳票出力→振込データ出力の一連の業務フローをシステム化する。

### 業務要件

- 当行との取引がある複数の歯科医師会がある
- 各歯科医師会に複数の歯科医が加入している
- 国から歯科医に支給される診療報酬は、歯科医が所属する歯科医師会に振り込まれる
- 歯科医師会は、診療報酬から所定の会費等を差し引いた金額を控除し、配下の歯科医に差額を振り込む
- 各歯科医は、自身が主宰する勉強会やゴルフ会などの会費を、診療報酬からの控除額に含め、自身の口座に合算して振り込ませることができる
- 銀行は精算業務の疎明資料として、各歯科医師会に控除結果明細、各歯科医に控除結果を郵送する

## 技術スタック

- **Flask** (3.1.0) + Flask-Login (0.6.3) - Webフレームワーク・認証
- **SQLite** - データベース（ORM不使用、sqlite3モジュール直接利用）
- **ReportLab** (4.2.5) - PDF帳票生成
- **Jinja2テンプレート** - フロントエンド（CSS自前、JSフレームワークなし）

## コマンド

```bash
# 開発サーバー起動
.venv/bin/python run.py

# テストデータ投入（DB初期化含む）
rm -f ishikai.db && .venv/bin/python seed.py

# パッケージインストール
.venv/bin/pip install -r requirements.txt
```

## アーキテクチャ

### Blueprint構成

| Blueprint | URL prefix | 役割 |
|-----------|-----------|------|
| auth_bp | - | ログイン/ログアウト |
| main_bp | - | ダッシュボード、ユーザー管理、個人明細、精算履歴 |
| associations_bp | /associations | 歯科医師会CRUD、会費ルール管理 |
| dentists_bp | - | 歯科医CRUD（/associations/<id>/dentists配下） |
| clubs_bp | /clubs | 会管理、メンバー管理、会費設定 |
| settlements_bp | /settlements | 精算期間、CSV取込、控除計算、承認フロー |
| reports_bp | - | PDF帳票（/settlements/<id>/reports配下） |
| transfers_bp | - | 全銀フォーマット出力（/settlements/<id>/transfer配下） |

### データベースアクセスパターン

ORMではなくsqlite3を直接利用。`app/models.py`の`get_db()`でFlask `g`オブジェクト経由のコネクションを取得。`sqlite3.Row`をrow_factoryに設定しているため、カラムは`row['column_name']`でアクセスする（`.get()`メソッドは使用不可）。

### 3ロールの権限制御

- **bank_admin**: 全歯科医師会を横断操作。精算作成・計算・銀行承認・振込出力が可能
- **association_staff**: 所属歯科医師会のみ。歯科医管理・医師会承認が可能
- **dentist**: 自身のデータのみ。会の主宰・メンバー管理が可能

`app/auth/decorators.py`の`@role_required()`と`@association_access_required`で制御。

### 精算ワークフロー（状態遷移）

```
draft → imported → calculated → association_reviewing → association_approved → bank_reviewing → bank_approved → exported
```

差戻し: association_reviewing → calculated、bank_reviewing → association_reviewing

### 2パス控除計算（calculator.py）

**第1パス**: 各歯科医の控除額を計算（会費ルール＋会費を適用し、beneficiary_dentist_idを記録）
**第2パス**: 主宰者の徴収額を集計し、net_transfer_amountを更新

会費ルールは3種別: `fixed`（定額）、`rate`（定率）、`tiered`（段階、JSON設定）

### 帳票・ファイル出力

- **PDF**: ReportLabのHeiseiKakuGo-W5フォント使用。医師会向け（A4横）と歯科医個人向け（A4縦）の2種
- **全銀フォーマット**: 120バイト固定長、Shift_JIS、半角カナ。ヘッダ(1)+データ(2)×N+トレーラ(8)+エンド(9)

## テストアカウント（seed.py実行後）

| ID | Password | Role |
|----|----------|------|
| admin | admin123 | bank_admin |
| tokyo_staff / osaka_staff | staff123 | association_staff |
| tanaka / suzuki / yamada | dentist123 | dentist |
