"""Invarianterna i CLAUDE.md. Fylls på i fas 4–5 (testerna skrivs före koden i fas 5)."""

import pandas as pd

from data import check_hourly_index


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
