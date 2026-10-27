"""Check the data in MySQL before it is used for anything else.

Run from the project folder:   python src/validate/checks.py

FAIL = something is wrong, the script exits with an error and the pipeline must stop.
WARN = worth knowing, but the pipeline can continue.
"""
import os
import sys
from datetime import date, timedelta

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

TABLE = "market_weather_15min"
PRICE_CAP = 10000            # IEX maximum price, Rs/MWh
MAX_MISSING_WEATHER = 2.0    # warn if more than 2 % of blocks have no weather


def run_checks(df, today=None):
    """Return a list of (level, message). df needs columns: timestamp, mcp_rs_mwh, t2m."""
    today = today or date.today()
    results = []
    df = df.copy()
    df["day"] = df["timestamp"].dt.date

    # 1. Is the data fresh? (IEX publishes tomorrow's prices today, so the last day should be today or later)
    last_day = df["day"].max()
    if last_day < today:
        results.append(("FAIL", f"Newest day is {last_day}, expected at least {today}. Run iex.py and to_database.py."))
    else:
        results.append(("OK", f"Newest day is {last_day}"))

    # 2. Prices: none missing, none below 0, none above the cap
    missing_price = int(df["mcp_rs_mwh"].isna().sum())
    results.append(("FAIL" if missing_price else "OK", f"Blocks without a price: {missing_price}"))
    below = int((df["mcp_rs_mwh"] < 0).sum())
    above = int((df["mcp_rs_mwh"] > PRICE_CAP).sum())
    results.append(("FAIL" if below or above else "OK", f"Prices below 0: {below}, above {PRICE_CAP}: {above}"))

    # 3. Duplicate timestamps
    duplicates = int(df["timestamp"].duplicated().sum())
    results.append(("FAIL" if duplicates else "OK", f"Duplicate timestamps: {duplicates}"))

    # 4. Every day should have 96 blocks (the latest day is allowed to be unfinished)
    per_day = df.groupby("day").size()
    wrong = per_day[(per_day != 96) & (per_day.index != last_day)]
    if len(wrong):
        results.append(("FAIL", f"Days without 96 blocks: {dict(list(wrong.items())[:5])}"))
    else:
        results.append(("OK", "Every day has 96 blocks"))

    # 5. Missing whole days between the first and the last date
    all_days = pd.date_range(df["day"].min(), last_day).date
    missing_days = sorted(set(all_days) - set(per_day.index))
    if missing_days:
        results.append(("WARN", f"{len(missing_days)} whole days missing, for example {[str(d) for d in missing_days[:4]]}"))
    else:
        results.append(("OK", "No whole days missing"))

    # 6. Weather
    share = df["t2m"].isna().mean() * 100
    results.append(("WARN" if share > MAX_MISSING_WEATHER else "OK", f"Blocks without weather: {share:.2f} %"))

    # 7. The price should not be one frozen number (a stuck download)
    recent = df[df["day"] > last_day - timedelta(days=3)]["mcp_rs_mwh"]
    if len(recent) > 1 and recent.nunique() == 1:
        results.append(("FAIL", "Prices of the last 3 days are all the same number"))

    return results


if __name__ == "__main__":
    load_dotenv()
    engine = create_engine(URL.create(
        "mysql+pymysql",
        username=os.getenv("MYSQL_USER"),
        password=os.getenv("MYSQL_PASSWORD"),
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        database=os.getenv("MYSQL_DATABASE"),
    ))
    data = pd.read_sql(f"SELECT timestamp, mcp_rs_mwh, t2m FROM {TABLE}", engine, parse_dates=["timestamp"])
    print(f"Checking {len(data):,} rows from table {TABLE}\n")

    results = run_checks(data)
    for level, message in results:
        print(f"[{level:<4}] {message}")

    if any(level == "FAIL" for level, _ in results):
        print("\nCHECKS FAILED. Do not use this data until it is fixed.")
        sys.exit(1)
    print("\nChecks passed.")