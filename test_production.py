"""Handräknade kontroller av produktionsmodellen (fas 2)."""

import math

import pandas as pd

import production

CFG = {
    "park": {
        "capacity_mw": 300,
        "hub_height_m": 214,
        "turbine_type": "S152/6330",
        "total_losses": 0.12,
        "shear": {"method": "hourly_10_100", "fixed_alpha": 0.20,
                  "min_wind_10m": 1.0, "alpha_min": 0.0, "alpha_max": 0.6},
    }
}
INDEX = pd.date_range("2024-01-01", periods=3, freq="h", tz="UTC")


def test_alpha_from_10_and_100_m():
    # v100/v10 = 10^0.2 => α = 0.2. Vindstilla timme => fast α. Kvot 10^1 => klipps till 0.6.
    wind = pd.DataFrame({"wind_speed_10m": [5.0, 0.5, 1.0],
                         "wind_speed_100m": [5.0 * 10 ** 0.2, 4.0, 10.0]}, index=INDEX)
    alpha = production.shear_exponent(wind, CFG)
    assert math.isclose(alpha.iloc[0], 0.2)
    assert alpha.iloc[1] == 0.20
    assert alpha.iloc[2] == 0.6


def test_hub_wind_power_law():
    # v_nav = 8 · (214/100)^0.2
    wind = pd.DataFrame({"wind_speed_10m": [8.0 / 10 ** 0.2] * 3,
                         "wind_speed_100m": [8.0] * 3}, index=INDEX)
    v_hub = production.wind_at_hub_height(wind, CFG)
    assert math.isclose(v_hub.iloc[0], 8.0 * 2.14 ** 0.2)


def test_production_limits():
    # Ingen vind => 0, full vind => C·(1 − förluster), över cut-out => 0.
    v_hub = pd.Series([0.0, 15.0, 40.0], index=INDEX)
    q = production.park_production(v_hub, CFG)
    assert q.iloc[0] == 0
    assert math.isclose(q.iloc[1], 300 * (1 - 0.12))
    assert q.iloc[2] == 0
    assert math.isclose(production.capacity_factor(q, 300), 300 * 0.88 / (300 * 3))
