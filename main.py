"""Kör hela kedjan steg för steg, uppifrån och ned."""

from pathlib import Path

import yaml

import analysis
import data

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


if __name__ == "__main__":
    main()
