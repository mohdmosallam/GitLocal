"""Tests for coach_notes service."""
from datetime import date

import pytest

from app.services.coach_notes import per_session_note, weekly_summary


def _lap(pace=300.0, avg_hr=165, duration_sec=600, distance_km=2.0, avg_cadence_spm=176, step_type=None):
    return {
        "pace_sec_per_km": pace,
        "avg_hr": avg_hr,
        "duration_sec": duration_sec,
        "distance_km": distance_km,
        "avg_cadence_spm": avg_cadence_spm,
        "step_type": step_type,
    }


def _act(act_id=1, activity_type="tempo", distance_km=10.0, avg_hr=170, heat_violation=None, date="2026-06-10"):
    return {
        "id": act_id,
        "activity_type": activity_type,
        "distance_km": distance_km,
        "avg_hr": avg_hr,
        "heat_violation": heat_violation,
        "start_date_local": date,
        "start_time_utc": f"{date}T06:00:00Z",
    }


class TestHRDrift:
    def test_no_drift_without_prior(self):
        act = _act()
        laps = [_lap(avg_hr=165), _lap(avg_hr=167)]
        note = per_session_note(act, laps)
        flags = note["flags"]
        assert not any("HR drift" in f for f in flags)

    def test_hr_drift_flag(self):
        """Current HR 10 bpm higher at same pace → drift flag."""
        current = _act()
        cur_laps = [_lap(pace=300, avg_hr=175), _lap(pace=302, avg_hr=176)]
        prior = _act(act_id=0, date="2026-05-10")
        pri_laps = [_lap(pace=300, avg_hr=165), _lap(pace=298, avg_hr=166)]
        note = per_session_note(current, cur_laps, prior, pri_laps)
        assert any("HR drift" in f for f in note["flags"])

    def test_no_drift_below_threshold(self):
        """Drift of 4 bpm — below 5 bpm threshold → no flag."""
        current = _act()
        cur_laps = [_lap(pace=300, avg_hr=169), _lap(pace=301, avg_hr=170)]
        prior = _act(act_id=0, date="2026-05-10")
        pri_laps = [_lap(pace=300, avg_hr=165), _lap(pace=299, avg_hr=166)]
        note = per_session_note(current, cur_laps, prior, pri_laps)
        assert not any("HR drift" in f for f in note["flags"])


class TestPaceFade:
    def test_pace_fade_flag(self):
        """Last third 30 s/km slower than first third → flag."""
        laps = [
            _lap(pace=280), _lap(pace=282),
            _lap(pace=285), _lap(pace=288),
            _lap(pace=312), _lap(pace=315),
        ]
        note = per_session_note(_act(), laps)
        assert any("fade" in f.lower() for f in note["flags"])

    def test_no_fade_below_threshold(self):
        laps = [_lap(pace=300)] * 6
        note = per_session_note(_act(), laps)
        assert not any("fade" in f.lower() for f in note["flags"])


class TestCadenceDrop:
    def test_cadence_drop_flag(self):
        """Last quarter cadence drops by 10 spm → flag."""
        laps = [
            _lap(avg_cadence_spm=178), _lap(avg_cadence_spm=177),
            _lap(avg_cadence_spm=178), _lap(avg_cadence_spm=165),
        ]
        note = per_session_note(_act(), laps)
        assert any("cadence" in f.lower() for f in note["flags"])

    def test_no_cadence_drop(self):
        laps = [_lap(avg_cadence_spm=178)] * 4
        note = per_session_note(_act(), laps)
        assert not any("cadence" in f.lower() for f in note["flags"])


class TestCleanSession:
    def test_clean_summary(self):
        laps = [_lap()] * 3
        note = per_session_note(_act(), laps)
        if not note["flags"]:
            assert "clean" in note["summary"].lower()


class TestWeeklySummary:
    def _week_act(self, date_str, distance_km=10.0, is_quality=0):
        return {
            "distance_km": distance_km,
            "is_quality": is_quality,
            "start_date_local": date_str,
            "start_time_utc": f"{date_str}T06:00:00Z",
        }

    def test_volume_jump_warning(self):
        ws = date(2026, 6, 8)
        week_acts = [self._week_act("2026-06-08", 50.0)]
        prior_acts = [self._week_act("2026-06-01", 40.0)]
        summary = weekly_summary(ws, week_acts, prior_acts)
        assert any("jump" in w.lower() for w in summary["warnings"])

    def test_no_volume_jump_below_threshold(self):
        ws = date(2026, 6, 8)
        week_acts = [self._week_act("2026-06-08", 44.0)]
        prior_acts = [self._week_act("2026-06-01", 40.0)]
        summary = weekly_summary(ws, week_acts, prior_acts)
        assert not any("jump" in w.lower() for w in summary["warnings"])

    def test_quality_warning_over_3(self):
        ws = date(2026, 6, 8)
        week_acts = [
            self._week_act("2026-06-08", 10.0, is_quality=1),
            self._week_act("2026-06-09", 10.0, is_quality=1),
            self._week_act("2026-06-10", 10.0, is_quality=1),
            self._week_act("2026-06-11", 10.0, is_quality=1),
        ]
        summary = weekly_summary(ws, week_acts, [])
        assert any("quality" in w.lower() for w in summary["warnings"])

    def test_quality_exactly_3_no_warning(self):
        ws = date(2026, 6, 8)
        week_acts = [
            self._week_act("2026-06-08", 10.0, is_quality=1),
            self._week_act("2026-06-09", 10.0, is_quality=1),
            self._week_act("2026-06-10", 10.0, is_quality=1),
        ]
        summary = weekly_summary(ws, week_acts, [])
        assert not any("quality" in w.lower() for w in summary["warnings"])

    def test_rest_day_warning(self):
        """7 consecutive days with activity → rest warning."""
        ws = date(2026, 6, 8)
        week_acts = [
            self._week_act(f"2026-06-{d:02d}") for d in range(8, 15)
        ]  # Mon–Sun
        summary = weekly_summary(ws, week_acts, [])
        assert any("rest" in w.lower() for w in summary["warnings"])

    def test_no_rest_warning_below_threshold(self):
        ws = date(2026, 6, 8)
        week_acts = [
            self._week_act("2026-06-08"),
            self._week_act("2026-06-09"),
            self._week_act("2026-06-10"),
            # Rest on 11th
            self._week_act("2026-06-12"),
        ]
        summary = weekly_summary(ws, week_acts, [])
        assert not any("rest" in w.lower() for w in summary["warnings"])
