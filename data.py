"""Hämtar indata: vind från Open-Meteo (ERA5) och pris + vindproduktion från ENTSO-E.

All data lagras med ett tidszonsmedvetet index i UTC och cachas som parquet i data/.
"""

from pathlib import Path

import pandas as pd
import requests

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


def download_wind(cfg):
    """Hämtar timvis vind på 10 m och 100 m från Open-Meteo.

    In: cfg (dict). Använder site.latitude/longitude och weather.model/start/end.
    Ut: DataFrame med kolumnerna wind_speed_10m och wind_speed_100m [m/s],
        index = timmar i UTC (tidszonsmedvetet).
    """
    params = {
        "latitude": cfg["site"]["latitude"],
        "longitude": cfg["site"]["longitude"],
        "start_date": cfg["weather"]["start"],
        "end_date": cfg["weather"]["end"],
        "hourly": "wind_speed_10m,wind_speed_100m",
        "models": cfg["weather"]["model"],  # era5
        "wind_speed_unit": "ms",            # standard är km/h
        "timezone": "GMT",                  # tidsstämplar i UTC
    }
    response = requests.get(OPEN_METEO_URL, params=params, timeout=120)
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


def load_spot_prices(cfg):
    """Day-ahead-priser S_t för elområdet i config, år simulation.year (fas 3).

    In: cfg (dict). Ut: Series S [EUR/MWh] med timindex i UTC.
    """
    raise NotImplementedError("Fas 3")


def load_actual_wind_production(cfg):
    """Faktisk vindproduktion på land i elområdet (ENTSO-E, psr_type B19), fas 3.

    In: cfg (dict). Ut: Series [MWh per timme] med timindex i UTC.
    """
    raise NotImplementedError("Fas 3")
