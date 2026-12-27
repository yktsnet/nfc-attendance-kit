# CLAUDE.md

## コマンド

- テスト: `nix-shell -p python3 python3Packages.pytest --run "pytest"`（pytest.ini で pythonpath=. 設定済み）
- 構文チェック: `python -m py_compile lib/payroll_calc.py`（変更ファイルごと）
- **`pip install` を直接実行しない**。pytest 等の依存は `nix-shell -p` で取る

## アーキテクチャの要点

- NFC リーダー（RC-S300 / PC/SC）でカードの UID を読み取り、`config/attendance/uid_map.json` で社員に紐付ける。
- `core/` が 3 つのエントリポイント: `attendance_reader.py`（打刻）、`attendance_discord.py`（Discord 通知）、`attendance_payroll.py`（給与計算・GAS 同期）。
- `lib/` が共通ロジック: ルール判定・打刻保存・給与計算・GAS 連携・JST 時刻。
- 設定は `config/` 配下の `.env` ファイルと JSON。秘密値は `.gitignore` で除外済み。
- ランタイム状態（打刻ログ・キャッシュ）は `state/` に保存（ignore 対象）。
- `gas/` は Google Apps Script（スプレッドシート連携）。Python とは独立。

## 規約

- 時刻は `lib/time_jst.py` 経由で JST を扱う。
- 設定は `lib/env_loader.py` で読む。テンプレートは `.example` を付けて追跡し、実値は ignore する。
- テストは NFC リーダー・Discord・GAS に依存させない。
- GAS との連携は `lib/gas_sync.py` からの HTTP だけで行う。

## 保証

`lib/attendance_rules.py`・`lib/attendance_store.py`・`lib/payroll_calc.py` の公開関数・クラス・メソッドと、その戻り値・送出例外・ログ出力が約束することは、それを守るテストの直前に `# Guarantee: <英語で1文>` と書く。アンダースコア始まりの関数・メソッド、`core/` のエントリポイント、`gas/`、NFC リーダーなどハードウェアの動作、手で確かめる操作は保証にしない。

- 保証を足す・変える・消すときは、先に英文と日本語訳を Issue の保証節に置き、user の承認を受ける
- コメントを直したら `python3 .claude/scripts/guarantees.py list --write` で `docs/guarantees.md` を書き出す。手では直さない
- commit の前に `python3 .claude/scripts/guarantees.py changed` を実行し、承認に無い既存の保証が出たら user に聞く

## 検証手段

- `nix-shell -p python3 python3Packages.pytest --run "pytest"`
- 変更した `.py` に `python -m py_compile`
- `core/` の実行・NFC ハードウェア動作は user が確認
