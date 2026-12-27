import logging
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from lib.attendance_store import (
    _iter_jsonl,
    append_event,
    append_jsonl,
    iter_events_month,
    iter_payroll_month,
    month_events_path,
    month_payroll_path,
)

JST = ZoneInfo("Asia/Tokyo")


def dt(y, mo, d) -> datetime:
    return datetime(y, mo, d, 9, 0, tzinfo=JST)


# ---------------------------------------------------------------------------
# append_jsonl
# ---------------------------------------------------------------------------


class TestAppendJsonl:
    # Guarantee: append_jsonl creates the parent directory if it does not exist.
    # Guarantee: append_jsonl creates the destination file if it does not exist.
    def test_creates_file_and_parent_dirs(self, tmp_path):
        p = tmp_path / "a" / "b" / "test.jsonl"
        assert not p.parent.exists()
        append_jsonl(p, {"key": "value"})
        assert p.exists()

    # Guarantee: Content written with append_jsonl can be read back from the same file.
    def test_written_line_is_readable(self, tmp_path):
        p = tmp_path / "test.jsonl"
        append_jsonl(p, {"key": "value"})
        results = list(_iter_jsonl(p))
        assert results == [{"key": "value"}]

    # Guarantee: Multiple appends with append_jsonl all remain in the order they were appended.
    def test_multiple_appends(self, tmp_path):
        p = tmp_path / "test.jsonl"
        append_jsonl(p, {"n": 1})
        append_jsonl(p, {"n": 2})
        results = list(_iter_jsonl(p))
        assert len(results) == 2
        assert results[0]["n"] == 1
        assert results[1]["n"] == 2


# ---------------------------------------------------------------------------
# _iter_jsonl
# ---------------------------------------------------------------------------


class TestIterJsonl:
    def test_nonexistent_file_returns_empty(self, tmp_path):
        p = tmp_path / "nonexistent.jsonl"
        assert list(_iter_jsonl(p)) == []

    def test_empty_file_returns_empty(self, tmp_path):
        p = tmp_path / "empty.jsonl"
        p.write_text("")
        assert list(_iter_jsonl(p)) == []

    def test_blank_lines_skipped(self, tmp_path):
        p = tmp_path / "test.jsonl"
        p.write_text('{"n":1}\n\n{"n":2}\n')
        results = list(_iter_jsonl(p))
        assert len(results) == 2

    def test_malformed_line_skipped_with_warning(self, tmp_path, caplog):
        p = tmp_path / "test.jsonl"
        p.write_text('{"valid":1}\nnot json\n{"valid":2}\n')
        with caplog.at_level(logging.WARNING, logger="lib.attendance_store"):
            results = list(_iter_jsonl(p))
        assert len(results) == 2
        assert any("malformed" in r.message for r in caplog.records)

    def test_non_dict_lines_skipped(self, tmp_path):
        p = tmp_path / "test.jsonl"
        p.write_text('{"ok":1}\n[1,2,3]\n{"ok":2}\n')
        results = list(_iter_jsonl(p))
        assert len(results) == 2


# ---------------------------------------------------------------------------
# path functions have no side effects
# ---------------------------------------------------------------------------


class TestPathFunctionsNoSideEffects:
    # Guarantee: month_events_path does not create the parent directory.
    def test_month_events_path_no_mkdir(self, tmp_path):
        p = month_events_path(tmp_path, dt(2026, 1, 10))
        assert not p.parent.exists()

    # Guarantee: month_payroll_path does not create the parent directory.
    def test_month_payroll_path_no_mkdir(self, tmp_path):
        p = month_payroll_path(tmp_path, "2026-01")
        assert not p.parent.exists()

    # Guarantee: month_events_path returns state/attendance/events/{YYYY-MM}.jsonl.
    def test_month_events_path_correct_location(self, tmp_path):
        p = month_events_path(tmp_path, dt(2026, 1, 10))
        assert p == tmp_path / "state" / "attendance" / "events" / "2026-01.jsonl"

    # Guarantee: month_payroll_path returns state/attendance/payroll/{YYYY-MM}.jsonl.
    def test_month_payroll_path_correct_location(self, tmp_path):
        p = month_payroll_path(tmp_path, "2026-03")
        assert p == tmp_path / "state" / "attendance" / "payroll" / "2026-03.jsonl"


# ---------------------------------------------------------------------------
# Integration of append_event / iter_events_month
# ---------------------------------------------------------------------------


class TestAppendEventRoundtrip:
    # Guarantee: iter_events_month reads back an event saved with append_event with emp and act preserved.
    def test_append_and_iter_events(self, tmp_path):
        event_dt = dt(2026, 1, 10)
        ev = {
            "id": "abc123",
            "ts": event_dt,
            "uid": "AABBCCDD",
            "emp": "emp01",
            "act": "IN",
        }
        p = month_events_path(tmp_path, event_dt)
        append_event(p, ev)

        events = list(iter_events_month(tmp_path, "2026-01"))
        assert len(events) == 1
        assert events[0]["emp"] == "emp01"
        assert events[0]["act"] == "IN"
        # ts is converted to an ISO string when saved
        assert isinstance(events[0]["ts"], str)
        assert "2026-01-10" in events[0]["ts"]

    # Guarantee: append_event saves a datetime ts as a JST ISO string (for example: 2026-01-10T09:00:00+09:00).
    def test_datetime_ts_serialized_to_iso(self, tmp_path):
        event_dt = datetime(2026, 1, 10, 9, 0, tzinfo=JST)
        ev = {"id": "x", "ts": event_dt, "uid": "U", "emp": "e", "act": "IN"}
        p = month_events_path(tmp_path, event_dt)
        append_event(p, ev)

        events = list(iter_events_month(tmp_path, "2026-01"))
        assert events[0]["ts"] == "2026-01-10T09:00:00+09:00"

    # Guarantee: iter_events_month returns empty for a month that has no file.
    def test_iter_nonexistent_month_returns_empty(self, tmp_path):
        events = list(iter_events_month(tmp_path, "2099-12"))
        assert events == []


# ---------------------------------------------------------------------------
# Round trip of iter_payroll_month
# ---------------------------------------------------------------------------


class TestIterPayrollMonth:
    # Guarantee: iter_payroll_month reads back an object written with append_jsonl as is.
    def test_append_and_iter_payroll(self, tmp_path):
        p = month_payroll_path(tmp_path, "2026-01")
        append_jsonl(p, {"id": "r1", "emp": "emp01", "yen": 1200})

        records = list(iter_payroll_month(tmp_path, "2026-01"))
        assert records == [{"id": "r1", "emp": "emp01", "yen": 1200}]

    # Guarantee: iter_payroll_month returns empty for a month that has no file.
    def test_iter_nonexistent_payroll_month_returns_empty(self, tmp_path):
        records = list(iter_payroll_month(tmp_path, "2099-12"))
        assert records == []


# ---------------------------------------------------------------------------
# Skipping invalid lines through iter_events_month (public function)
# ---------------------------------------------------------------------------


class TestIterEventsMonthRobustness:
    # Guarantee: iter_events_month skips blank lines.
    # Guarantee: iter_events_month skips lines that are invalid as JSON.
    # Guarantee: iter_events_month skips lines that are not a dict.
    # Guarantee: iter_events_month returns the valid lines before and after a skipped line in order.
    # Guarantee: iter_events_month logs a warning for a line that is invalid as JSON.
    def test_malformed_and_blank_lines_skipped_via_public_iterator(
        self, tmp_path, caplog
    ):
        p = month_events_path(tmp_path, dt(2026, 1, 10))
        p.parent.mkdir(parents=True)
        p.write_text('{"emp":"emp01"}\n\nnot json\n[1,2,3]\n{"emp":"emp02"}\n')

        with caplog.at_level(logging.WARNING, logger="lib.attendance_store"):
            events = list(iter_events_month(tmp_path, "2026-01"))

        assert len(events) == 2
        assert events[0]["emp"] == "emp01"
        assert events[1]["emp"] == "emp02"
        assert any("malformed" in r.message for r in caplog.records)


class TestAppendJsonlViaPublicIterator:
    # Guarantee: iter_payroll_month returns the lines appended with append_jsonl in the order they were appended.
    def test_appended_lines_read_back_in_order_via_public_iterator(self, tmp_path):
        p = month_payroll_path(tmp_path, "2026-01")
        append_jsonl(p, {"n": 1})
        append_jsonl(p, {"n": 2})
        assert list(iter_payroll_month(tmp_path, "2026-01")) == [{"n": 1}, {"n": 2}]
