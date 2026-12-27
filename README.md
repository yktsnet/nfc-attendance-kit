[🇬🇧 English](README.md) | [🇯🇵 日本語](README.ja.md)

# NFC Attendance & Payroll System

[![CI](https://github.com/yktsnet/nfc-attendance-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/yktsnet/nfc-attendance-kit/actions/workflows/ci.yml)

A clock-in and payroll system combining the Sony RC-S300 (PaSoRi) with a Raspberry Pi.
**Just tap an NFC card** to record attendance. The system also posts a Discord notification and totals the records in Google Sheets automatically.

```mermaid
flowchart TD
    User(["👤 Staff Member"])
    
    subgraph Edge["Edge Node (Pi 2)"]
        Reader["NFC Reader"]
        Logic{{"Python Service"}}
        Reader -- "UID Scan" --> Logic
    end
    
    subgraph Cloud["Cloud Backend"]
        GAS["API Gateway (GAS)"]
        Sheets[("Database (Google Sheets)")]
        GAS -- "Sync" --> Sheets
    end
    
    subgraph Kiosk["Dashboard (Old Laptop)"]
        Webhook("💬 Discord Webhook")
        Display["Kiosk View"]
        Webhook -- "Real-time UI" --> Display
    end
    
    User == "NFC Tap" ==> Reader
    Logic -. "HTTPS POST" .-> GAS
    Logic -. "JSON Payload" .-> Webhook
```


## Architecture

| Component | Role |
|-----------|------|
| **Edge (Pi 2)** | Controls Sony RC-S300 via PC/SC and reads NFC UIDs |
| **Logic** | Python handles 5-minute debounce, 15-hour timeout, and midnight rollover |
| **Backend (GAS)** | Syncs to Google Sheets via HTTPS API |
| **Notifications** | Real-time feedback via Discord Webhook |

## Design principles

- **Simplicity**: Employees only need to tap their card
- **Reuse existing hardware**: Works on a Raspberry Pi 2 or an older PC. No pip dependencies (standard library only)
- **Error prevention**: The system handles debouncing, timeouts, and midnight rollover

## Tech stack

| Category | Details | Reason |
|----------|---------|--------|
| Language | Python 3.11+ (standard library only) | Zero pip dependencies simplifies deployment to Raspberry Pi |
| Language | JavaScript (GAS) | Native integration with Google Sheets |
| Infrastructure | Linux systemd user services | No root required; persistent with `loginctl enable-linger` |
| Hardware | Sony RC-S300/P, Raspberry Pi 2 | Reuses existing hardware; the PC/SC standard abstracts NFC readers |
| Notifications | Discord Webhook | No bot required; one URL is all it takes |

## Design decisions

- **Standard library only**: There is no `pip install` step, so you can clone and run. It works with the Python on Raspberry Pi OS and needs no additional packages.
- **GAS (Google Apps Script)**: Payroll totals go into Google Sheets. No dedicated server or database is needed, and Google handles viewing, sharing, and printing.
- **systemd user services**: No root required, and the setup works on one machine or several. The daily batch is declared as a timer unit.
- **File-based state management (`state/`)**: There is no database. Attendance is stored as JSON logs, and `cp` is all a backup takes.

## Scope

**Focus:**
- Detecting and recording NFC card taps, sending notifications, and calculating payroll
- Operation in small businesses (dozens of employees or fewer)

**Out of Scope:**
- Web UI / mobile app clock-in
- Migration to cloud DB (PostgreSQL, etc.)
- Attendance approval workflows and shift management

The guarantees this system makes, and the tests that enforce them, are listed in [Guarantees](docs/guarantees.md), which is generated from the `Guarantee:` comments right before the tests.

## Requirements

### Hardware

- Sony RC-S300/P (PaSoRi) or any PC/SC-compatible NFC reader
- Raspberry Pi 2 / any Linux PC (Ubuntu 22.04+, Debian 11+, Raspberry Pi OS)

### Software

```bash
sudo apt update
sudo apt install -y pcscd libccid opensc
python3 --version  # 3.11 or later
```

No pip dependencies. All Python code runs on the standard library only.

## Setup

Install in this order. For the details of each step, see the **[Setup guide](./docs/setup.md)**.

1. **Clone and PCSC**: Clone the repository, start `pcscd`, and check that it recognizes the NFC reader.
2. **Secrets**: Fill in the `.env` files (Discord / GAS) under `config/attendance/` with actual values.
3. **Card and employee registration**: Map card UIDs to employee IDs in `uid_map.json`, and set each name and hourly wage in `config/employees/<emp>.env`.
4. **systemd deploy**: Run the 3 services (reader / discord / payroll.timer) as persistent user services.
5. **GAS deploy**: Publish `gas/nfc_reader/` as a web app and set its URL in `gas.env`.

## Services

| Service | Role | Run on |
|---------|------|--------|
| `attendance-reader` | Reads NFC UIDs and writes event logs | Machine with NFC reader |
| `attendance-discord` | Tails event log and posts to Discord | Notification display PC |
| `attendance-payroll.timer` | Daily payroll calculation and GAS sync | Machine with access to shared filesystem |

In a single-machine setup, all three services can run on the same device.

## Adding an employee

1. Monitor logs with `sudo journalctl -fu attendance-reader.service` and tap the new card
2. Note the `uid` value in the JSON line containing `"emp":"unknown"`
3. Add the UID and new employee ID to `config/attendance/uid_map.json`
4. Create `config/employees/<emp_id>.env` with name, hourly wage, and rounding unit
5. `sudo systemctl restart attendance-reader.service` (uid_map is loaded at startup, so a restart is required)

To change an hourly wage, edit `emp.env`. No restart is needed because each payroll calculation reads the value again.

## Anomaly flags

Records output by `attendance_payroll.py` may include the following flags:

| Flag | Meaning |
|------|---------|
| `missing_out` | Session ended without OUT (timeout, error, etc.) |
| `orphan_out` | OUT detected without a matching IN |
| `double_in` | IN detected again without a preceding OUT |
| `cross_day` | IN and OUT span two calendar days |
| `timeout_15h` | Session auto-closed after exceeding 15 hours |
| `day_rollover` | Auto-closed at midnight rollover |
| `missing_hourly_yen` | Hourly wage not found for the employee |

## Development and testing

```bash
pip install pytest
pytest
```

Tests cover the 3 modules in `lib/` (state machine, payroll calculation, store) and use only the standard library. CI runs them on Python 3.11 and 3.12 for every push and pull request.

## How this was built

Development follows an issue-driven workflow that separates design (interactive AI), implementation (autonomous AI), and verification (human merge). An AI agent implements each change starting from an issue file, and configuration, not convention, blocks dangerous operations. The workflow lives in [sdlc-kit](https://github.com/yktsnet/sdlc-kit), and the hooks and settings that stop dangerous operations are in [dotfiles-public](https://github.com/yktsnet/dotfiles-public). This repository's issues and PRs show the process.
