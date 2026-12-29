[🇬🇧 English](README.md) | [🇯🇵 日本語](README.ja.md)

# nfc-attendance-kit

[![CI](https://github.com/yktsnet/nfc-attendance-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/yktsnet/nfc-attendance-kit/actions/workflows/ci.yml)

An attendance system where staff just tap an NFC card. It records when they arrive and leave, and puts the totals for payroll into Google Sheets automatically. It runs on a Raspberry Pi 2 and an off-the-shelf card reader.

## Why

At a property management company, the accounts showed that labor made up 60% of costs. Yet the hours behind that figure were self-reported on paper, and nobody could check whether they were right. Deciding what to do about labor costs first required accurate records.

A new way of recording collects nothing if the staff do not use it, and these were people who were not even used to adding a line break in Excel. So clocking in takes a card tap and nothing else, and managers still read the totals in the spreadsheet they already know.

| | Before | After |
|---|---|---|
| Recording attendance | Self-reported on paper | A card tap. It took hold on day one with no instructions |
| Payroll totals | A manager tallied by hand and wrote out the calculation | Totals appear in the spreadsheet. Managers spend about 5 hours less a month |
| Reported vs. actual hours | A discrepancy of about 30,000–40,000 yen a month | Every tap is on record, which has curbed the discrepancy |

The full story is in [this article on Zenn](https://zenn.dev/yktsnet/articles/202604-nfc-attendance-raspberry-pi-2) (in Japanese).

## How it works

```mermaid
flowchart TD
    Staff(["👤 Staff"]) ==>|tap a card| Reader["attendance-reader"]
    Reader -->|record first| Log[("📄 Attendance log<br/>JSONL")]
    Log --> Discord["attendance-discord"]
    Log --> Payroll["attendance-payroll"]
    Discord -.->|Webhook| Screen["💬 Discord<br/>shown on an old laptop"]
    Payroll -.->|HTTPS| GAS["Google Apps Script"]
    GAS --> Sheet[("📊 Google Sheets")]
    Sheet --> Manager(["👤 Manager"])
```

The thick line is what a person does, and dotted lines are requests to external services. The card tap is the only manual step. Three systemd services do the rest.

| Service | Role | Runs on |
|---|---|---|
| `attendance-reader` | Reads the card's UID, decides whether it is an arrival or a departure, and records it | The machine with the reader |
| `attendance-discord` | Follows the log and posts each result to Discord | A machine that can read the log file |
| `attendance-payroll` | Calculates hours and pay once a day and sends them to the spreadsheet | A machine that can read the log file |

On a single machine, run all three there.

## Setup

You need:

- A Linux machine (a Raspberry Pi 2 is enough) with Python 3.11 or later
- A PC/SC NFC reader (tested with the Sony RC-S300) and one NFC card per person
- A Google account and a Discord webhook URL

[docs/setup.md](docs/setup.md) has the installation steps. [docs/operations.md](docs/operations.md) covers the work after that: adding an employee, changing a wage, reading anomaly flags and correcting a record.

## Tech Stack

| Part | Technology | Reason |
|---|---|---|
| Recording and calculation | Python (standard library only) | No `pip install`; it runs on the Python that ships with Raspberry Pi OS |
| Reader control | PC/SC (`pcscd`, `opensc-tool`) | Not tied to one reader model |
| Storage | JSONL files | No database, and copying the files is the whole backup |
| Services and schedule | systemd user services and a timer | No root required, and the same setup works on one machine or several |
| Showing the totals | Google Apps Script and Google Sheets | No server to run; Google handles viewing, sharing and printing |
| Showing each tap | Discord Webhook | One URL to configure, and no screen to build |

## Design Decisions

- **Tapping is the only action**: no phone app, no web form, no buttons
- **Arrival or departure is decided from the previous state**: nobody has to choose, and the system recognizes double taps and missed clock-outs
- **Gaps are not filled with guesses**: a missed clock-out is flagged, and guessed values never reach payroll
- **Record first, send later**: a network outage does not lose a tap
- **No admin screen**: a spreadsheet and Discord are enough

[docs/design-decisions.md](docs/design-decisions.md) gives the reasons and lists what this setup cannot do.

## Scope

It is meant for workplaces of up to a few dozen people where each person arrives once and leaves once a day. It does not suit a workplace that:

- needs strict identity checks (nothing stops people from lending a card)
- has night shifts that cross midnight, or wants breaks away from work recorded by tapping
- wants approval steps or shift planning in the same system

## Development

```bash
pip install pytest
pytest
```

The tests cover how taps are judged, how records are stored, and how pay is calculated. They need neither a reader nor any external service.

Behavior that must not break is approved by a person first, then written as a `Guarantee:` comment right before its test. [docs/guarantees.md](docs/guarantees.md) lists them all. Development follows [sdlc-kit](https://github.com/yktsnet/sdlc-kit).

## License

MIT
