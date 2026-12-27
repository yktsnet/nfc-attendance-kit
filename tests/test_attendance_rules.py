from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from lib.attendance_rules import State, apply_rules, sweep_errors

JST = ZoneInfo("Asia/Tokyo")

UID = "AABBCCDD"
UID2 = "11223344"
EMP = "emp01"
EMP2 = "emp02"


def ts(y, mo, d, h, m, s=0) -> datetime:
    return datetime(y, mo, d, h, m, s, tzinfo=JST)


# ---------------------------------------------------------------------------
# debounce
# ---------------------------------------------------------------------------


class TestDebounce:
    # Guarantee: apply_rules returns an empty list for a tap less than 5 minutes after the last tap of the same UID that was not suppressed.
    def test_tap_within_5min_ignored(self):
        st = State.empty()
        apply_rules(st, ts(2026, 1, 10, 9, 0), UID, EMP)
        result = apply_rules(st, ts(2026, 1, 10, 9, 4, 59), UID, EMP)
        assert result == []

    # Guarantee: apply_rules processes a tap exactly 5 minutes after the last tap of the same UID that was not suppressed.
    def test_tap_at_exactly_5min_processed(self):
        st = State.empty()
        apply_rules(st, ts(2026, 1, 10, 9, 0), UID, EMP)
        result = apply_rules(st, ts(2026, 1, 10, 9, 5), UID, EMP)
        assert len(result) == 1
        assert result[0]["act"] == "OUT"

    # Guarantee: apply_rules processes a tap more than 5 minutes after the last tap of the same UID that was not suppressed.
    def test_tap_after_5min_processed(self):
        st = State.empty()
        apply_rules(st, ts(2026, 1, 10, 9, 0), UID, EMP)
        result = apply_rules(st, ts(2026, 1, 10, 9, 6), UID, EMP)
        assert len(result) == 1
        assert result[0]["act"] == "OUT"

    # Guarantee: The 5-minute suppression in apply_rules is independent for each UID and does not block a tap of another UID.
    def test_debounce_is_per_uid(self):
        st = State.empty()
        apply_rules(st, ts(2026, 1, 10, 9, 0), UID, EMP)
        # Another UID is not restricted
        result = apply_rules(st, ts(2026, 1, 10, 9, 1), UID2, EMP2)
        assert len(result) == 1
        assert result[0]["act"] == "IN"


# ---------------------------------------------------------------------------
# basic IN / OUT sequence
# ---------------------------------------------------------------------------


class TestBasicSequence:
    # Guarantee: apply_rules returns, for the first tap of a UID, an IN event that has the passed employee ID in emp.
    def test_first_tap_is_in(self):
        st = State.empty()
        result = apply_rules(st, ts(2026, 1, 10, 9, 0), UID, EMP)
        assert len(result) == 1
        assert result[0]["act"] == "IN"
        assert result[0]["emp"] == EMP

    # Guarantee: apply_rules returns an OUT event for the next tap on the same day of a UID that is already IN.
    def test_second_tap_is_out(self):
        st = State.empty()
        apply_rules(st, ts(2026, 1, 10, 9, 0), UID, EMP)
        result = apply_rules(st, ts(2026, 1, 10, 18, 0), UID, EMP)
        assert result[0]["act"] == "OUT"

    # Guarantee: apply_rules returns an empty list for a tap on the same day after OUT.
    def test_out_then_same_day_tap_ignored(self):
        st = State.empty()
        apply_rules(st, ts(2026, 1, 10, 9, 0), UID, EMP)
        apply_rules(st, ts(2026, 1, 10, 18, 0), UID, EMP)
        result = apply_rules(st, ts(2026, 1, 10, 20, 0), UID, EMP)
        assert result == []

    # Guarantee: apply_rules returns an IN event for a tap on the next day after OUT.
    def test_out_then_next_day_tap_is_in(self):
        st = State.empty()
        apply_rules(st, ts(2026, 1, 10, 9, 0), UID, EMP)
        apply_rules(st, ts(2026, 1, 10, 18, 0), UID, EMP)
        result = apply_rules(st, ts(2026, 1, 11, 9, 0), UID, EMP)
        assert len(result) == 1
        assert result[0]["act"] == "IN"


# ---------------------------------------------------------------------------
# Taps with an unknown emp (such as a card not in uid_map)
# ---------------------------------------------------------------------------


class TestUnknownEmpTap:
    # Guarantee: apply_rules uses, for a tap whose emp is "unknown", the employee ID already recorded for that UID as emp.
    def test_unknown_emp_tap_uses_last_known_emp(self):
        st = State.empty()
        apply_rules(st, ts(2026, 1, 10, 9, 0), UID, EMP)  # IN by known emp
        result = apply_rules(st, ts(2026, 1, 10, 18, 0), UID, "unknown")  # OUT
        assert result[0]["act"] == "OUT"
        assert result[0]["emp"] == EMP

    # Guarantee: apply_rules does not overwrite the employee ID recorded in the state on a tap whose emp is "unknown".
    def test_unknown_emp_tap_does_not_overwrite_stored_emp(self):
        st = State.empty()
        apply_rules(st, ts(2026, 1, 10, 9, 0), UID, EMP)
        apply_rules(st, ts(2026, 1, 10, 18, 0), UID, "unknown")  # OUT, emp unresolved
        result = apply_rules(st, ts(2026, 1, 11, 9, 0), UID, "unknown")  # next IN
        assert result[0]["act"] == "IN"
        assert result[0]["emp"] == EMP


# ---------------------------------------------------------------------------
# day_rollover error
# ---------------------------------------------------------------------------


class TestDayRollover:
    # Guarantee: apply_rules returns an ERROR event with code="day_rollover" and an IN event for a next-day tap of a UID that stayed IN since the previous day.
    def test_in_yesterday_tap_today_emits_error_then_in(self):
        st = State.empty()
        apply_rules(st, ts(2026, 1, 10, 20, 0), UID, EMP)  # IN
        result = apply_rules(st, ts(2026, 1, 11, 9, 0), UID, EMP)

        acts = [e["act"] for e in result]
        assert "ERROR" in acts
        assert "IN" in acts

        err = next(e for e in result if e["act"] == "ERROR")
        assert err["code"] == "day_rollover"
        assert err["emp"] == EMP

    # Guarantee: In the events apply_rules returns for day_rollover, ERROR comes before IN.
    def test_day_rollover_order_error_before_in(self):
        st = State.empty()
        apply_rules(st, ts(2026, 1, 10, 20, 0), UID, EMP)
        result = apply_rules(st, ts(2026, 1, 11, 9, 0), UID, EMP)
        assert result[0]["act"] == "ERROR"
        assert result[1]["act"] == "IN"

    # Guarantee: sweep_errors returns an ERROR event with code="day_rollover" for a UID that is still inside across a day boundary.
    def test_sweep_errors_day_rollover(self):
        st = State.empty()
        apply_rules(st, ts(2026, 1, 10, 23, 0), UID, EMP)  # IN late night
        result = sweep_errors(st, ts(2026, 1, 11, 1, 0))

        assert len(result) == 1
        assert result[0]["act"] == "ERROR"
        assert result[0]["code"] == "day_rollover"

    # Guarantee: The next tap of a UID for which sweep_errors returned day_rollover is IN.
    def test_sweep_errors_after_rollover_uid_is_outside(self):
        st = State.empty()
        apply_rules(st, ts(2026, 1, 10, 23, 0), UID, EMP)
        sweep_errors(st, ts(2026, 1, 11, 1, 0))
        # The next tap should be IN
        result = apply_rules(st, ts(2026, 1, 11, 9, 0), UID, EMP)
        assert result[0]["act"] == "IN"


# ---------------------------------------------------------------------------
# timeout_15h error
# ---------------------------------------------------------------------------


class TestTimeout:
    # Guarantee: apply_rules returns an ERROR event with code="timeout_15h" on a tap on the same day more than 15 hours after IN.
    def test_in_then_16h_later_same_day_emits_timeout(self):
        st = State.empty()
        t0 = ts(2026, 1, 10, 0, 0)
        apply_rules(st, t0, UID, EMP)
        result = apply_rules(st, ts(2026, 1, 10, 16, 0), UID, EMP)

        acts = [e["act"] for e in result]
        assert "ERROR" in acts
        err = next(e for e in result if e["act"] == "ERROR")
        assert err["code"] == "timeout_15h"

    # Guarantee: apply_rules does not return an ERROR event on a tap 14 hours after IN.
    def test_in_then_14h_later_no_timeout(self):
        st = State.empty()
        t0 = ts(2026, 1, 10, 0, 0)
        apply_rules(st, t0, UID, EMP)
        result = apply_rules(st, ts(2026, 1, 10, 14, 0), UID, EMP)
        acts = [e["act"] for e in result]
        assert "ERROR" not in acts

    # Guarantee: sweep_errors returns an ERROR event with code="timeout_15h" for a UID that is still inside on the same day more than 15 hours after IN.
    def test_sweep_errors_timeout(self):
        st = State.empty()
        apply_rules(st, ts(2026, 1, 10, 0, 0), UID, EMP)
        result = sweep_errors(st, ts(2026, 1, 10, 16, 0))

        assert len(result) == 1
        assert result[0]["code"] == "timeout_15h"


# ---------------------------------------------------------------------------
# sweep_errors: not inside → no error
# ---------------------------------------------------------------------------


class TestSweepNotInside:
    # Guarantee: sweep_errors returns no error for a UID that is not inside.
    def test_not_inside_no_error(self):
        st = State.empty()
        apply_rules(st, ts(2026, 1, 10, 9, 0), UID, EMP)
        apply_rules(st, ts(2026, 1, 10, 18, 0), UID, EMP)
        result = sweep_errors(st, ts(2026, 1, 11, 1, 0))
        assert result == []

    # Guarantee: sweep_errors returns an empty list for an empty state.
    def test_empty_state_no_error(self):
        st = State.empty()
        result = sweep_errors(st, ts(2026, 1, 11, 0, 0))
        assert result == []

    # Guarantee: sweep_errors returns errors only for the UIDs that are inside among multiple UIDs.
    def test_multiple_uids_only_inside_flagged(self):
        st = State.empty()
        apply_rules(st, ts(2026, 1, 10, 9, 0), UID, EMP)  # IN
        apply_rules(st, ts(2026, 1, 10, 9, 0), UID2, EMP2)  # IN
        apply_rules(st, ts(2026, 1, 10, 18, 0), UID, EMP)  # OUT → not inside

        result = sweep_errors(st, ts(2026, 1, 11, 1, 0))
        assert len(result) == 1
        assert result[0]["uid"] == UID2


# ---------------------------------------------------------------------------
# event fields
# ---------------------------------------------------------------------------


class TestEventFields:
    # Guarantee: The events apply_rules returns have id, ts, uid, emp and act.
    def test_event_has_required_fields(self):
        st = State.empty()
        result = apply_rules(st, ts(2026, 1, 10, 9, 0), UID, EMP)
        ev = result[0]
        assert "id" in ev
        assert "ts" in ev
        assert "uid" in ev
        assert "emp" in ev
        assert "act" in ev

    # Guarantee: An ERROR event has code.
    def test_error_event_has_code(self):
        st = State.empty()
        apply_rules(st, ts(2026, 1, 10, 9, 0), UID, EMP)
        result = apply_rules(st, ts(2026, 1, 11, 9, 0), UID, EMP)
        err = next(e for e in result if e["act"] == "ERROR")
        assert "code" in err

    # Guarantee: Events other than ERROR do not have code.
    def test_non_error_event_has_no_code(self):
        st = State.empty()
        result = apply_rules(st, ts(2026, 1, 10, 9, 0), UID, EMP)
        assert "code" not in result[0]


# ---------------------------------------------------------------------------
# State.from_current_month
# ---------------------------------------------------------------------------


class TestFromCurrentMonth:
    def _write_events(self, repo_root, events):
        from lib.attendance_store import append_event, month_events_path

        path = month_events_path(repo_root, ts(2026, 1, 15, 0, 0))
        for ev in events:
            append_event(path, ev)

    def _restore(self, monkeypatch, repo_root):
        import lib.attendance_rules as rules

        monkeypatch.setattr(rules, "now_jst", lambda: ts(2026, 1, 15, 12, 0))
        return State.from_current_month(repo_root)

    # Guarantee: State.from_current_month restores a UID that only has IN this month as inside, together with its employee ID.
    def test_restores_inside_state_and_emp(self, monkeypatch, tmp_path):
        self._write_events(tmp_path, [
            {"id": "1", "ts": ts(2026, 1, 15, 9, 0), "uid": UID, "emp": EMP, "act": "IN"},
        ])
        st = self._restore(monkeypatch, tmp_path)

        # Restored as clocked in, so the next tap is OUT
        result = apply_rules(st, ts(2026, 1, 15, 10, 0), UID, "unknown")
        assert len(result) == 1
        assert result[0]["act"] == "OUT"
        assert result[0]["emp"] == EMP  # the employee ID is restored too

    # Guarantee: State.from_current_month restores a UID that has already done OUT today as a state that ignores another tap on the same day.
    def test_restores_done_day_after_out(self, monkeypatch, tmp_path):
        self._write_events(tmp_path, [
            {"id": "1", "ts": ts(2026, 1, 15, 9, 0), "uid": UID, "emp": EMP, "act": "IN"},
            {"id": "2", "ts": ts(2026, 1, 15, 11, 0), "uid": UID, "emp": EMP, "act": "OUT"},
        ])
        st = self._restore(monkeypatch, tmp_path)

        # Restored as already OUT, so another tap on the same day is ignored
        assert apply_rules(st, ts(2026, 1, 15, 11, 30), UID, EMP) == []

    # Guarantee: State.from_current_month returns an empty state if there are no events.
    def test_no_events_restores_empty_state(self, monkeypatch, tmp_path):
        st = self._restore(monkeypatch, tmp_path)

        # No events means an empty state. The first tap is IN
        result = apply_rules(st, ts(2026, 1, 15, 9, 0), UID, EMP)
        assert len(result) == 1
        assert result[0]["act"] == "IN"

    # Guarantee: State.from_current_month does not read last month's events.
    def test_reads_only_current_month(self, monkeypatch, tmp_path):
        from lib.attendance_store import append_event, month_events_path

        # Last month's events (left as IN) are not restored for the current month
        prev = month_events_path(tmp_path, ts(2025, 12, 20, 0, 0))
        append_event(prev, {"id": "1", "ts": ts(2025, 12, 20, 9, 0), "uid": UID, "emp": EMP, "act": "IN"})
        st = self._restore(monkeypatch, tmp_path)

        result = apply_rules(st, ts(2026, 1, 15, 9, 0), UID, EMP)
        assert len(result) == 1
        assert result[0]["act"] == "IN"
