"""Hämtar indata: vind från Open-Meteo (ERA5) och pris + vindproduktion från ENTSO-E.

All data lagras med ett tidszonsmedvetet index i UTC och cachas som parquet i data/.
"""

import os
import time
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv
from entsoe import EntsoePandasClient

DATA_DIR = Path(__file__).parent / "data"

# Open-Meteos historiska API (reanalysdata, bl.a. ERA5)
OPEN_METEO_URL = "https://archive-api.open-meteo.com/v1/archive"


def wind_cache_path(cfg):
    """Filnamn för cachad vind, så att byte av plats eller period ger en ny fil.

    In: cfg (dict från config.yaml). Ut: Path till parquetfilen i data/.
    """
    site = cfg["site"]
    weather = cfg["weather"]
    name = (
        f"wind_{weather['model']}_{site['latitude']:.2f}_{site['longitude']:.2f}_"
        f"{weather['start']}_{weather['end']}.parquet"
    )
    return DATA_DIR / name


def download_wind_period(cfg, start, end, retries=6):
    """Hämtar timvis vind på 10 m och 100 m från Open-Meteo för en delperiod.

    In: cfg (dict), start/end som 'YYYY-MM-DD' (end inklusive).
    Ut: DataFrame med wind_speed_10m och wind_speed_100m [m/s], index i UTC.
    Vid HTTP 429 (Open-Meteos gräns per minut) eller anslutningsfel väntas 65 s och anropet görs om.
    """
    params = {
        "latitude": cfg["site"]["latitude"],
        "longitude": cfg["site"]["longitude"],
        "start_date": start,
        "end_date": end,
        "hourly": "wind_speed_10m,wind_speed_100m",
        "models": cfg["weather"]["model"],  # era5
        "wind_speed_unit": "ms",            # standard är km/h
        "timezone": "GMT",                  # tidsstämplar i UTC
    }
    for attempt in range(retries):
        try:
            response = requests.get(OPEN_METEO_URL, params=params, timeout=120)
        except requests.ConnectionError as err:
            print(f"  Anslutningsfel för {start}–{end} ({err.__class__.__name__}), väntar 65 s")
            time.sleep(65)
            continue
        if response.status_code != 429:
            break
        print(f"  Open-Meteo 429 för {start}–{end}, väntar 65 s ({attempt + 1}/{retries})")
        time.sleep(65)
    else:
        raise RuntimeError(f"Open-Meteo svarade inte för {start}–{end} efter {retries} försök")
    response.raise_for_status()
    hourly = response.json()["hourly"]

    index = pd.to_datetime(hourly["time"], utc=True)
    wind = pd.DataFrame(
        {
            "wind_speed_10m": hourly["wind_speed_10m"],
            "wind_speed_100m": hourly["wind_speed_100m"],
        },
        index=index,
    )
    wind.index.name = "time_utc"
    return wind


def download_wind(cfg):
    """Hämtar hela perioden i config år för år (stora anrop slår i Open-Meteos gräns).

    In: cfg (dict). Ut: DataFrame med wind_speed_10m och wind_speed_100m [m/s],
        index = timmar i UTC (tidszonsmedvetet).
    """
    start = pd.Timestamp(cfg["weather"]["start"])
    end = pd.Timestamp(cfg["weather"]["end"])
    parts = []
    for year in range(start.year, end.year + 1):
        part_start = max(start, pd.Timestamp(year=year, month=1, day=1))
        part_end = min(end, pd.Timestamp(year=year, month=12, day=31))
        print(f"  Hämtar vind {part_start.date()} – {part_end.date()}")
        parts.append(download_wind_period(cfg, str(part_start.date()), str(part_end.date())))
    return pd.concat(parts).sort_index()


def check_hourly_index(df, start, end):
    """Kontrollerar att df har exakt en rad per timme från start till end (UTC).

    In: df med tidsindex, start/end som datumsträngar ('YYYY-MM-DD', end inklusive hela dagen).
    Ut: inget; kastar AssertionError om indexet är ofullständigt eller har dubbletter.
    """
    expected = pd.date_range(
        start=pd.Timestamp(start, tz="UTC"),
        end=pd.Timestamp(end, tz="UTC") + pd.Timedelta(hours=23),
        freq="h",
    )
    assert str(df.index.tz) == "UTC", "indexet ska vara i UTC"
    assert not df.index.has_duplicates, "indexet har dubbletter"
    assert len(df) == len(expected), f"{len(df)} timmar, väntade {len(expected)}"
    assert df.index.equals(expected), "indexet saknar timmar eller är osorterat"


def load_wind(cfg):
    """Ger timvis vind för hela perioden i config, från cache om den finns.

    In: cfg (dict). Ut: DataFrame med wind_speed_10m och wind_speed_100m [m/s], index i UTC.
    """
    path = wind_cache_path(cfg)
    if path.exists():
        wind = pd.read_parquet(path)
    else:
        wind = download_wind(cfg)
        DATA_DIR.mkdir(exist_ok=True)
        wind.to_parquet(path)

    check_hourly_index(wind, cfg["weather"]["start"], cfg["weather"]["end"])
    assert not wind.isna().any().any(), "vinddata innehåller NaN"
    return wind


def entsoe_client():
    """Skapar en ENTSO-E-klient med token från .env (eller miljövariabeln ENTSOE_API_TOKEN).

    In: inget. Ut: EntsoePandasClient.
    """
    load_dotenv()  # läser .env i projektmappen om den finns; skriver inte över befintliga variabler
    token = os.environ.get("ENTSOE_API_TOKEN")
    assert token, "ENTSOE_API_TOKEN saknas: lägg den i .env (committas aldrig)"
    return EntsoePandasClient(api_key=token)


def year_bounds_utc(year):
    """Första och sista+1 timme för ett år i UTC.

    In: year (int). Ut: (start, end) som tidszonsmedvetna Timestamps, end exklusive.
    """
    start = pd.Timestamp(year=year, month=1, day=1, tz="UTC")
    end = pd.Timestamp(year=year + 1, month=1, day=1, tz="UTC")
    return start, end


def to_hourly_mean(series, year):
    """Gör om en tidsserie med valfri upplösning (15 min eller 60 min) till timmedel i UTC.

    Kvartspris: timpriset är medel av fyra kvartspriser. Effekt [MW] i medel över en timme
    är samma tal som energin [MWh] under timmen.
    In: series med tidszonsmedvetet index, year (int). Ut: Series med timindex i UTC för året.
    """
    start, end = year_bounds_utc(year)
    series = series.tz_convert("UTC")
    series = series[(series.index >= start) & (series.index < end)]
    hourly = series.resample("h").mean()
    hourly.index.name = "time_utc"
    return hourly


def entsoe_cache_path(cfg, kind, year):
    """Filnamn för cachad ENTSO-E-data, t.ex. data/entsoe_spot_SE3_2024.parquet.

    In: cfg (dict), kind ('spot' eller 'wind_actual'), year (int). Ut: Path.
    """
    area = cfg["site"]["price_area"]
    return DATA_DIR / f"entsoe_{kind}_{area}_{year}.parquet"


def download_spot_prices(cfg, year):
    """Hämtar day-ahead-priser för elområdet i config och ett år från ENTSO-E.

    In: cfg (dict), year (int). Ut: Series [EUR/MWh] med ENTSO-E:s upplösning,
        tidszonsmedvetet index.
    """
    start, end = year_bounds_utc(year)
    client = entsoe_client()
    return client.query_day_ahead_prices(cfg["site"]["entsoe_area"], start=start, end=end)


def download_actual_wind_production(cfg):
    """Hämtar faktisk vindproduktion på land (psr_type B19) från ENTSO-E.

    In: cfg (dict). Ut: Series [MW, medel per period] med ENTSO-E:s upplösning.
    """
    start, end = year_bounds_utc(cfg["simulation"]["year"])
    client = entsoe_client()
    generation = client.query_generation(cfg["site"]["entsoe_area"], start=start, end=end,
                                         psr_type="B19")
    # entsoe-py ger en DataFrame; kolumnerna kan vara en nivå ('Wind Onshore') eller två
    # ('Wind Onshore', 'Actual Aggregated'). Vi vill ha den faktiska produktionen.
    if isinstance(generation.columns, pd.MultiIndex):
        generation = generation.xs("Actual Aggregated", axis=1, level=1)
    return generation["Wind Onshore"]


def load_spot_prices(cfg, year=None):
    """Day-ahead-priser S_t för elområdet i config, från cache om den finns.

    In: cfg (dict), year (int; utelämnat = simulation.year).
    Ut: Series S [EUR/MWh] med timindex i UTC (8784 timmar för 2024).
    """
    if year is None:
        year = cfg["simulation"]["year"]
    path = entsoe_cache_path(cfg, "spot", year)
    if path.exists():
        S = pd.read_parquet(path)["S"]
    else:
        S = to_hourly_mean(download_spot_prices(cfg, year), year).rename("S")
        DATA_DIR.mkdir(exist_ok=True)
        S.to_frame().to_parquet(path)

    check_hourly_index(S, f"{year}-01-01", f"{year}-12-31")
    assert not S.isna().any(), "spotpriset saknar värden för vissa timmar"
    return S


def load_actual_wind_production(cfg):
    """Faktisk vindproduktion på land i elområdet (ENTSO-E, psr_type B19), från cache om den finns.

    Används bara för att validera den simulerade timprofilen, så enstaka saknade timmar
    (NaN) tillåts; de fylls inte i.
    In: cfg (dict). Ut: Series [MWh per timme] med timindex i UTC.
    """
    year = cfg["simulation"]["year"]
    path = entsoe_cache_path(cfg, "wind_actual", year)
    if path.exists():
        actual = pd.read_parquet(path)["wind_actual"]
    else:
        actual = to_hourly_mean(download_actual_wind_production(cfg), year).rename("wind_actual")
        DATA_DIR.mkdir(exist_ok=True)
        actual.to_frame().to_parquet(path)

    # resample ger en rad per timme även där data saknas, så indexet ska vara komplett.
    check_hourly_index(actual, f"{year}-01-01", f"{year}-12-31")
    return actual
