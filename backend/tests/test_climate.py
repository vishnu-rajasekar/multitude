"""Climate summary from the TMY3 weather file, and the rules that read it."""

import pytest

from multitude import climate, strategies


def test_summary_is_plausible_for_new_york():
    c = climate.summary()
    assert c["lat"] == pytest.approx(40.65) and c["lon"] == pytest.approx(-73.80)
    months = {m["month"]: m["mean_c"] for m in c["monthly"]}
    assert -3 < months["Jan"] < 4 and 22 < months["Jul"] < 28
    # NYC is heating-led: roughly 2,300 to 3,000 heating degree days (18 C base).
    assert 2300 < c["heating_degree_days_18"] < 3000
    assert c["heating_degree_days_18"] > 3 * c["cooling_degree_days_18"]
    assert 0 < c["ventilation_share"] < 0.5
    assert len(c["source"]["sha256"]) == 64


def test_weather_used_is_what_the_rules_read():
    w = strategies.weather_used()
    assert set(w) >= {"ventilation_hours", "summer_daily_range_k", "summer_cool_night_share",
                      "heating_degree_days_18", "wind_summer", "source_sha256"}


def test_night_window_is_eight_hours_a_night():
    rows = climate._rows()
    nights = [r for r in rows if r["month"] in (6, 7, 8) and (r["hour"] >= 23 or r["hour"] <= 6)]
    assert len(nights) == 92 * 8
