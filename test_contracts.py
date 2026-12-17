"""Invarianterna i CLAUDE.md. Fylls på i fas 4–5 (testerna skrivs före koden i fas 5)."""

import pandas as pd

from data import check_hourly_index, to_hourly_mean


def test_check_hourly_index_accepts_complete_day():
    """En hel dag i UTC ska ha 24 unika timmar."""
    index = pd.date_range("2024-01-01", periods=24, freq="h", tz="UTC")
    df = pd.DataFrame({"x": range(24)}, index=index)
    check_hourly_index(df, "2024-01-01", "2024-01-01")


def test_check_hourly_index_rejects_missing_hour():
    """En saknad timme ska fångas."""
    index = pd.date_range("2024-01-01", periods=24, freq="h", tz="UTC").delete(5)
    df = pd.DataFrame({"x": range(23)}, index=index)
    try:
        check_hourly_index(df, "2024-01-01", "2024-01-01")
    except AssertionError:
        return
    raise AssertionError("saknad timme upptäcktes inte")


def test_leap_year_2024_has_8784_hours():
    """2024 är skottår: 366 · 24 = 8784 timmar."""
    index = pd.date_range("2024-01-01", "2024-12-31 23:00", freq="h", tz="UTC")
    assert len(index) == 8784


def test_quarter_hour_prices_become_hourly_mean():
    """Fyra kvartspriser 10, 20, 30, 40 EUR/MWh ger timpriset 25 EUR/MWh."""
    index = pd.date_range("2024-01-01", periods=8, freq="15min", tz="UTC")
    prices = pd.Series([10, 20, 30, 40, 0, 0, 100, 100], index=index, dtype=float)
    hourly = to_hourly_mean(prices, 2024)
    assert list(hourly) == [25.0, 50.0]
    assert str(hourly.index.tz) == "UTC"


def test_stockholm_time_is_converted_to_utc():
    """Midnatt 1 jan i svensk tid (UTC+1) är 23:00 31 dec i UTC och hör till 2023."""
    index = pd.date_range("2024-01-01 00:00", periods=3, freq="h", tz="Europe/Stockholm")
    prices = pd.Series([1.0, 2.0, 3.0], index=index)
    hourly = to_hourly_mean(prices, 2024)
    assert list(hourly) == [2.0, 3.0]
    assert hourly.index[0] == pd.Timestamp("2024-01-01 00:00", tz="UTC")
