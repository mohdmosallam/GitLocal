"""Tests for classify service."""
import pytest

from app.services.classify import classify


def _act(distance_km=10.0, duration_sec=3600, avg_hr=150, title=None, type_overridden=0, activity_type="easy"):
    return {
        "distance_km": distance_km,
        "duration_sec": duration_sec,
        "avg_hr": avg_hr,
        "title": title,
        "type_overridden": type_overridden,
        "activity_type": activity_type,
    }


def _lap(avg_hr=150, duration_sec=600, distance_km=2.0, step_type=None, pace=300.0):
    return {
        "avg_hr": avg_hr,
        "duration_sec": duration_sec,
        "distance_km": distance_km,
        "step_type": step_type,
        "pace_sec_per_km": pace,
    }


class TestLong:
    def test_long_at_20km(self):
        atype, iq = classify(_act(distance_km=20.0), [])
        assert atype == "long"
        assert iq == 0

    def test_not_long_below_20km(self):
        atype, _ = classify(_act(distance_km=19.9), [])
        assert atype != "long"


class TestInterval:
    def test_structured_run_rest(self):
        laps = [
            _lap(step_type="WarmUp"),
            _lap(step_type="Run", avg_hr=172),
            _lap(step_type="Rest", avg_hr=140),
            _lap(step_type="Run", avg_hr=174),
            _lap(step_type="Rest", avg_hr=138),
            _lap(step_type="CoolDown"),
        ]
        atype, iq = classify(_act(), laps)
        assert atype == "interval"
        assert iq == 1

    def test_unstructured_interval(self):
        """≥3 high laps separated by low laps."""
        laps = [
            _lap(avg_hr=170),
            _lap(avg_hr=135),
            _lap(avg_hr=171),
            _lap(avg_hr=133),
            _lap(avg_hr=169),
        ]
        atype, iq = classify(_act(), laps)
        assert atype == "interval"
        assert iq == 1


class TestTempo:
    def test_18_min_hr_167_segment(self):
        """18-minute block at HR 167 → tempo."""
        laps = [
            _lap(avg_hr=167, duration_sec=1080, distance_km=3.0),  # 18 min in band
        ]
        atype, iq = classify(_act(), laps)
        assert atype == "tempo"
        assert iq == 1

    def test_activity_level_fallback(self):
        """No laps; activity avg_hr=170 for 25 min → tempo."""
        act = _act(avg_hr=170, duration_sec=1500)
        atype, iq = classify(act, [])
        assert atype == "tempo"
        assert iq == 1

    def test_no_hr_not_tempo(self):
        act = _act(avg_hr=None)
        atype, _ = classify(act, [])
        assert atype != "tempo"


class TestRace:
    def test_title_ooredoo(self):
        act = _act(title="Ooredoo Marathon 2026", distance_km=42.2)
        atype, iq = classify(act, [])
        assert atype == "race"
        assert iq == 1

    def test_title_marathon(self):
        atype, iq = classify(_act(title="Doha Marathon"), [])
        assert atype == "race"

    def test_title_5k(self):
        atype, iq = classify(_act(title="5K Race"), [])
        assert atype == "race"

    def test_title_parkrun(self):
        atype, iq = classify(_act(title="Parkrun"), [])
        assert atype == "race"

    def test_title_tt(self):
        atype, iq = classify(_act(title="Weekly TT"), [])
        assert atype == "race"

    def test_near_max_sustained(self):
        """≥60% time at HR ≥178 AND distance ≥5km → race."""
        laps = [
            _lap(avg_hr=180, duration_sec=1800, distance_km=5.0),
            _lap(avg_hr=140, duration_sec=400, distance_km=1.0),
        ]
        # 1800 / (1800+400) = 81.8% ≥ 60%
        act = _act(distance_km=6.0, duration_sec=2200)
        atype, iq = classify(act, laps)
        assert atype == "race"
        assert iq == 1


class TestEasy:
    def test_easy_default(self):
        atype, iq = classify(_act(distance_km=8.0), [])
        assert atype == "easy"
        assert iq == 0


class TestOverride:
    def test_override_persists(self):
        """type_overridden=1 → always return existing values."""
        act = _act(activity_type="tempo", type_overridden=1, distance_km=20.1, avg_hr=145)
        atype, iq = classify(act, [])
        assert atype == "tempo"  # not reclassified as long
        assert iq == 1

    def test_override_blocks_reclassify(self):
        act = _act(activity_type="race", type_overridden=1)
        laps = []
        atype, _ = classify(act, laps)
        assert atype == "race"


class TestPaceAlternatingInterval:
    """Synced Garmin intervals: no step types, HR recovery stays high in heat."""

    @staticmethod
    def _lap(i, pace, dur=300, hr=170):
        return {"lap_index": i, "pace_sec_per_km": pace, "duration_sec": dur,
                "avg_hr": hr, "distance_km": dur / pace}

    def _interval_laps(self):
        # warmup, then 4 x (work 4:30/km, recovery 6:50/km), HR never below 158
        laps = [self._lap(1, 390, 600, 145)]
        idx = 2
        for _ in range(4):
            laps.append(self._lap(idx, 270, 240, 175)); idx += 1
            laps.append(self._lap(idx, 410, 120, 160)); idx += 1
        return laps

    def test_sunday_intervals_detected(self):
        from app.services.classify import classify
        laps = self._interval_laps()
        act = {"distance_km": 9.5, "duration_sec": sum(l["duration_sec"] for l in laps),
               "avg_hr": 165, "title": "Doha Sunday Workout", "type_overridden": 0}
        assert classify(act, laps) == ("interval", 1)

    def test_steady_run_not_interval(self):
        from app.services.classify import classify
        laps = [self._lap(i, 330 + (i % 2) * 10, 300, 155) for i in range(1, 11)]
        act = {"distance_km": 9.0, "duration_sec": 3000, "avg_hr": 155,
               "title": "Easy", "type_overridden": 0}
        atype, _ = classify(act, laps)
        assert atype != "interval"

    def test_long_run_with_surges_stays_long(self):
        from app.services.classify import classify
        laps = [self._lap(1, 390, 1800, 150)]
        idx = 2
        for _ in range(3):
            laps.append(self._lap(idx, 300, 240, 168)); idx += 1
            laps.append(self._lap(idx, 400, 600, 152)); idx += 1
        act = {"distance_km": 24.0, "duration_sec": sum(l["duration_sec"] for l in laps),
               "avg_hr": 156, "title": "Friday Long", "type_overridden": 0}
        assert classify(act, laps) == ("long", 0)
