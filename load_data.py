"""
Build a small SQLite database of daily air quality for three Egyptian cities.

Source: Open-Meteo Air Quality API (https://open-meteo.com/en/docs/air-quality-api),
which serves CAMS model data. These are modelled concentrations for a grid cell,
not readings from a ground sensor, so treat them as an indicator of levels and
seasonality, not as an official measurement for a specific street.

What it does:
  1. downloads hourly PM2.5, PM10 and NO2 for Cairo, Alexandria and Aswan
  2. aggregates to daily means (a day is kept only with 18+ valid hours)
  3. writes egypt_daily_air_quality.csv
  4. builds air_quality.db with the tables cities, daily_air and thresholds

Run:
    pip install -r requirements.txt
    python load_data.py
"""

from __future__ import annotations

import json
import sqlite3
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

CITIES = [
    {"city_id": 1, "city": "Cairo", "latitude": 30.0444, "longitude": 31.2357},
    {"city_id": 2, "city": "Alexandria", "latitude": 31.2001, "longitude": 29.9187},
    {"city_id": 3, "city": "Aswan", "latitude": 24.0889, "longitude": 32.8998},
]

START_DATE = "2024-01-01"
END_DATE = "2026-11-30"
TIMEZONE = "Africa/Cairo"
HOURLY_VARS = "pm2_5,pm10,nitrogen_dioxide"
MIN_HOURS_PER_DAY = 18

# WHO global air quality guidelines, 2021 update (ug/m3).
THRESHOLDS = [
    ("PM2.5", "pm2_5", 15.0, "24-hour", "WHO 2021 guideline, 24-hour mean"),
    ("PM2.5", "pm2_5", 5.0, "annual", "WHO 2021 guideline, annual mean"),
    ("PM10", "pm10", 45.0, "24-hour", "WHO 2021 guideline, 24-hour mean"),
    ("PM10", "pm10", 15.0, "annual", "WHO 2021 guideline, annual mean"),
    ("NO2", "no2", 25.0, "24-hour", "WHO 2021 guideline, 24-hour mean"),
    ("NO2", "no2", 10.0, "annual", "WHO 2021 guideline, annual mean"),
]

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT
DB_PATH = ROOT / "air_quality.db"


def fetch_city(city: dict) -> pd.DataFrame:
    params = {
        "latitude": city["latitude"],
        "longitude": city["longitude"],
        "start_date": START_DATE,
        "end_date": END_DATE,
        "hourly": HOURLY_VARS,
        "timezone": TIMEZONE,
    }
    url = "https://air-quality-api.open-meteo.com/v1/air-quality?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=120) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if "hourly" not in payload:
        raise RuntimeError(f"unexpected response for {city['city']}: {payload}")

    hourly = pd.DataFrame(payload["hourly"])
    hourly["time"] = pd.to_datetime(hourly["time"])
    hourly = hourly.rename(columns={"pm2_5": "pm2_5", "nitrogen_dioxide": "no2"})
    hourly["date"] = hourly["time"].dt.date

    # Daily means, but only for days with enough real hours behind them.
    grouped = hourly.groupby("date")
    daily = grouped.agg(
        pm2_5=("pm2_5", "mean"),
        pm10=("pm10", "mean"),
        no2=("no2", "mean"),
        hours=("pm2_5", "count"),
    ).reset_index()
    daily = daily[daily["hours"] >= MIN_HOURS_PER_DAY].drop(columns="hours")

    daily["city_id"] = city["city_id"]
    daily["date"] = pd.to_datetime(daily["date"]).dt.strftime("%Y-%m-%d")
    for column in ("pm2_5", "pm10", "no2"):
        daily[column] = daily[column].round(2)
    return daily[["city_id", "date", "pm2_5", "pm10", "no2"]]


def build_database(daily: pd.DataFrame) -> None:
    if DB_PATH.exists():
        DB_PATH.unlink()
    connection = sqlite3.connect(DB_PATH)
    try:
        connection.execute(
            """
            CREATE TABLE cities (
                city_id   INTEGER PRIMARY KEY,
                city      TEXT NOT NULL,
                latitude  REAL NOT NULL,
                longitude REAL NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE daily_air (
                city_id INTEGER NOT NULL REFERENCES cities(city_id),
                date    TEXT    NOT NULL,
                pm2_5   REAL,
                pm10    REAL,
                no2     REAL,
                PRIMARY KEY (city_id, date)
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE thresholds (
                pollutant  TEXT NOT NULL,
                column_name TEXT NOT NULL,
                limit_value REAL NOT NULL,
                basis      TEXT NOT NULL,
                source     TEXT NOT NULL
            )
            """
        )
        connection.executemany(
            "INSERT INTO cities (city_id, city, latitude, longitude) VALUES (:city_id, :city, :latitude, :longitude)",
            CITIES,
        )
        connection.executemany(
            "INSERT INTO thresholds (pollutant, column_name, limit_value, basis, source) VALUES (?, ?, ?, ?, ?)",
            THRESHOLDS,
        )
        connection.executemany(
            "INSERT INTO daily_air (city_id, date, pm2_5, pm10, no2) VALUES (?, ?, ?, ?, ?)",
            daily[["city_id", "date", "pm2_5", "pm10", "no2"]].itertuples(index=False, name=None),
        )
        connection.commit()
    finally:
        connection.close()


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    frames = []
    for city in CITIES:
        frame = fetch_city(city)
        print(f"{city['city']}: {len(frame)} days, "
              f"PM2.5 mean {frame['pm2_5'].mean():.1f} ug/m3")
        frames.append(frame)

    daily = pd.concat(frames, ignore_index=True)
    csv_path = DATA_DIR / "egypt_daily_air_quality.csv"
    daily.to_csv(csv_path, index=False)
    build_database(daily)
    print(f"wrote {csv_path} ({len(daily)} rows)")
    print(f"built {DB_PATH}")


if __name__ == "__main__":
    main()
