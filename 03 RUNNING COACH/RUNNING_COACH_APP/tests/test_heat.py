"""Tests for heat rules and coach notes."""
import pytest

from app.services.heat import check_heat


def _act(activity_type="easy", is_quality=0, avg_temp_c=None, distance_km=10.0):
    return {
        "activity_type": activity_type,
        "is_quality": is_quality,
        "avg_temp_c": avg_temp_c,
        "distance_km": distance_km,
    }


class TestHeatRules:
    def test_null_temp_no_violation(self):
        act = {"activity_type": "easy", "is_quality": 0, "avg_temp_c": None, "distance_km": 10.0}
        assert check_heat(act) is None

    def test_quality_35c_violation(self):
        act = _act(activity_type="tempo", is_quality=1, avg_temp_c=35.0, distance_km=10.0)
        result = check_heat(act)
        assert result is not None
        assert "35.0" in result
        assert "quality" in result.lower()

    def test_quality_33c_no_violation(self):
        act = _act(activity_type="tempo", is_quality=1, avg_temp_c=33.0, distance_km=10.0)
        assert check_heat(act) is None

    def test_long_37c_no_violation(self):
        act = _act(activity_type="long", is_quality=0, avg_temp_c=37.0, distance_km=22.0)
        assert check_heat(act) is None

    def test_long_38c_violation(self):
        act = _act(activity_type="long", is_quality=0, avg_temp_c=38.0, distance_km=22.0)
        result = check_heat(act)
        assert result is not None
        assert "long" in result.lower()

    def test_8km_easy_38c_violation(self):
        act = _act(activity_type="easy", is_quality=0, avg_temp_c=38.0, distance_km=8.0)
        result = check_heat(act)
        assert result is not None
        assert "8.0" in result

    def test_6km_easy_38c_no_violation(self):
        """Exactly 6 km — rule is >6, so 6.0 km should NOT trigger rule 3."""
        act = _act(activity_type="easy", is_quality=0, avg_temp_c=38.0, distance_km=6.0)
        assert check_heat(act) is None

    def test_quality_takes_priority(self):
        """Quality at 38°C should return rule 1, not rule 3."""
        act = _act(activity_type="tempo", is_quality=1, avg_temp_c=38.0, distance_km=10.0)
        result = check_heat(act)
        assert "quality" in result.lower()
