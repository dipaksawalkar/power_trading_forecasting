"""Download the newest IEX Day-Ahead Market prices (15-minute blocks).

Run from the project folder:   python src/collect/iex.py

Before the first run, copy your history file to:  data/raw/IEX_DAM_Master.csv
Every run then downloads the last few days again (IEX revises the newest numbers)
and replaces those days in the file. Older days are not touched.
"""
import re
import time
from datetime import date, datetime, timedelta
from io import StringIO
from pathlib import Path

import pandas as pd
import requests

# ------------------------------------------------------------
# Settings
# ------------------------------------------------------------
MASTER_FILE = Path("data/raw/IEX_DAM_Master.csv")
OVERLAP_DAYS = 3                      # download the last 3 days again every run
DATE_FORMAT = "%d-%m-%Y"              # how the IEX website writes dates
URL = "https://www.iexindia.com/market-data/day-ahead-market/market-snapshot"
HEADERS = {"User-Agent": "Mozilla/5.0 (personal research project)"}

COLUMNS = ["Date", "Hour", "Time Block", "Purchase Bid (MW)", "Sell Bid (MW)",
           "MCV (MW)", "Final Scheduled Volume (MW)", "MCP (Rs/MWh)"]


# ------------------------------------------------------------
# 1. Download and read one day
# ------------------------------------------------------------
def download_day(day):
    text_day = day.strftime(DATE_FORMAT)
    query = {"interval": "ONE_FOURTH_HOUR", "dp": "SELECT_RANGE", "showGraph": "false",
             "fromDate": text_day, "toDate": text_day}
    for attempt in range(1, 4):
        try:
            reply = requests.get(URL, params=query, headers=HEADERS, timeout=60)
            reply.raise_for_status()
            break
        except Exception as error:
            print(f"    attempt {attempt} failed: {error}")
            if attempt == 3:
                raise
            time.sleep(5 * attempt)

    # find the table that has the MCP column
    try:
        tables = pd.read_html(StringIO(reply.text), flavor="lxml")
        table = next(t for t in tables if any("MCP" in str(c) for c in t.columns))
    except (ValueError, StopIteration):
        return None                                         # no price table on the page

    # match the columns by name (not by position), ignore any extra column
    keywords = {"date": "Date", "hour": "Hour", "block": "Time Block", "purchase": "Purchase Bid (MW)",
                "sell": "Sell Bid (MW)", "mcv": "MCV (MW)", "scheduled": "Final Scheduled Volume (MW)",
                "mcp": "MCP (Rs/MWh)"}
    rename = {}
    for column in table.columns:
        for word, name in keywords.items():
            if word in str(column).lower() and name not in rename.values():
                rename[column] = name
                break
    missing = [name for name in COLUMNS if name not in rename.values()]
    if missing:
        raise ValueError(f"Could not find columns {missing}. The page has: {list(table.columns)}")
    table = table[list(rename)].rename(columns=rename)[COLUMNS]

    # the Date is written only on the first row: copy it down
    table["Date"] = table["Date"].ffill()
    table["Hour"] = table["Hour"].ffill()

    # keep real 15-minute rows only (drops summary lines)
    is_block = table["Time Block"].astype(str).str.match(r"^\d\d:\d\d\s*-\s*\d\d:\d\d")
    table = table[is_block].copy()

    # the page must show the day we asked for
    shown = pd.to_datetime(table["Date"], format=DATE_FORMAT).dt.date.unique()
    if list(shown) != [day]:
        raise ValueError(f"Asked for {day} but the page shows {list(shown)}. "
                         "Check DATE_FORMAT or the URL parameters.")

    for column in COLUMNS[3:]:
        table[column] = pd.to_numeric(table[column].astype(str).str.replace(",", ""), errors="coerce")

    table["Date"] = pd.to_datetime(table["Date"], format=DATE_FORMAT).dt.strftime("%Y-%m-%d")
    table["Time Block"] = table["Time Block"].str.replace(r"\s*-\s*", " - ", regex=True)
    table["Hour"] = table["Hour"].astype(int)
    return table[COLUMNS]


# ------------------------------------------------------------
# 2. Which days do we need?
# ------------------------------------------------------------
if not MASTER_FILE.exists():
    raise SystemExit(f"Copy your history file to {MASTER_FILE} first.")

saved = pd.read_csv(MASTER_FILE)
saved["Date"] = saved["Date"].astype(str).str[:10]          # keep YYYY-MM-DD
last_saved = datetime.strptime(saved["Date"].max(), "%Y-%m-%d").date()
start = last_saved - timedelta(days=OVERLAP_DAYS)
today = date.today()
print(f"History ends {last_saved}. Downloading {start} to {today}")

new_days = []
day = start
while day <= today:
    part = download_day(day)
    if part is None:
        print(f"  {day}: no price table (not published yet), skipped")
    else:
        flag = "" if len(part) == 96 else f"   <-- WARNING: expected 96 blocks"
        print(f"  {day}: {len(part)} blocks{flag}")
        new_days.append(part)
    day += timedelta(days=1)
    time.sleep(2)                                           # be gentle with their server

# ------------------------------------------------------------
# 3. Replace those days in the master file and save
# ------------------------------------------------------------
if not new_days:
    raise SystemExit("Nothing new downloaded.")

new = pd.concat(new_days, ignore_index=True)
old = saved[~saved["Date"].isin(new["Date"].unique())]
result = pd.concat([old, new], ignore_index=True)
result = result.sort_values(["Date", "Time Block"]).reset_index(drop=True)
result.to_csv(MASTER_FILE, index=False)

print(f"\nSaved {MASTER_FILE}: {len(result):,} rows, {result['Date'].min()} to {result['Date'].max()}")
print("Duplicate blocks:", result.duplicated(["Date", "Time Block"]).sum())