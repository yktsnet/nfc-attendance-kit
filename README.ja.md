[🇬🇧 English](README.md) | [🇯🇵 日本語](README.ja.md)

# nfc-attendance-kit

[![CI](https://github.com/yktsnet/nfc-attendance-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/yktsnet/nfc-attendance-kit/actions/workflows/ci.yml)

NFC カードをかざすだけで出退勤を記録し、給与計算に使う集計を Google スプレッドシートに自動で並べる勤怠システム。Raspberry Pi 2 と市販のカードリーダーで動く。

## Why

あるマンション管理会社の会計を見ると、人件費が6割を占めていた。ところが、その根拠になる勤務時間は紙の自己申告で、申告が正しいかを確かめる手段が無かった。人件費をどう見直すかを決めるには、先に正確な記録が要る。

記録の方法を替えても、スタッフが使わなければ記録は集まらない。使うのは、Excel で改行する操作にも慣れていない人たちである。そこで打刻の操作はカードをかざすことだけにし、管理者が集計を見る場所も使い慣れたスプレッドシートのままにした。

| | 導入前 | 導入後 |
|---|---|---|
| 出退勤の記録 | 紙に自己申告する | カードをかざす。説明なしで初日から定着した |
| 給与の集計 | 管理者が手で集計し、手書きで計算する | スプレッドシートに自動で並ぶ。管理者の作業は月に約5時間減った |
| 申告と実態の差 | 月に3〜4万円ほどの差異があった | 打刻の記録が残り、差異が抑えられた |

導入の経緯は [Zenn の記事](https://zenn.dev/yktsnet/articles/202604-nfc-attendance-raspberry-pi-2) にある。

## How it works

```mermaid
flowchart TD
    Staff(["👤 スタッフ"]) ==>|カードをかざす| Reader["attendance-reader"]
    Reader -->|先に記録する| Log[("📄 打刻の記録<br/>JSONL")]
    Log --> Discord["attendance-discord"]
    Log --> Payroll["attendance-payroll"]
    Discord -.->|Webhook| Screen["💬 Discord<br/>古いノート PC に表示"]
    Payroll -.->|HTTPS| GAS["Google Apps Script"]
    GAS --> Sheet[("📊 スプレッドシート")]
    Sheet --> Manager(["👤 管理者"])
```

太線は人の操作、点線は外部サービスへの送信を表す。人が操作するのはカードをかざすところだけで、残りは3つの systemd サービスが受け持つ。

| サービス | 役割 | 動かす機器 |
|---|---|---|
| `attendance-reader` | カードの UID を読み、出勤か退勤かを判定して記録する | リーダーをつないだ機器 |
| `attendance-discord` | 記録を追い、打刻の結果を Discord に投稿する | 記録のファイルを読める機器 |
| `attendance-payroll` | 1日1回、勤務時間と給与を計算してスプレッドシートへ送る | 記録のファイルを読める機器 |

1台で動かすなら、3つとも同じ機器で動かす。

## Setup

次のものを用意する。

- Linux の機器（Raspberry Pi 2 で足りる）と Python 3.11 以上
- PC/SC 対応の NFC リーダー（動作を確かめたのは Sony RC-S300）と、人数分の NFC カード
- Google アカウントと、Discord の Webhook URL

導入の手順は [docs/setup.ja.md](docs/setup.ja.md) に、導入したあとの作業（社員の追加、時給の変更、異常 flag の見方、記録の直し方）は [docs/operations.ja.md](docs/operations.ja.md) にある。

## Tech Stack

| 区分 | 技術 | 選んだ理由 |
|---|---|---|
| 記録と計算 | Python（標準ライブラリのみ） | `pip install` が要らず、Raspberry Pi OS の Python でそのまま動く |
| リーダーの制御 | PC/SC（`pcscd`、`opensc-tool`） | リーダーの機種に依存しない |
| 記録の保存 | JSONL ファイル | データベースを持たず、バックアップはファイルのコピーで済む |
| 常駐と定期実行 | systemd の user service と timer | root 権限が要らず、1台でも複数台でも同じ設定で動く |
| 集計の表示 | Google Apps Script とスプレッドシート | 専用のサーバーを持たず、閲覧・共有・印刷を Google に任せられる |
| 打刻の表示 | Discord Webhook | URL を1つ設定するだけで、表示用の画面を作らずに済む |

## Design Decisions

- **操作はかざすだけにする**: スマートフォンのアプリも Web フォームもボタンも使わない
- **出勤と退勤は前の状態から判定する**: ボタンで選ばせない代わりに、二度かざしや打刻忘れはシステムが見分ける
- **異常を推測で埋めない**: 打刻忘れは flag を付けて残し、給与に推測の値を混ぜない
- **記録してから送る**: 回線が切れても打刻を失わない
- **管理画面を作らない**: スプレッドシートと Discord で済ませる

それぞれの理由と、この構成でできないことは [docs/design-decisions.ja.md](docs/design-decisions.ja.md) にある。

## Scope

従業員が数十名までの事業所で、1日に出勤と退勤が1回ずつの勤務を対象にする。次の現場には向かない。

- 厳密な本人確認が要る（カードの貸し借りは防げない）
- 夜勤で日付をまたぐ、または中抜けを打刻で記録したい
- 承認の流れやシフト管理も同じ仕組みで扱いたい

## Development

```bash
pip install pytest
pytest
```

テストは、打刻の判定、記録の保存、給与計算を対象にする。リーダーも外部サービスも要らない。

変えてはいけない振る舞いは、人が承認してからテストの直前に `Guarantee:` コメントで書く。書き出した一覧が [docs/guarantees.md](docs/guarantees.md)（英語）である。開発の進め方は [sdlc-kit](https://github.com/yktsnet/sdlc-kit) に基づく。

## License

MIT
