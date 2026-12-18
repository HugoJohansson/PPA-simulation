"""Vind -> navhöjd -> effektkurva -> produktion q_t [MWh per timme]. Fas 2."""

import numpy as np
import pandas as pd
from windpowerlib import WindTurbine
from windpowerlib.power_output import power_curve as interpolate_power_curve


def shear_exponent(wind, cfg):
    """Vindgradientens exponent α per timme.

    In: wind (DataFrame med wind_speed_10m, wind_speed_100m [m/s]), cfg (dict).
    Ut: Series α [-]. Med shear.method = "fixed" blir α konstant.
    """
    shear = cfg["park"]["shear"]
    v10 = wind["wind_speed_10m"]
    v100 = wind["wind_speed_100m"]

    if shear["method"] == "fixed":
        return pd.Series(shear["fixed_alpha"], index=wind.index)

    # Nästan vindstilla (eller 0 m/s) på 10 m ger en opålitlig kvot. Där används fast α.
    calm = v10 < shear["min_wind_10m"]
    alpha = pd.Series(shear["fixed_alpha"], index=wind.index)

    # Power law mellan 10 och 100 m: v100 / v10 = (100 / 10)^α
    # => α = ln(v100 / v10) / ln(10)
    alpha[~calm] = np.log(v100[~calm] / v10[~calm]) / np.log(100 / 10)

    # Begränsa till ett fysikaliskt rimligt intervall (se config).
    return alpha.clip(shear["alpha_min"], shear["alpha_max"])


def wind_at_hub_height(wind, cfg):
    """Räknar om vinden till navhöjd med power law: v_nav = v_100 · (h_nav / 100)^α.

    In: wind (DataFrame med wind_speed_10m, wind_speed_100m [m/s]), cfg (dict).
    Ut: Series v_nav [m/s] med samma index.
    """
    alpha = shear_exponent(wind, cfg)
    h_hub = cfg["park"]["hub_height_m"]
    v_hub = wind["wind_speed_100m"] * (h_hub / 100) ** alpha
    v_hub.name = "v_hub"
    return v_hub


def power_curve(cfg):
    """Normerad effektkurva för vald turbin, 0–1 av märkeffekt.

    In: cfg (dict). Ut: DataFrame med wind_speed [m/s] och p [-].
    """
    park = cfg["park"]
    turbine = WindTurbine(turbine_type=park["turbine_type"], hub_height=park["hub_height_m"])
    curve = turbine.power_curve
    wind_speed = curve["wind_speed"].to_numpy(dtype=float)
    power_w = curve["value"].to_numpy(dtype=float)
    # Normera mot kurvans högsta värde, så att full effekt = 1.
    return pd.DataFrame({"wind_speed": wind_speed, "p": power_w / power_w.max()})


def park_production(v_hub, cfg):
    """Parkens produktion q_t efter förluster.

    q_t = C_park · p(v_nav,t) · (1 − förluster)
    En timme med effekten P MW ger P MWh.

    In: v_hub (Series [m/s]), cfg (dict). Ut: Series q [MWh per timme].
    """
    park = cfg["park"]
    curve = power_curve(cfg)
    # Linjär interpolation i kurvan. Över sista punkten (cut-out) blir effekten 0.
    p = interpolate_power_curve(v_hub, curve["wind_speed"], curve["p"], density_correction=False)
    q = park["capacity_mw"] * np.asarray(p, dtype=float) * (1 - park["total_losses"])
    return pd.Series(q, index=v_hub.index, name="q")


def capacity_factor(q, capacity_mw):
    """Kapacitetsfaktor [-] = Σq_t / (C_park · antal timmar).

    In: q (Series [MWh per timme]), capacity_mw [MW]. Ut: float.
    """
    return q.sum() / (capacity_mw * len(q))


def capacity_factor_per_year(q, capacity_mw):
    """Kapacitetsfaktor per kalenderår (UTC).

    In: q (Series [MWh per timme]), capacity_mw [MW]. Ut: Series med år som index.
    """
    hours = q.groupby(q.index.year).size()
    energy = q.groupby(q.index.year).sum()
    return energy / (capacity_mw * hours)
