"""Download hourly NASA POWER weather for several places in India.

Run from the project folder:   python src/collect/nasa.py

First run : downloads everything from START_DATE until today.
Next runs : downloads only the new days (plus the last few days again, because
            NASA fills in and corrects recent values).

Files written
  data/raw/nasa_hourly_by_location.csv   every location, as downloaded (time converted to IST)
  data/interim/weather_india_hourly.csv  average of all locations, one row per hour (IST)
"""
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

# ------------------------------------------------------------
# Settings (change here only)
# ------------------------------------------------------------
START_DATE = date(2023, 4, 1)
OVERLAP_DAYS = 7                 # download the last 7 days again on every run
CHUNK_DAYS = 180                 # ask NASA for at most ~6 months at a time

# Big demand / solar / wind centres of India: name -> (latitude, longitude)
LOCATIONS = {
    "delhi": (28.61, 77.21),
    "mumbai": (19.08, 72.88),
    "kolkata": (22.57, 88.36),
    "chennai": (13.08, 80.27),
    "ahmedabad": (23.02, 72.57),
    "jaipur": (26.91, 75.79),
}

PARAMETERS = ["CLRSKY_SFC_SW_DWN", "T2M", "QV2M", "WS10M", "WS50M", "ALLSKY_SFC_UV_INDEX"]

URL = "https://power.larc.nasa.gov/api/temporal/hourly/point"
RAW_FILE = Path("data/raw/nasa_hourly_by_location.csv")
AVERAGE_FILE = Path("data/interim/weather_india_hourly.csv")
IST_OFFSET = pd.Timedelta(hours=5, minutes=30)      # India = UTC + 5:30


# ------------------------------------------------------------
# 1. Ask NASA for one location and one date range
# ------------------------------------------------------------
def download(latitude, longitude, start, end):
    query = {
        "parameters": ",".join(PARAMETERS),
        "community": "RE",
        "latitude": latitude,
        "longitude": longitude,
        "start": start.strftime("%Y%m%d"),
        "end": end.strftime("%Y%m%d"),
        "format": "JSON",
        "time-standard": "UTC",              # UTC is clear. We convert to India time ourselves
    }
    for attempt in range(1, 4):              # try up to 3 times
        try:
            reply = requests.get(URL, params=query, timeout=120)
            reply.raise_for_status()
            values = reply.json()["properties"]["parameter"]   # {"T2M": {"2023040100": 25.5, ...}, ...}
            break
        except Exception as error:
            print(f"    attempt {attempt} failed: {error}")
            if attempt == 3:
                raise
            time.sleep(5 * attempt)

    table = pd.DataFrame(values)                                    # rows = hours, columns = parameters
    table.index = pd.to_datetime(table.index, format="%Y%m%d%H")    # "2023040100" -> 2023-04-01 00:00
    table = table.replace(-999, float("nan"))                       # -999 means "no data yet"
    table = table.dropna(how="all")                                 # drop hours with nothing at all
    table.index = table.index + IST_OFFSET                          # UTC -> India time
    table.index.name = "timestamp_ist"
    return table.reset_index()


# ------------------------------------------------------------
# 2. Which days do we still need?
# ------------------------------------------------------------
if RAW_FILE.exists():
    saved = pd.read_csv(RAW_FILE, parse_dates=["timestamp_ist"])
else:
    saved = pd.DataFrame()

today = date.today()
new_parts = []

for name, (latitude, longitude) in LOCATIONS.items():
    if len(saved) and name in set(saved["location"]):
        last_saved = saved.loc[saved["location"] == name, "timestamp_ist"].max().date()
        start = max(START_DATE, last_saved - timedelta(days=OVERLAP_DAYS))
    else:
        start = START_DATE

    print(f"{name}: downloading {start} to {today}")
    while start <= today:
        end = min(start + timedelta(days=CHUNK_DAYS - 1), today)
        part = download(latitude, longitude, start, end)
        part["location"] = name
        new_parts.append(part)
        print(f"    {start} to {end}: {len(part)} hours")
        start = end + timedelta(days=1)
        time.sleep(1)                                               # be polite to the server

# ------------------------------------------------------------
# 3. Save: old rows + new rows, no duplicates (new values win)
# ------------------------------------------------------------
if not new_parts:
    print("Nothing new to download.")
    raise SystemExit

all_rows = pd.concat([saved] + new_parts, ignore_index=True)
all_rows = all_rows.drop_duplicates(subset=["location", "timestamp_ist"], keep="last")
all_rows = all_rows.sort_values(["location", "timestamp_ist"])

RAW_FILE.parent.mkdir(parents=True, exist_ok=True)
all_rows.to_csv(RAW_FILE, index=False)

# ------------------------------------------------------------
# 4. One weather table for India: the average of all locations
# ------------------------------------------------------------
india = all_rows.groupby("timestamp_ist")[PARAMETERS].mean().reset_index()
AVERAGE_FILE.parent.mkdir(parents=True, exist_ok=True)
india.to_csv(AVERAGE_FILE, index=False)

print("\nSaved:", RAW_FILE, f"({len(all_rows):,} rows)")
print("Saved:", AVERAGE_FILE, f"({len(india):,} rows)")
print("Period:", india["timestamp_ist"].min(), "to", india["timestamp_ist"].max())
print("Missing values per column:")
print(india[PARAMETERS].isna().sum())