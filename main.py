

from pathlib import Path

import pandas as pd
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


def run_with_fair_K(q_year, S, volumes, cfg, fair_K):
    """Kör de 9 avtalen på ett år där varje volymstruktur har sitt eget K_v.

    Fast pris får K_v och collarn centreras kring K_v. Spotrabatten påverkas inte av K.
    In: q_year och S (Series [MWh], [EUR/MWh]), volumes (dict namn -> V [MWh]), cfg,
        fair_K (dict namn -> K_v [EUR/MWh]). Ut: tabell från analysis.results_table.
    """
    results = []
    for name, V in volumes.items():
        k_v = contracts.contract_prices(S, cfg, K=fair_K[name])
        results.append(contracts.run_all_contracts(q_year, S, {name: V},
                                                   contracts.build_prices(S, k_v)))
    return analysis.results_table(pd.concat(results))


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
    volumes = contracts.volumes_for_year(q_year, E, q_expect)
    V_pap, V_base, V_shaped = volumes["pay_as_produced"], volumes["baseload"], volumes["shaped"]
    print(f"\nE = {E / 1000:.1f} GWh för {len(q_year)} timmar ({first}–{last}), "
          f"OX2 anger ~750 GWh ({(E / 1000 - 750) / 750:+.1%})")
    print(f"ΣV: PaP {V_pap.sum() / 1000:.1f} GWh (= faktisk produktion {year}), "
          f"baseload {V_base.sum() / 1000:.1f} GWh, shaped {V_shaped.sum() / 1000:.1f} GWh")
    print(f"Baseload {V_base.iloc[0]:.1f} MWh/h; shaped {V_shaped.min():.1f}–{V_shaped.max():.1f} MWh/h")
    print(f"Figur sparad: {analysis.plot_shaped_profile(contracts.shaped_profile(q_expect))}")

    # Fas 5: avräkning för alla 9 avtal på 2024
    S = S.loc[q_year.index]
    k = contracts.contract_prices(S, cfg)
    print(f"\nK = {k['K']:.2f}, F = {k['F']:.2f}, C = {k['C']:.2f}, δ = {k['delta']:.2f} EUR/MWh")
    prices = contracts.build_prices(S, k)
    results = contracts.run_all_contracts(q_year, S, volumes, prices)
    collar = results[results["price"] == "collar"]
    assert ((collar["P"] >= k["F"]) & (collar["P"] <= k["C"])).all()  # invariant 5 på riktig data
    assert not results.isna().any().any(), "resultattabellen har NaN"
    print(f"Resultattabell: {len(results)} rader (9 avtal × {len(q_year)} timmar)")
    for (volume_name, price_name), part in results.groupby(["volume", "price"], sort=False):
        price = contracts.producer_realized_price(part["q"], part["S"], part["X"])
        print(f"  {volume_name:16s} {price_name:14s} ΣX = {part['X'].sum() / 1e6:+7.2f} MEUR, "
              f"producentens realiserade pris {price:6.2f} EUR/MWh")
    spot_only = (q_year * S).sum() / q_year.sum()
    print(f"  (utan avtal: producentens spotpris {spot_only:.2f} EUR/MWh)")

    # Fas 6: tabell och figurer
    table = analysis.results_table(results)
    csv_path, md_path = analysis.save_results_table(table)
    print(f"\nTabell sparad: {csv_path}, {md_path}")
    print(table.drop(columns=["volume", "price"]).round(2).to_string(index=False))
    print(f"Figur sparad: {analysis.plot_price_heatmap(table)}")
    print(f"Figur sparad: {analysis.plot_party_bars(table, spot_only, k['K'])}")
    print(f"Figur sparad: {analysis.plot_cumulative_settlement(results)}")
    print(f"Figur sparad: {analysis.plot_monthly_results(results)}")
    print(f"Figur sparad: {analysis.plot_example_week(results, week_start)}")

    # Fas 7: känslighet, en parameter i taget
    cases = analysis.sensitivity_cases(k, cfg)
    sensitivity = analysis.run_sensitivity(q_year, S, volumes, cases,
                                           cfg["sensitivity"]["rank_decimals"])
    changes = analysis.ranking_changes(sensitivity, base_case="K +0%")
    print(f"\nKänslighet sparad: {analysis.save_sensitivity(sensitivity, changes)}")
    print(changes.to_string(index=False))

    # Fas 8: rättvist K per volymstruktur, K_v = c_v · B.
    # c_v (capture rate) mäts på historiska år med samma E och profil som avtalet 2024.
    fair = cfg["fair_price"]
    first_price_year, last_price_year = fair["price_years"]
    ratios = {}
    for price_year in range(first_price_year, last_price_year + 1):
        S_hist = data.load_spot_prices(cfg, price_year)
        q_hist = q[str(price_year)]
        volumes_hist = contracts.volumes_for_year(q_hist, E, q_expect)
        ratios[price_year] = {name: contracts.capture_ratio(S_hist, V)
                              for name, V in volumes_hist.items()}
    ratios = pd.DataFrame(ratios).T
    print(f"\nCapture rate c_v per år ({first_price_year}–{last_price_year}):")
    print(ratios.round(3).to_string())

    B = S.mean() if fair["baseload_price_B"] == "mean_spot" else float(fair["baseload_price_B"])
    fair_K = {name: contracts.fair_fixed_price(B, c) for name, c in ratios.mean().items()}
    print(f"B = {B:.2f} EUR/MWh; rättvist K: "
          + ", ".join(f"{name} {K:.2f}" for name, K in fair_K.items()))
    print(f"Tabell sparad: {analysis.save_fair_prices(ratios, fair_K)}")

    fair_table = run_with_fair_K(q_year, S, volumes, cfg, fair_K)
    print(f"Tabell sparad: {analysis.save_results_table(fair_table, 'results_fair_K')[1]}")
    print(fair_table.drop(columns=["volume", "price"]).round(2).to_string(index=False))
    print("Figur sparad: " + str(analysis.plot_party_bars(
        fair_table, spot_only, S.mean(), title="Pris per avtal 2024 med rättvist K per volymstruktur",
        name="fig6_prices_fair_K.png")))

    # Fas 9: K_v satt helt i förväg. B = terminspris SE3 helår 2024 (dec 2023) och
    # c_v = viktat medel där senare år väger tyngre, w_y = 0.5^((y_sist − y)/h).
    forward = cfg["forward_price"]
    B_forward = contracts.forward_price_eur(forward["se3_year_2024_ore_per_kwh"], forward["eur_sek"])
    half_life = forward["capture_half_life_years"]
    weights = contracts.year_weights(ratios.index, half_life)
    c_weighted = {name: contracts.weighted_capture_ratio(ratios[name], half_life)
                  for name in ratios.columns}
    forward_K = {name: contracts.fair_fixed_price(B_forward, c) for name, c in c_weighted.items()}
    print(f"\nFas 9: B = {B_forward:.2f} EUR/MWh (termin), mot {B:.2f} (medelspot 2024); "
          f"halveringstid {half_life} år")
    for name in ratios.columns:
        print(f"  {name:16s} c {ratios[name].mean():.3f} -> {c_weighted[name]:.3f}, "
              f"K {fair_K[name]:.2f} -> {forward_K[name]:.2f} EUR/MWh")
    print("Tabell sparad: " + str(analysis.save_forward_prices(
        ratios, weights, dict(ratios.mean()), c_weighted, B, B_forward, fair_K, forward_K)))

    forward_table = run_with_fair_K(q_year, S, volumes, cfg, forward_K)
    print(f"Tabell sparad: {analysis.save_results_table(forward_table, 'results_forward_K')[1]}")
    print(forward_table.drop(columns=["volume", "price"]).round(2).to_string(index=False))
    print("Figur sparad: " + str(analysis.plot_party_bars(
        forward_table, spot_only, S.mean(),
        title="Pris per avtal 2024 med K satt i förväg (termin + viktad capture rate)",
        name="fig7_prices_forward_K.png")))

if __name__ == "__main__":
    main()
