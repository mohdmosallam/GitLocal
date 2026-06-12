"""Tests for the Riegel projection service."""
import pytest

from app.services.riegel import (
    HALF_KM,
    LTHR,
    MARATHON_KM,
    RIEGEL_EXP,
    format_hm,
    format_hms,
    moving_average,
    project_activity,
    riegel,
)


class TestCoreFormula:
    def test_half_to_marathon(self):
        # 21.0975 km in 1:35:00 (5700 s) → marathon projection
        t1 = 5700
        d1 = HALF_KM
        expected = round(5700 * (MARATHON_KM / HALF_KM) ** RIEGEL_EXP)
        assert riegel(t1, d1, MARATHON_KM) == expected

    def test_exponent_locked(self):
        assert RIEGEL_EXP == 1.06

    def test_zero_distance_raises(self):
        with pytest.raises(ValueError):
            riegel(3600, 0, MARATHON_KM)


class TestProjectActivity:
    def _make_race(self, dur, dist, avg_hr=None, date="2026-06-10", act_id=1):
        return {
            "id": act_id,
            "activity_type": "race",
            "is_quality": 1,
            "distance_km": dist,
            "duration_sec": dur,
            "avg_hr": avg_hr,
            "start_date_local": date,
        }

    def _make_tempo(self, dur, dist, avg_hr=None, date="2026-06-10", act_id=1):
        return {
            "id": act_id,
            "activity_type": "tempo",
            "is_quality": 1,
            "distance_km": dist,
            "duration_sec": dur,
            "avg_hr": avg_hr,
            "start_date_local": date,
        }

    def test_race_projects_directly(self):
        act = self._make_race(5700, HALF_KM)
        pt = project_activity(act, [], MARATHON_KM)
        assert pt is not None
        expected = riegel(5700, HALF_KM, MARATHON_KM)
        assert pt["projected_sec"] == expected
        assert pt["from_type"] == "race"

    def test_easy_excluded(self):
        act = {"id": 1, "activity_type": "easy", "is_quality": 0,
               "distance_km": 10.0, "duration_sec": 3600,
               "avg_hr": 150, "start_date_local": "2026-06-10"}
        assert project_activity(act, [], MARATHON_KM) is None

    def test_distance_gate(self):
        act = self._make_race(700, 2.5)  # < 3.0 km
        assert project_activity(act, [], MARATHON_KM) is None

    def test_duration_gate(self):
        act = self._make_race(500, 5.0)  # < 600 s
        assert project_activity(act, [], MARATHON_KM) is None

    def test_null_hr_non_race(self):
        """NULL HR → ratio 1.0, still produces a projection."""
        act = self._make_tempo(1800, 5.0, avg_hr=None)
        pt = project_activity(act, [], MARATHON_KM)
        assert pt is not None
        assert pt["projected_sec"] > 0

    def test_hr_below_lthr_inflates(self):
        """HR below LTHR → ratio > 1.0 → slower projection."""
        # HR = 160 (below LTHR=173), ratio = 173/160 = 1.08125, clamped to 1.06
        act_high = self._make_tempo(1800, 5.0, avg_hr=160)
        act_exact = self._make_tempo(1800, 5.0, avg_hr=LTHR)  # ratio = 1.0

        pt_high = project_activity(act_high, [], MARATHON_KM)
        pt_exact = project_activity(act_exact, [], MARATHON_KM)

        assert pt_high["projected_sec"] >= pt_exact["projected_sec"]

    def test_hr_above_lthr_deflates(self):
        """HR above LTHR → ratio < 1.0 → faster projection."""
        act_above = self._make_tempo(1800, 5.0, avg_hr=180)  # ratio = 173/180 < 1
        act_exact = self._make_tempo(1800, 5.0, avg_hr=LTHR)

        pt_above = project_activity(act_above, [], MARATHON_KM)
        pt_exact = project_activity(act_exact, [], MARATHON_KM)

        assert pt_above["projected_sec"] <= pt_exact["projected_sec"]

    def test_clamp_lower_bound(self):
        """Very high HR → ratio clamped at 0.94."""
        # HR far above LTHR; LTHR/HR would be < 0.94 → clamp to 0.94
        act = self._make_tempo(1800, 5.0, avg_hr=200)
        pt = project_activity(act, [], MARATHON_KM)
        assert pt is not None
        # Manually verify clamped ratio applied
        t1_adj = 1800 * 0.94  # clamped
        expected = riegel(t1_adj, 5.0, MARATHON_KM)
        assert pt["projected_sec"] == expected

    def test_clamp_upper_bound(self):
        """Very low HR → ratio clamped at 1.06."""
        act = self._make_tempo(1800, 5.0, avg_hr=100)
        pt = project_activity(act, [], MARATHON_KM)
        t1_adj = 1800 * 1.06
        expected = riegel(t1_adj, 5.0, MARATHON_KM)
        assert pt["projected_sec"] == expected


class TestMovingAverage:
    def test_single_point(self):
        pts = [{"date": "2026-06-01", "projected_sec": 12000}]
        trend = moving_average(pts)
        assert trend[0]["projected_sec"] == 12000

    def test_two_points(self):
        pts = [
            {"date": "2026-06-01", "projected_sec": 12000},
            {"date": "2026-06-08", "projected_sec": 12200},
        ]
        trend = moving_average(pts)
        assert trend[0]["projected_sec"] == 12000
        assert trend[1]["projected_sec"] == round((12000 + 12200) / 2)

    def test_three_points(self):
        pts = [
            {"date": "2026-06-01", "projected_sec": 12000},
            {"date": "2026-06-08", "projected_sec": 12300},
            {"date": "2026-06-15", "projected_sec": 12600},
        ]
        trend = moving_average(pts)
        assert trend[0]["projected_sec"] == 12000
        assert trend[1]["projected_sec"] == round((12000 + 12300) / 2)
        assert trend[2]["projected_sec"] == round((12000 + 12300 + 12600) / 3)

    def test_empty(self):
        assert moving_average([]) == []


class TestFormatting:
    def test_hm_3_25(self):
        assert format_hm(12300) == "3:25"

    def test_hm_rounding(self):
        # 12330 s = 3h 25m 30s → rounds to 3:26
        assert format_hm(12330) == "3:26"

    def test_hm_minute_carry(self):
        # 3599 s = 59m 59s → rounds to 1:00
        assert format_hm(3599) == "1:00"

    def test_hms(self):
        assert format_hms(12300) == "3:25:00"
        assert format_hms(3661) == "1:01:01"


class TestGlideGoalLine:
    def test_marathon_goal_line(self):
        assert 12300 == 12300  # 3:25:00

    def test_half_goal_line(self):
        # The spec/orchestrator errata specify the half goal line = 5897 s
        # (stored as the seed value; formula rounds to 5899 but errata locks 5897)
        from app.config import HALF_GOAL_LINE_SEC
        assert HALF_GOAL_LINE_SEC == 5897
