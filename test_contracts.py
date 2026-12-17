"""Invarianterna i CLAUDE.md. Fylls på i fas 4–5 (testerna skrivs före koden i fas 5)."""

import math
from pathlib import Path

import pandas as pd
import pytest

import contracts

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


# --- Invariant 3: ΣV_baseload = ΣV_shaped = E ---

def test_expected_energy_is_mean_hour_times_hours():
    """Medel 2 MWh/h i historiken och 8784 timmar ger E = 17 568 MWh."""
    index = pd.date_range("2020-01-01", periods=4, freq="h", tz="UTC")
    q_history = pd.Series([1.0, 3.0, 2.0, 2.0], index=index)
    assert contracts.expected_annual_energy(q_history, 8784) == 17568.0


def test_baseload_is_flat_and_sums_to_E():
    """E = 24 MWh över 4 timmar ger 6 MWh varje timme."""
    index = pd.date_range("2024-01-01", periods=4, freq="h", tz="UTC")
    V = contracts.volume_baseload(24.0, index)
    assert list(V) == [6.0, 6.0, 6.0, 6.0]
    assert math.isclose(V.sum(), 24.0, rel_tol=1e-9)


def test_shaped_follows_profile_and_sums_to_E():
    """Historik i januari: timme 0 ger 2 och 4 (medel 3), timme 1 ger 1 och 1 (medel 1).

    Avtalsåret har timmarna 0, 1, 0 i januari => profil 3, 1, 3 (summa 7).
    Med E = 14 blir V = 14 · (3, 1, 3) / 7 = (6, 2, 6).
    """
    history_index = pd.DatetimeIndex(
        ["2020-01-01 00:00", "2020-01-01 01:00", "2020-01-02 00:00", "2020-01-02 01:00"], tz="UTC")
    q_history = pd.Series([2.0, 1.0, 4.0, 1.0], index=history_index)
    index = pd.DatetimeIndex(["2024-01-01 00:00", "2024-01-01 01:00", "2024-01-02 00:00"], tz="UTC")
    V = contracts.volume_shaped(14.0, q_history, index)
    assert list(V) == [6.0, 2.0, 6.0]
    assert math.isclose(V.sum(), 14.0, rel_tol=1e-9)


def test_pay_as_produced_equals_q():
    """PaP: V_t = q_t."""
    index = pd.date_range("2024-01-01", periods=3, freq="h", tz="UTC")
    q = pd.Series([0.0, 5.0, 2.5], index=index)
    assert list(contracts.volume_pay_as_produced(q)) == [0.0, 5.0, 2.5]


def test_invariant_3_on_real_data():
    """Invariant 3 med riktig ERA5-produktion, om vindfilen finns i data/ (annars hoppas testet över)."""
    import data
    import main
    import production

    cfg = main.load_config()
    if not data.wind_cache_path(cfg).exists():
        pytest.skip("ingen cachad vind i data/")
    q = production.park_production(production.wind_at_hub_height(data.load_wind(cfg), cfg), cfg)
    first, last = cfg["simulation"]["expectation_years"]
    q_history = q[str(first):str(last)]
    index = q[str(cfg["simulation"]["year"])].index
    E = contracts.expected_annual_energy(q_history, len(index))
    assert math.isclose(contracts.volume_baseload(E, index).sum(), E, rel_tol=1e-9)
    assert math.isclose(contracts.volume_shaped(E, q_history, index).sum(), E, rel_tol=1e-9)
