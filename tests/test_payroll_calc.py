from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from lib.payroll_calc import build_daily_payroll_records
from lib.time_jst import iso_jst

JST = ZoneInfo("Asia/Tokyo")


def ts(y, mo, d, h, m) -> datetime:
    return datetime(y, mo, d, h, m, tzinfo=JST)


def ev(dt: datetime, emp: str, act: str, code: str = "") -> dict:
    e = {"ts": iso_jst(dt), "emp": emp, "act": act}
    if code:
        e["code"] = code
    return e


@pytest.fixture
def repo(tmp_path):
    emp_dir = tmp_path / "config" / "employees"
    emp_dir.mkdir(parents=True)
    (emp_dir / "emp01.env").write_text(
        "NAME=Test\nHOURLY_YEN=1200\nROUND_UNIT_MINUTES=5\n"
    )
    return tmp_path


# ---------------------------------------------------------------------------
# Normal cases
# ---------------------------------------------------------------------------


class TestNormalFlow:
    # Guarantee: build_daily_payroll_records puts the number of minutes between IN and OUT in min_raw.
    # Guarantee: build_daily_payroll_records puts in yen the amount at the hourly rate obtained by multiplying min by HOURLY_YEN.
    def test_in_out_60min(self, repo):
        events = [
            ev(ts(2026, 1, 10, 9, 0), "emp01", "IN"),
            ev(ts(2026, 1, 10, 10, 0), "emp01", "OUT"),
        ]
        recs, summary = build_daily_payroll_records(repo, events)
        assert len(recs) == 1
        r = recs[0]
        assert r["min_raw"] == 60
        assert r["min"] == 60
        assert r["yen"] == 1200
        assert r["flags"] == []

    # Guarantee: build_daily_payroll_records puts the number of minutes between IN and OUT in min_raw.
    # Guarantee: build_daily_payroll_records puts in yen the amount at the hourly rate obtained by multiplying min by HOURLY_YEN.
    def test_in_out_90min(self, repo):
        events = [
            ev(ts(2026, 1, 10, 9, 0), "emp01", "IN"),
            ev(ts(2026, 1, 10, 10, 30), "emp01", "OUT"),
        ]
        recs, _ = build_daily_payroll_records(repo, events)
        r = recs[0]
        assert r["min_raw"] == 90
        assert r["yen"] == 1800

    # Guarantee: build_daily_payroll_records puts in min the value of min_raw rounded down to units of ROUND_UNIT_MINUTES.
    def test_rounding_truncates_down(self, repo):
        # 67 minutes -> ROUND_UNIT=5 -> 65 minutes
        events = [
            ev(ts(2026, 1, 10, 9, 0), "emp01", "IN"),
            ev(ts(2026, 1, 10, 10, 7), "emp01", "OUT"),
        ]
        recs, _ = build_daily_payroll_records(repo, events)
        assert recs[0]["min_raw"] == 67
        assert recs[0]["min"] == 65

    # Guarantee: build_daily_payroll_records returns one record for each pair of date and employee that has at least 1 minute of work or a flag.
    # Guarantee: summary["days_emps"] is the number of pairs of date and employee that have an IN-OUT pair or a flag, including pairs under 1 minute that get no record.
    def test_multiple_days(self, repo):
        events = [
            ev(ts(2026, 1, 10, 9, 0), "emp01", "IN"),
            ev(ts(2026, 1, 10, 10, 0), "emp01", "OUT"),
            ev(ts(2026, 1, 11, 9, 0), "emp01", "IN"),
            ev(ts(2026, 1, 11, 11, 0), "emp01", "OUT"),
        ]
        recs, summary = build_daily_payroll_records(repo, events)
        assert len(recs) == 2
        assert summary["days_emps"] == 2

    # Guarantee: summary["events"] is the total number of input events, including those whose ts cannot be parsed.
    # Guarantee: summary["events_unknown_emp"] is the number of events whose emp is "unknown".
    def test_summary_counts(self, repo):
        events = [
            ev(ts(2026, 1, 10, 9, 0), "emp01", "IN"),
            ev(ts(2026, 1, 10, 10, 0), "emp01", "OUT"),
            {"ts": "", "emp": "unknown", "act": "IN"},
        ]
        _, summary = build_daily_payroll_records(repo, events)
        assert summary["events"] == 3
        assert summary["events_unknown_emp"] == 1


# ---------------------------------------------------------------------------
# Rounding and hourly rate settings
# ---------------------------------------------------------------------------


class TestRoundingAndHourly:
    # Guarantee: build_daily_payroll_records returns an empty list if there are no events.
    def test_zero_min_no_record(self, repo):
        # No events -> no records
        recs, _ = build_daily_payroll_records(repo, [])
        assert recs == []

    # Guarantee: build_daily_payroll_records sets missing_hourly_yen if the employee's settings file does not exist.
    # Guarantee: build_daily_payroll_records sets yen to 0 if the employee's settings file does not exist.
    def test_missing_hourly_yen_flag(self, tmp_path):
        # The env file of emp99 does not exist
        events = [
            ev(ts(2026, 1, 10, 9, 0), "emp99", "IN"),
            ev(ts(2026, 1, 10, 10, 0), "emp99", "OUT"),
        ]
        recs, _ = build_daily_payroll_records(tmp_path, events)
        assert "missing_hourly_yen" in recs[0]["flags"]
        assert recs[0]["yen"] == 0

    # Guarantee: build_daily_payroll_records rounds in units of 5 minutes if ROUND_UNIT_MINUTES is 0.
    def test_round_unit_zero_defaults_to_5(self, tmp_path):
        emp_dir = tmp_path / "config" / "employees"
        emp_dir.mkdir(parents=True)
        (emp_dir / "emp02.env").write_text(
            "NAME=Test2\nHOURLY_YEN=1200\nROUND_UNIT_MINUTES=0\n"
        )
        events = [
            ev(ts(2026, 1, 10, 9, 0), "emp02", "IN"),
            ev(ts(2026, 1, 10, 9, 7), "emp02", "OUT"),
        ]
        recs, _ = build_daily_payroll_records(tmp_path, events)
        # ROUND_UNIT=0 -> corrected to 5 -> 7 minutes -> 5 minutes
        assert recs[0]["min"] == 5


# ---------------------------------------------------------------------------
# Anomaly detection flags
# ---------------------------------------------------------------------------


class TestAnomalyFlags:
    # Guarantee: build_daily_payroll_records sets orphan_out on the date of an OUT that has no matching IN.
    # Guarantee: build_daily_payroll_records does not count an OUT that has no matching IN toward the minutes or yen of its date.
    def test_orphan_out(self, repo):
        events = [ev(ts(2026, 1, 10, 10, 0), "emp01", "OUT")]
        recs, _ = build_daily_payroll_records(repo, events)
        assert len(recs) == 1
        assert "orphan_out" in recs[0]["flags"]
        assert recs[0]["yen"] == 0

    # Guarantee: build_daily_payroll_records sets missing_out on the date of an IN whose events ended without an OUT.
    def test_missing_out_from_end_of_events(self, repo):
        # When it ends with only IN and no OUT
        events = [ev(ts(2026, 1, 10, 9, 0), "emp01", "IN")]
        recs, _ = build_daily_payroll_records(repo, events)
        assert "missing_out" in recs[0]["flags"]

    # Guarantee: build_daily_payroll_records sets missing_out on the date of the IN when an ERROR comes after the IN.
    def test_missing_out_from_error_event(self, repo):
        # When ERROR comes, open_in is cleared and missing_out is recorded
        events = [
            ev(ts(2026, 1, 10, 9, 0), "emp01", "IN"),
            ev(ts(2026, 1, 11, 1, 0), "emp01", "ERROR", "day_rollover"),
        ]
        recs, _ = build_daily_payroll_records(repo, events)
        jan10 = next(r for r in recs if r["date"] == "2026-01-10")
        assert "missing_out" in jan10["flags"]

    # Guarantee: build_daily_payroll_records sets error:<code> on the date of an ERROR event.
    def test_error_flag_recorded(self, repo):
        events = [
            ev(ts(2026, 1, 10, 9, 0), "emp01", "IN"),
            ev(ts(2026, 1, 10, 10, 0), "emp01", "ERROR", "timeout_15h"),
        ]
        recs, _ = build_daily_payroll_records(repo, events)
        jan10 = next(r for r in recs if r["date"] == "2026-01-10")
        assert "error:timeout_15h" in jan10["flags"]

    # Guarantee: build_daily_payroll_records sets double_in on the date of an IN that follows an unclosed IN.
    def test_double_in_sets_double_in_flag_on_second_day(self, repo):
        events = [
            ev(ts(2026, 1, 10, 9, 0), "emp01", "IN"),
            ev(ts(2026, 1, 11, 9, 0), "emp01", "IN"),  # double_in
        ]
        recs, _ = build_daily_payroll_records(repo, events)
        jan11 = next(r for r in recs if r["date"] == "2026-01-11")
        assert "double_in" in jan11["flags"]

    # Guarantee: build_daily_payroll_records sets missing_out on the date of the previous IN when a second IN comes.
    def test_double_in_sets_missing_out_on_first_day(self, repo):
        # Verifies a bug fix: on double_in, missing_out is set under the previous day's d0 key
        events = [
            ev(ts(2026, 1, 10, 9, 0), "emp01", "IN"),
            ev(ts(2026, 1, 11, 9, 0), "emp01", "IN"),  # double_in
        ]
        recs, _ = build_daily_payroll_records(repo, events)
        jan10 = next(r for r in recs if r["date"] == "2026-01-10")
        assert "missing_out" in jan10["flags"]

    # Guarantee: build_daily_payroll_records sets double_in on the date of an IN that follows an unclosed IN.
    # Guarantee: build_daily_payroll_records sets missing_out on the date of the previous IN when a second IN comes.
    def test_double_in_same_day(self, repo):
        # When IN comes twice on the same day
        events = [
            ev(ts(2026, 1, 10, 9, 0), "emp01", "IN"),
            ev(ts(2026, 1, 10, 10, 0), "emp01", "IN"),
        ]
        recs, _ = build_daily_payroll_records(repo, events)
        jan10 = next(r for r in recs if r["date"] == "2026-01-10")
        assert "double_in" in jan10["flags"]
        assert "missing_out" in jan10["flags"]

    # Guarantee: build_daily_payroll_records puts the minutes of work that crosses days in the record of the date of the IN side.
    # Guarantee: build_daily_payroll_records sets cross_day on the date of the IN side when the dates of IN and OUT differ.
    def test_cross_day_flag(self, repo):
        # IN on the previous day, OUT on the next day
        events = [
            ev(ts(2026, 1, 10, 23, 0), "emp01", "IN"),
            ev(ts(2026, 1, 11, 1, 0), "emp01", "OUT"),
        ]
        recs, _ = build_daily_payroll_records(repo, events)
        jan10 = next(r for r in recs if r["date"] == "2026-01-10")
        assert "cross_day" in jan10["flags"]
        # Working time is added to the date of the IN side (jan10)
        assert jan10["min_raw"] == 120


# ---------------------------------------------------------------------------
# Exclusion of unknown emp
# ---------------------------------------------------------------------------


class TestUnknownEmp:
    # Guarantee: build_daily_payroll_records does not create records from events whose emp is "unknown".
    # Guarantee: summary["events_unknown_emp"] is the number of events whose emp is "unknown".
    def test_unknown_emp_excluded_from_records(self, repo):
        events = [
            ev(ts(2026, 1, 10, 9, 0), "unknown", "IN"),
            ev(ts(2026, 1, 10, 10, 0), "unknown", "OUT"),
        ]
        recs, summary = build_daily_payroll_records(repo, events)
        assert recs == []
        assert summary["events_unknown_emp"] == 2


# ---------------------------------------------------------------------------
# Uniqueness of record_id
# ---------------------------------------------------------------------------


class TestMalformedTimestamp:
    # Guarantee: build_daily_payroll_records does not use events whose ts cannot be parsed in calculating records.
    # Guarantee: summary["events"] is the total number of input events, including those whose ts cannot be parsed.
    def test_unparseable_ts_excluded(self, repo):
        events = [
            {"ts": "not-a-timestamp", "emp": "emp01", "act": "IN"},
            ev(ts(2026, 1, 10, 9, 0), "emp01", "IN"),
            ev(ts(2026, 1, 10, 10, 0), "emp01", "OUT"),
        ]
        recs, summary = build_daily_payroll_records(repo, events)
        assert len(recs) == 1
        assert recs[0]["min_raw"] == 60
        assert summary["events"] == 3


class TestRecordId:
    # Guarantee: A record's id has the same value for the same pair of date and employee.
    def test_same_date_emp_gives_same_id(self, repo):
        events = [
            ev(ts(2026, 1, 10, 9, 0), "emp01", "IN"),
            ev(ts(2026, 1, 10, 10, 0), "emp01", "OUT"),
        ]
        recs1, _ = build_daily_payroll_records(repo, events)
        recs2, _ = build_daily_payroll_records(repo, events)
        assert recs1[0]["id"] == recs2[0]["id"]

    # Guarantee: A record's id has a different value if the date differs.
    def test_different_date_gives_different_id(self, repo):
        events1 = [
            ev(ts(2026, 1, 10, 9, 0), "emp01", "IN"),
            ev(ts(2026, 1, 10, 10, 0), "emp01", "OUT"),
        ]
        events2 = [
            ev(ts(2026, 1, 11, 9, 0), "emp01", "IN"),
            ev(ts(2026, 1, 11, 10, 0), "emp01", "OUT"),
        ]
        recs1, _ = build_daily_payroll_records(repo, events1)
        recs2, _ = build_daily_payroll_records(repo, events2)
        assert recs1[0]["id"] != recs2[0]["id"]


class TestLedgerGaps:
    def _repo(self, tmp_path, env_text):
        emp_dir = tmp_path / "config" / "employees"
        emp_dir.mkdir(parents=True)
        (emp_dir / "emp03.env").write_text(env_text)
        return tmp_path

    # Guarantee: build_daily_payroll_records sets missing_hourly_yen if HOURLY_YEN is 0 or less.
    # Guarantee: build_daily_payroll_records sets yen to 0 if HOURLY_YEN is 0 or less.
    def test_zero_hourly_yen_sets_missing_hourly_yen(self, tmp_path):
        root = self._repo(tmp_path, "NAME=T\nHOURLY_YEN=0\nROUND_UNIT_MINUTES=5\n")
        events = [
            ev(ts(2026, 1, 10, 9, 0), "emp03", "IN"),
            ev(ts(2026, 1, 10, 10, 0), "emp03", "OUT"),
        ]
        recs, _ = build_daily_payroll_records(root, events)
        assert "missing_hourly_yen" in recs[0]["flags"]
        assert recs[0]["yen"] == 0

    # Guarantee: build_daily_payroll_records sets missing_hourly_yen if HOURLY_YEN is 0 or less.
    # Guarantee: build_daily_payroll_records sets yen to 0 if HOURLY_YEN is 0 or less.
    def test_negative_hourly_yen_does_not_pay_negative(self, tmp_path):
        root = self._repo(tmp_path, "NAME=T\nHOURLY_YEN=-600\nROUND_UNIT_MINUTES=5\n")
        events = [
            ev(ts(2026, 1, 10, 9, 0), "emp03", "IN"),
            ev(ts(2026, 1, 10, 10, 0), "emp03", "OUT"),
        ]
        recs, _ = build_daily_payroll_records(root, events)
        assert "missing_hourly_yen" in recs[0]["flags"]
        assert recs[0]["yen"] == 0

    # Guarantee: build_daily_payroll_records rounds in units of 5 minutes if ROUND_UNIT_MINUTES is negative.
    def test_negative_round_unit_defaults_to_5(self, tmp_path):
        root = self._repo(tmp_path, "NAME=T\nHOURLY_YEN=1200\nROUND_UNIT_MINUTES=-3\n")
        events = [
            ev(ts(2026, 1, 10, 9, 0), "emp03", "IN"),
            ev(ts(2026, 1, 10, 9, 7), "emp03", "OUT"),
        ]
        recs, _ = build_daily_payroll_records(root, events)
        assert recs[0]["min"] == 5

    # Guarantee: build_daily_payroll_records sets error:error on the date of an ERROR event whose code is empty.
    def test_error_without_code_records_error_error(self, repo):
        events = [ev(ts(2026, 1, 10, 9, 0), "emp01", "ERROR")]
        recs, _ = build_daily_payroll_records(repo, events)
        assert "error:error" in recs[0]["flags"]

    # Guarantee: summary["flags_days"] is the number of records that have a flag.
    def test_summary_flags_days_counts_flagged_records(self, repo):
        events = [
            ev(ts(2026, 1, 10, 9, 0), "emp01", "IN"),
            ev(ts(2026, 1, 10, 10, 0), "emp01", "OUT"),
            ev(ts(2026, 1, 11, 10, 0), "emp01", "OUT"),
            ev(ts(2026, 1, 12, 9, 0), "emp01", "IN"),
        ]
        recs, summary = build_daily_payroll_records(repo, events)
        assert len(recs) == 3
        assert summary["flags_days"] == 2
