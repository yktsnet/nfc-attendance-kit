[🇬🇧 English](setup.md) | [🇯🇵 日本語](setup.ja.md)

# Setup

From connecting the NFC reader to running the services and linking the spreadsheet. [Setup in the README](../README.md#setup) lists what you need, and [operations.md](operations.md) covers the work after installation.

## 1. Clone and packages

Clone to `~/nfc`, because the systemd units expect that location. The steps assume Ubuntu 22.04 or later, Debian 11 or later, or Raspberry Pi OS.

```bash
git clone https://github.com/yktsnet/nfc-attendance-kit.git ~/nfc
cd ~/nfc

sudo apt update
sudo apt install -y pcscd libccid opensc
python3 --version  # 3.11 or later
```

## 2. PC/SC service

```bash
sudo systemctl enable --now pcscd

# Verify the reader is recognized
opensc-tool --list-readers
# → 0: Sony RC-S300 ...
```

## 3. Secrets

```bash
cp config/attendance/discord.env.example config/attendance/discord.env
cp config/attendance/gas.env.example     config/attendance/gas.env

nano config/attendance/discord.env
nano config/attendance/gas.env
```

## 4. NFC card registration

Copy the UID map template and map card UIDs to employee IDs.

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

Check a card's UID with:

```bash
opensc-tool --reader 0 --wait --card-driver default --send-apdu FF:CA:00:00:00
# The hex byte string in the "Received" line is the UID
```

## 5. Employee config

```bash
cp config/employees/emp.env.example config/employees/emp01.env
nano config/employees/emp01.env
```

```ini
NAME=Taro Yamada
HOURLY_YEN=1500
ROUND_UNIT_MINUTES=5
```

The filename (`emp01.env`) must match the value in `uid_map.json`.

## 6. systemd deploy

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

Verify:

```bash
systemctl --user status attendance-reader
journalctl --user -u attendance-reader -f
```

To split the services across machines, check the table in [How it works in the README](../README.md#how-it-works) and enable only the ones each machine runs. The payroll calculation runs every day at 0:05 JST.

## 7. Google Apps Script deploy

1. Create a new Google Spreadsheet and note the **Spreadsheet ID** from the URL
2. Open **Extensions → Apps Script**
3. Paste `Code.js` and `payroll_views.js` from `gas/nfc_reader/`
4. Replace `SPREADSHEET_ID` in `Code.js` with the ID from step 1
5. Leave `PAYROLL_VIEW_EMP_LABELS` in `payroll_views.js` empty. Names come from the employee config
6. **Deploy → New deployment → Web app**
   - Execute as: **Me**
   - Who has access: **Anyone**
7. Set the deployment URL as `ATT_GAS_URL` in `config/attendance/gas.env`

`Code.js` does not check who is sending. Anyone who knows the deployment URL can write records, and can also delete them, so do not publish it. `ATT_GAS_TOKEN` is sent with each request, but `Code.js` does not use it.
