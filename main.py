"""Kör hela kedjan steg för steg, uppifrån och ned."""

from pathlib import Path

import yaml

import analysis
import contracts
import data
import production

CONFIG_PATH = Path(__file__).parent / "config.yaml"


def load_config(path=CONFIG_PATH):
    """Läser config.yaml till en dict."""
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def print_config(cfg):
    """Skriver ut de viktigaste parametrarna."""
    site, park, contracts = cfg["site"], cfg["park"], cfg["contracts"]
    print("=== Konfiguration ===")
    print(f"Plats:        {site['name']} ({site['latitude']}, {site['longitude']}), {site['price_area']}")
    print(f"Park:         {park['capacity_mw']} MW, navhöjd {park['hub_height_m']} m, "
          f"förluster {park['total_losses']:.0%}")
    print(f"Vind:         {cfg['weather']['model']} {cfg['weather']['start']} – {cfg['weather']['end']}")
    print(f"Simuleringsår: {cfg['simulation']['year']}, "
          f"förväntan från {cfg['simulation']['expectation_years']}")
    print(f"Avtal:        {contracts['volume_structures']} × {contracts['price_structures']}")
    print(f"K = {contracts['fixed_price_K']}, collar K{contracts['collar_floor_offset']:+} / "
          f"K{contracts['collar_cap_offset']:+}, δ = {contracts['spot_discount_delta']} EUR/MWh")
    print()


def main():
    cfg = load_config()
    print_config(cfg)

    # Fas 1: vind
    wind = data.load_wind(cfg)
    print(f"Vind: {len(wind)} timmar, {wind.index[0]} – {wind.index[-1]}")
    print(wind.describe().round(2))
    figure = analysis.plot_monthly_mean_wind(wind)
    print(f"Figur sparad: {figure}")

    # Fas 2: produktion
    park = cfg["park"]
    v_hub = production.wind_at_hub_height(wind, cfg)
    q = production.park_production(v_hub, cfg)
    print(f"\nTurbin {park['turbine_type']}, navhöjd {park['hub_height_m']} m, "
          f"medelvind på navhöjd {v_hub.mean():.2f} m/s")

    # Klarkravet gäller förväntansåren (2010–2023).
    first, last = cfg["simulation"]["expectation_years"]
    q_expect = q[str(first):str(last)]
    cf = production.capacity_factor(q_expect, park["capacity_mw"])
    yearly_energy_gwh = q_expect.sum() / 1000 / (last - first + 1)
    print(f"Kapacitetsfaktor {first}–{last}: {cf:.3f}, årsproduktion {yearly_energy_gwh:.0f} GWh")
    print("Kapacitetsfaktor per år:")
    print(production.capacity_factor_per_year(q, park["capacity_mw"]).round(3).to_string())
    print(f"Figur sparad: {analysis.plot_duration_curve(q_expect, park['capacity_mw'])}")
    print(f"Figur sparad: {analysis.plot_monthly_production(q_expect)}")

    # Fas 3: spotpris och validering mot faktisk vindproduktion
    year = cfg["simulation"]["year"]
    area = cfg["site"]["price_area"]
    S = data.load_spot_prices(cfg)
    actual = data.load_actual_wind_production(cfg)
    q_year = q[str(year)]
    data.check_hourly_index(q_year, f"{year}-01-01", f"{year}-12-31")  # invariant 6
    assert not q_year.isna().any(), "q saknar värden"
    print(f"\nSpotpris {area} {year}: {len(S)} timmar, tidsviktat medel {S.mean():.2f} EUR/MWh, "
          f"min {S.min():.2f}, max {S.max():.2f}")
    print(f"Faktisk vindkraft {area} {year}: {actual.sum() / 1e6:.1f} TWh, "
          f"{actual.isna().sum()} timmar saknas")
    r = analysis.correlation_with_actual(q_year, actual)
    print(f"Korrelation simulerad park mot faktisk vindkraft i {area}: r = {r:.3f}")
    week_start = cfg["validation"]["week_start"]
    print(f"Figur sparad: "
          f"{analysis.plot_week_vs_actual(q_year, actual, week_start, park['capacity_mw'], area)}")

    # Fas 4: avtalade volymer V_t. E och profilen bygger på förväntansåren, inte på 2024.
    E = contracts.expected_annual_energy(q_expect, len(q_year))
    V_pap = contracts.volume_pay_as_produced(q_year)
    V_base = contracts.volume_baseload(E, q_year.index)
    V_shaped = contracts.volume_shaped(E, q_expect, q_year.index)
    print(f"\nE = {E / 1000:.1f} GWh för {len(q_year)} timmar ({first}–{last}), "
          f"OX2 anger ~750 GWh ({(E / 1000 - 750) / 750:+.1%})")
    print(f"ΣV: PaP {V_pap.sum() / 1000:.1f} GWh (= faktisk produktion {year}), "
          f"baseload {V_base.sum() / 1000:.1f} GWh, shaped {V_shaped.sum() / 1000:.1f} GWh")
    print(f"Baseload {V_base.iloc[0]:.1f} MWh/h; shaped {V_shaped.min():.1f}–{V_shaped.max():.1f} MWh/h")
    print(f"Figur sparad: {analysis.plot_shaped_profile(contracts.shaped_profile(q_expect))}")


if __name__ == "__main__":
    main()
