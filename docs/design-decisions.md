[🇬🇧 English](design-decisions.md) | [🇯🇵 日本語](design-decisions.ja.md)

# Design Decisions

Why clocking in is just a card tap, and what that rules out. For the reason behind each technology, see [Tech Stack in the README](../README.md#tech-stack).

## Tapping is the only action

The purpose is to make reported hours checkable. If tapping is a nuisance, people stop doing it, and there is no record left to check against. Removing steps is what keeps the records coming in.

| Option | Why it was rejected |
|---|---|
| Phone app | Too many steps before the first clock-in: install, log in, allow notifications |
| Web form | Again, a screen to open before clocking in |
| Buttons for arrival and departure | One more thing to press |

The cards are plain ones at about 100 yen each, and they fit in a wallet.

## Arrival or departure is decided from the previous state

With no buttons, a tap after an arrival is a departure, and a tap after a departure is an arrival. These rules catch the mistakes that happen in practice.

| What happens | How it is handled | Why |
|---|---|---|
| Someone leaves the card on the reader, or taps again because they are not sure it worked | Taps within 5 minutes are ignored | A few seconds would not catch them all |
| Someone forgets to clock out | More than 15 hours after arrival, an `ERROR` is recorded and the session is closed | Based on the longest shift that could realistically happen |
| Someone forgets to clock out and the date changes | At midnight an `ERROR` is recorded and the session is closed | Otherwise the first tap of the next day would count as a departure and shift every record after it |
| An unregistered card is tapped | It is recorded as `unknown` and left out of payroll | The UID in the log can be copied straight into the card registration |

The rules live in `apply_rules` and `sweep_errors` in `lib/attendance_rules.py`, apart from the code that reads the card. When a tap looks wrong, you can tell whether the reader failed or the rule did.

## Gaps are not filled with guesses

The system could fill in a missing clock-out with something like "probably 18:00". Payroll would then mix real records with guesses, with no way to tell them apart. So a day with an anomaly keeps a flag, and that session's hours are left out of the total. Each `ERROR` is also posted to Discord, so a manager can notice it without opening the totals.

## Record first, send later

The network in a small office is not always stable. `attendance-reader` only writes taps to a file on the machine, and separate services read that file and send the data.

- **Google Sheets**: the whole current month is recalculated and sent every day, so the next day's run makes up for a failed one
- **Discord**: each post is tried up to 3 times, 1 second apart, then dropped. The attendance log is not affected

## No admin screen

Managers also stop using a tool when they have to learn a new screen. The totals go into the spreadsheet they already know, and adding an employee needs no edits there.

An old laptop that was already in the office shows Discord full screen. The name and time appear right after a tap, along with the hours worked that day when someone leaves.

## What this setup cannot do

- **Identity checks**: anyone holding the card can clock in for someone else. That has to be handled by how the workplace runs
- **More than one arrival a day**: taps after a departure are ignored until the next day, so time away in the middle of the day is not recorded
- **Shifts that cross midnight**: sessions are closed when the date changes, so hours for night shifts are not calculated
- **More than a few dozen people**: Google Apps Script limits run time and the number of requests
- **Corrections in the spreadsheet**: every sync rewrites the sheets, so values corrected there do not last. [operations.md](operations.md#correcting-an-attendance-record) explains how to correct a record
- **Checking who is sending**: the Google Apps Script side does not check the sender. Anyone who knows the URL can write records, and can also delete them
