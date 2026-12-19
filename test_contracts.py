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


# --- Fas 5: avräkning. Handräknade fall med tre timmar och priserna 10, 50, 90 EUR/MWh. ---

HOURS = pd.date_range("2024-01-01", periods=3, freq="h", tz="UTC")
K = 50.0
F, C = 40.0, 60.0   # collar K ± 10
DELTA = 2.0
V3 = pd.Series([1.0, 2.0, 3.0], index=HOURS)   # godtyckliga volymer [MWh]


def test_invariant_1_constant_spot_equals_K():
    """S_t = K: X_t = 0 för Fast och för Collar (F < K < C); X_t = −δ·V_t för Spotrabatt."""
    S = pd.Series([K, K, K], index=HOURS)
    X_fixed = contracts.settlement(contracts.price_fixed(S, K), S, V3)
    X_collar = contracts.settlement(contracts.price_collar(S, F, C), S, V3)
    X_discount = contracts.settlement(contracts.price_spot_discount(S, DELTA), S, V3)
    assert list(X_fixed) == [0.0, 0.0, 0.0]
    assert list(X_collar) == [0.0, 0.0, 0.0]
    # −δ·V = −2 · (1, 2, 3)
    assert list(X_discount) == [-2.0, -4.0, -6.0]


def test_invariant_2_pap_fixed_gives_K():
    """PaP + Fast: R = Σ(q·S + (K − S)·q) = K·Σq, så realiserat pris = K.

    q = (1, 2, 3), S = (10, 50, 90): q·S = 10 + 100 + 270 = 380, X = 40 + 0 − 120 = −80,
    R = 300 = 50 · 6.
    """
    S = pd.Series([10.0, 50.0, 90.0], index=HOURS)
    q = V3
    V = contracts.volume_pay_as_produced(q)
    X = contracts.settlement(contracts.price_fixed(S, K), S, V)
    assert list(X) == [40.0, 0.0, -120.0]
    assert contracts.producer_revenue(q, S, X) == 300.0
    assert contracts.producer_realized_price(q, S, X) == K


def test_invariant_4_producer_and_buyer_cancel():
    """Producentens X_t plus köparens −X_t är 0 varje timme."""
    S = pd.Series([10.0, 50.0, 90.0], index=HOURS)
    for P in [contracts.price_fixed(S, K), contracts.price_collar(S, F, C),
              contracts.price_spot_discount(S, DELTA)]:
        X = contracts.settlement(P, S, V3)
        assert ((X + contracts.buyer_settlement(X)) == 0).all()


def test_invariant_5_collar_within_floor_and_cap():
    """Collar: S = (10, 50, 90) ger P = (40, 50, 60), alltså F ≤ P_t ≤ C."""
    S = pd.Series([10.0, 50.0, 90.0], index=HOURS)
    P = contracts.price_collar(S, F, C)
    assert list(P) == [40.0, 50.0, 60.0]
    assert ((P >= F) & (P <= C)).all()


def test_spot_discount_and_fixed_prices():
    """Spotrabatt: P = S − δ = (8, 48, 88). Fast: P = K i varje timme."""
    S = pd.Series([10.0, 50.0, 90.0], index=HOURS)
    assert list(contracts.price_spot_discount(S, DELTA)) == [8.0, 48.0, 88.0]
    assert list(contracts.price_fixed(S, K)) == [K, K, K]


# --- Rättvist K per volymstruktur (steg 2, inte en låst invariant) ---

def test_capture_ratio_hand_calculated():
    """S = 10, 50, 90 och V = 3, 1, 0: volymviktat pris (30 + 50) / 4 = 20, medel 50, c = 0,4."""
    index = pd.date_range("2024-01-01", periods=3, freq="h", tz="UTC")
    S = pd.Series([10.0, 50.0, 90.0], index=index)
    V = pd.Series([3.0, 1.0, 0.0], index=index)
    assert math.isclose(contracts.capture_ratio(S, V), 0.4)


def test_capture_ratio_is_one_for_baseload():
    """Konstant volym väger alla timmar lika, så c = 1."""
    index = pd.date_range("2024-01-01", periods=3, freq="h", tz="UTC")
    S = pd.Series([10.0, 50.0, 90.0], index=index)
    V = contracts.volume_baseload(30.0, index)
    assert math.isclose(contracts.capture_ratio(S, V), 1.0)


def test_fair_fixed_price_gives_zero_settlement_on_same_year():
    """Med c och B från samma år blir ΣX = Σ(K − S)·V = 0 för fast pris."""
    index = pd.date_range("2024-01-01", periods=4, freq="h", tz="UTC")
    S = pd.Series([10.0, 50.0, 90.0, 30.0], index=index)
    V = pd.Series([3.0, 1.0, 0.0, 2.0], index=index)
    K = contracts.fair_fixed_price(S.mean(), contracts.capture_ratio(S, V))
    X = contracts.settlement(contracts.price_fixed(S, K), S, V)
    assert math.isclose(X.sum(), 0.0, abs_tol=1e-9)


# Fas 9: terminspris som B och vikta capture rate mot senare år

def test_forward_price_eur_hand_calculated():
    """52 öre/kWh = 520 SEK/MWh; med 10 SEK/EUR blir det 52 EUR/MWh."""
    assert math.isclose(contracts.forward_price_eur(52.0, 10.0), 52.0)


def test_year_weights_halve_every_half_life():
    """Med halveringstid 2 år: senaste året 1, två år tidigare 0,5, fyra år tidigare 0,25."""
    w = contracts.year_weights([2019, 2021, 2023], half_life=2)
    assert list(w) == [0.25, 0.5, 1.0]


def test_weighted_capture_ratio_hand_calculated():
    """c = (0,25·1,0 + 0,5·0,9 + 1·0,8) / 1,75 = 1,5 / 1,75."""
    c = pd.Series([1.0, 0.9, 0.8], index=[2019, 2021, 2023])
    assert math.isclose(contracts.weighted_capture_ratio(c, half_life=2), 1.5 / 1.75)


def test_weighted_capture_ratio_with_long_half_life_is_plain_mean():
    """Mycket lång halveringstid ger nästan lika vikter, alltså vanligt medel."""
    c = pd.Series([1.0, 0.9, 0.8], index=[2019, 2021, 2023])
    assert math.isclose(contracts.weighted_capture_ratio(c, half_life=1e9), 0.9)
