[🇬🇧 English](operations.md) | [🇯🇵 日本語](operations.ja.md)

# Operations

What the person running the system does after it is installed. For the first installation, see [setup.md](setup.md). Run the commands in `~/nfc`.

## Adding an employee

1. Follow the log and tap the new card

   ```bash
   journalctl --user -u attendance-reader -f
   ```

2. Note the `uid` in the line that contains `"emp":"unknown"`
3. Add the UID and a new employee ID to `config/attendance/uid_map.json`
4. Create `config/employees/<employee ID>.env` with the name, hourly wage and rounding unit
5. Restart the service, because `uid_map.json` is read only at startup

   ```bash
   systemctl --user restart attendance-reader
   ```

## Changing an hourly wage

Edit `HOURLY_YEN` in `config/employees/<employee ID>.env`. Every calculation reads the file again, so no restart is needed.

The daily run recalculates the current month from its first day. If you change a wage mid-month, the new wage also applies to the earlier days of that month. On the 1st and 2nd, the previous month is recalculated too.

## Checking anomaly flags

The `flags` column in the spreadsheet can contain these values.

| Flag | Meaning |
|---|---|
| `missing_out` | An arrival has no matching departure. The hours of this session are not in the total |
| `orphan_out` | A departure has no matching arrival |
| `double_in` | Another arrival was recorded without a departure in between |
| `cross_day` | The arrival and departure are on different dates |
| `negative_duration` | The departure is earlier than the arrival. The hours of this session are not in the total |
| `error:timeout_15h` | Closed automatically, more than 15 hours after arrival |
| `error:day_rollover` | Closed automatically because the date changed with no departure |
| `missing_hourly_yen` | No hourly wage is set for the employee, so pay is 0 yen |

## Correcting an attendance record

Every sync rewrites the spreadsheet, so correct the original record. It is in `state/attendance/events/<YYYY-MM>.jsonl`, one line per tap.

For a day with a missed clock-out, add a line with `act` set to `OUT`. Match `emp` and the date to that day's `IN` line.

```json
{"id":"manual-1","ts":"2026-01-10T18:00:00+09:00","uid":"0123456789ABCD","emp":"emp01","act":"OUT"}
```

The next calculation includes the hours of this session. The `error:` flag showing that it was closed automatically stays. To apply the correction right away, run the calculation by hand.

```bash
systemctl --user start attendance-payroll
```

Only months that are still being calculated can be corrected: the current month, and the previous month on the 1st and 2nd.
