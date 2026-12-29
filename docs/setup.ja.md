[🇬🇧 English](setup.md) | [🇯🇵 日本語](setup.ja.md)

# Setup

NFC リーダーの接続から、サービスの常駐、スプレッドシートとの連携までの手順である。用意するものは [README の Setup](../README.ja.md#setup) に、導入したあとの作業は [operations.ja.md](operations.ja.md) にある。

## 1. Clone とパッケージ

systemd の設定は `~/nfc` を前提にしているので、この場所に clone する。Ubuntu 22.04 以降、Debian 11 以降、Raspberry Pi OS を想定している。

```bash
git clone https://github.com/yktsnet/nfc-attendance-kit.git ~/nfc
cd ~/nfc

sudo apt update
sudo apt install -y pcscd libccid opensc
python3 --version  # 3.11 以上
```

## 2. PC/SC サービス

```bash
sudo systemctl enable --now pcscd

# リーダーが認識されているか確認
opensc-tool --list-readers
# → 0: Sony RC-S300 ...
```

## 3. 接続情報

```bash
cp config/attendance/discord.env.example config/attendance/discord.env
cp config/attendance/gas.env.example     config/attendance/gas.env

nano config/attendance/discord.env
nano config/attendance/gas.env
```

## 4. カードの登録

UID マップのテンプレートをコピーし、カード UID と社員 ID を対応付ける。

```bash
cp config/attendance/uid_map.json.example config/attendance/uid_map.json
nano config/attendance/uid_map.json
```

```json
{
  "0123456789ABCD": "emp01",
  "FEDCBA98765432": "emp02"
}
```

カードの UID は次のコマンドで確認できる。

```bash
opensc-tool --reader 0 --wait --card-driver default --send-apdu FF:CA:00:00:00
# "Received" 行の16進バイト列が UID
```

## 5. 社員の設定

```bash
cp config/employees/emp.env.example config/employees/emp01.env
nano config/employees/emp01.env
```

```ini
NAME=山田太郎
HOURLY_YEN=1500
ROUND_UNIT_MINUTES=5
```

ファイル名（`emp01.env`）は `uid_map.json` の値と一致させる。

## 6. サービスの常駐

```bash
mkdir -p ~/.config/systemd/user
cp config/systemd/usr/*.service ~/.config/systemd/user/
cp config/systemd/usr/*.timer   ~/.config/systemd/user/

systemctl --user daemon-reload

systemctl --user enable --now attendance-reader
systemctl --user enable --now attendance-discord
systemctl --user enable --now attendance-payroll.timer

loginctl enable-linger $USER
```

動作確認：

```bash
systemctl --user status attendance-reader
journalctl --user -u attendance-reader -f
```

複数の機器に分けるときは、[README の How it works](../README.ja.md#how-it-works) の表を見て、その機器で動かすサービスだけを有効にする。給与の計算は毎日 0:05（日本時間）に動く。

## 7. Google Apps Script のデプロイ

1. Google スプレッドシートを新規作成し、URL から **スプレッドシート ID** を控える
2. **拡張機能 → Apps Script** を開く
3. `gas/nfc_reader/` 内の `Code.js` と `payroll_views.js` を貼り付ける
4. `Code.js` の `SPREADSHEET_ID` を手順 1 の ID に書き換える
5. `payroll_views.js` の `PAYROLL_VIEW_EMP_LABELS` は空のままでよい。氏名は社員の設定から入る
6. **デプロイ → 新しいデプロイ → ウェブアプリ** で公開する
   - 実行ユーザー: **自分**
   - アクセスできるユーザー: **全員**
7. デプロイ URL を `config/attendance/gas.env` の `ATT_GAS_URL` に設定する

`Code.js` は送信元を確かめない。URL を知っている人は記録を書き込めて、消すこともできるので、デプロイ URL を公開しない。`ATT_GAS_TOKEN` は送信時に付くが、`Code.js` では使っていない。
