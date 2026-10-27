import pandas as pd
import matplotlib.pyplot as plt
import mlflow
from src.db import TABLE_NAME, engine

mlflow.set_tracking_uri("sqlite:///mlflow.db")   # same place your MLflow UI reads from
mlflow.set_experiment("dam_eda")                 # experiment name (created if missing)
mlflow.start_run(run_name="eda")                 # everything below goes into this run
# ------------------------------------------------------------
# 1. Read the data from MySQL
# ------------------------------------------------------------
df = pd.read_sql(f"SELECT * FROM {TABLE_NAME}", engine, parse_dates=["timestamp"])

# ------------------------------------------------------------
# 1b. Data quality: missing values, duplicates, outliers
# ------------------------------------------------------------

# Missing values in each column
missing = df.isna().sum()
missing_percent = (missing / len(df) * 100).round(2)
print("Missing values:")
print(pd.DataFrame({"missing": missing, "percent": missing_percent})[missing > 0])
for column in missing[missing > 0].index:
    mlflow.log_metric("missing_" + column, missing[column])

if missing.sum() > 0:
    missing_percent[missing > 0].plot(kind="bar", title="Missing values (%)")
    plt.ylabel("% of rows")
    mlflow.log_figure(plt.gcf(), "missing_values.png")
    plt.show()

# Missing 15-minute blocks (gaps in time)
all_times = pd.date_range(df["timestamp"].min(), df["timestamp"].max(), freq="15min")
missing_times = all_times.difference(pd.DatetimeIndex(df["timestamp"]))
missing_days = pd.Series(missing_times.normalize()).value_counts().sort_index()
print("Missing 15-minute blocks:", len(missing_times))
print("Days with missing blocks (blocks missing per day):")
print(missing_days)
mlflow.log_metric("missing_15min_blocks", len(missing_times))
mlflow.log_metric("days_with_missing_blocks", len(missing_days))

# Duplicates
duplicate_timestamps = df["timestamp"].duplicated().sum()
duplicate_rows = df.duplicated().sum()
print("Duplicate timestamps:", duplicate_timestamps)
print("Duplicate rows      :", duplicate_rows)
mlflow.log_metric("duplicate_timestamps", duplicate_timestamps)
mlflow.log_metric("duplicate_rows", duplicate_rows)

# Outliers (IQR rule: outside Q1 - 1.5*IQR and Q3 + 1.5*IQR)
check_columns = ["mcp_rs_mwh", "purchase_bid_mw", "sell_bid_mw", "mcv_mw", "t2m", "qv2m", "ws10m", "ws50m"]
print("Outliers (IQR rule):")
for column in check_columns:
    q1 = df[column].quantile(0.25)
    q3 = df[column].quantile(0.75)
    iqr = q3 - q1
    low = q1 - 1.5 * iqr
    high = q3 + 1.5 * iqr
    count = ((df[column] < low) | (df[column] > high)).sum()
    print(f"  {column:16} below {low:10.1f} or above {high:10.1f} -> {count} rows ({count / len(df) * 100:.2f}%)")
    mlflow.log_metric("outliers_" + column, count)

# Impossible values
print("Negative prices:", (df["mcp_rs_mwh"] < 0).sum())
print("Rows where cleared volume is more than the sell bid:", (df["mcv_mw"] > df["sell_bid_mw"] + 0.01).sum())

# Box plots: the dots outside the box are the outliers
df[check_columns].plot(kind="box", subplots=True, layout=(2, 4), figsize=(14, 6), title="Box plots")
mlflow.log_figure(plt.gcf(), "outlier_boxplots.png")
plt.show()

# How the price is spread
df["mcp_rs_mwh"].plot(kind="hist", bins=60, figsize=(8, 4), title="Price distribution")
plt.xlabel("Rs/MWh")
mlflow.log_figure(plt.gcf(), "price_distribution.png")
plt.show()

# ------------------------------------------------------------
# 2. Make time columns
# ------------------------------------------------------------
df["year"] = df["timestamp"].dt.year
df["month"] = df["timestamp"].dt.month
df["year_month"] = df["timestamp"].dt.to_period("M").astype(str)
df["date"] = df["timestamp"].dt.date
df["day_name"] = df["timestamp"].dt.day_name()
df["hour"] = df["timestamp"].dt.hour
df["weekend"] = df["timestamp"].dt.dayofweek >= 5

# ------------------------------------------------------------
# 3. Overview
# ------------------------------------------------------------
print(df.shape)
print(df["mcp_rs_mwh"].describe())
print("Blocks at the price cap (10000):", (df["mcp_rs_mwh"] >= 10000).mean() * 100, "%")

# ------------------------------------------------------------
# 4. Averages (tables)
# ------------------------------------------------------------
price_by_year = df.groupby("year")["mcp_rs_mwh"].mean()
price_by_month = df.groupby("month")["mcp_rs_mwh"].mean()
price_by_year_month = df.groupby("year_month")["mcp_rs_mwh"].mean()
price_by_day = df.groupby("date")["mcp_rs_mwh"].mean()
price_by_weekday = df.groupby("day_name")["mcp_rs_mwh"].mean()
price_by_hour = df.groupby("hour")["mcp_rs_mwh"].mean()

mlflow.log_metric("average_price", df["mcp_rs_mwh"].mean())
mlflow.log_metric("max_price", df["mcp_rs_mwh"].max())
mlflow.log_metric("min_price", df["mcp_rs_mwh"].min())
mlflow.log_metric("blocks_at_price_cap", (df["mcp_rs_mwh"] >= 10000).mean() * 100)
mlflow.log_metric("blocks_with_no_weather", df["t2m"].isna().mean() * 100)

mlflow.set_tag("stage", "eda")  
print(price_by_year)
print(price_by_month)
print(price_by_weekday)
print(price_by_hour)
print("Most expensive days:")
print(price_by_day.nlargest(5))
mlflow.log_metric("most_expensive_day", price_by_day.max())

print("Cheapest days:")
print(price_by_day.nsmallest(5))
mlflow.log_metric("cheapest_day", price_by_day.min())

# ------------------------------------------------------------
# 5. Graphs
# ------------------------------------------------------------

# Daily average price and its 30-day average
plt.figure(figsize=(12, 4))
plt.plot(price_by_day, alpha=0.4, label="Daily average")
plt.plot(price_by_day.rolling(30).mean(), color="red", label="30-day average")
plt.title("Daily average price")
plt.ylabel("Rs/MWh")
plt.legend()
mlflow.log_figure(plt.gcf(), "daily_average_price.png")
plt.show()

# Average price for each year
price_by_year.plot(kind="bar", title="Average price by year")
plt.ylabel("Rs/MWh")
mlflow.log_figure(plt.gcf(), "average_price_by_year.png")
plt.show()
# Average price for each month
price_by_year_month.plot(figsize=(12, 4), marker="o", title="Average price by month")
plt.xticks(rotation=90)
plt.ylabel("Rs/MWh")
mlflow.log_figure(plt.gcf(), "average_price_by_month.png")
plt.show()

# Same month in different years (one line per year)
df.groupby(["month", "year"])["mcp_rs_mwh"].mean().unstack().plot(marker="o", title="Average price by month of year")
plt.ylabel("Rs/MWh")
mlflow.log_figure(plt.gcf(), "average_price_by_month_of_year.png")
plt.show()

# Average price for each day of the week
days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
price_by_weekday.reindex(days).plot(kind="bar", title="Average price by day of week")
plt.ylabel("Rs/MWh")
mlflow.log_figure(plt.gcf(), "average_price_by_day_of_week.png")
plt.show()

# Average price for each hour: weekday and weekend
df.groupby(["hour", "weekend"])["mcp_rs_mwh"].mean().unstack().plot(title="Average price by hour")
plt.legend(["Weekday", "Weekend"])
plt.ylabel("Rs/MWh")
mlflow.log_figure(plt.gcf(), "average_price_by_hour.png")
plt.show()

# Average price for each hour: every year
df.groupby(["hour", "year"])["mcp_rs_mwh"].mean().unstack().plot(title="Average price by hour, each year")
plt.ylabel("Rs/MWh")
mlflow.log_figure(plt.gcf(), "average_price_by_hour_each_year.png")
plt.show()

# Heatmap: hour of day (up) and month (across)
heat = df.pivot_table(index="hour", columns="month", values="mcp_rs_mwh", aggfunc="mean")
plt.imshow(heat, aspect="auto", cmap="YlOrRd", origin="lower")
plt.colorbar(label="Rs/MWh")
plt.xticks(range(12), range(1, 13))
plt.xlabel("Month")
plt.ylabel("Hour")
plt.title("Average price: hour vs month")
mlflow.log_figure(plt.gcf(), "average_price_heatmap_hour_month.png")
plt.show()

# Volatility: how much does the price move inside a day?
daily_std = df.groupby("date")["mcp_rs_mwh"].std()
daily_std.rolling(30).mean().plot(figsize=(12, 4), title="Price volatility (30-day average of daily std)")
plt.ylabel("Rs/MWh")
mlflow.log_figure(plt.gcf(), "price_volatility.png")
plt.show()

# How often is the price at the cap?
df["at_cap"] = df["mcp_rs_mwh"] >= 10000
(df.groupby("year_month")["at_cap"].mean() * 100).plot(kind="bar", figsize=(12, 4), title="Blocks at the price cap")
plt.ylabel("% of blocks")
mlflow.log_figure(plt.gcf(), "blocks_at_price_cap.png")
plt.show()

# Demand and supply by month
df.groupby("year_month")[["purchase_bid_mw", "sell_bid_mw", "mcv_mw"]].mean().plot(figsize=(12, 4), title="Purchase bid, sell bid, cleared volume")
plt.xticks(rotation=90)
plt.ylabel("MW")
mlflow.log_figure(plt.gcf(), "demand_supply_by_month.png")
plt.show()

# Temperature and price by month
monthly = df.groupby("year_month")[["mcp_rs_mwh", "t2m"]].mean()
fig, ax1 = plt.subplots(figsize=(12, 4))
ax1.plot(monthly["mcp_rs_mwh"], color="blue")
ax1.set_ylabel("Price (Rs/MWh)", color="blue")
ax2 = ax1.twinx()
ax2.plot(monthly["t2m"], color="red")
ax2.set_ylabel("Temperature (C)", color="red")
ax1.set_title("Monthly price and temperature")
ax1.tick_params(axis="x", rotation=90)
mlflow.log_figure(plt.gcf(), "monthly_price_temperature.png")
plt.show()

# ------------------------------------------------------------
# 6. What moves with the price? (-1 to +1)
# ------------------------------------------------------------
columns = ["purchase_bid_mw", "sell_bid_mw", "mcv_mw", "clrsky_sfc_sw_dwn", "t2m", "qv2m", "ws10m", "ws50m", "allsky_sfc_uv_index"]
correlation = df[columns + ["mcp_rs_mwh"]].corr()["mcp_rs_mwh"].drop("mcp_rs_mwh")
print(correlation.sort_values())

correlation.sort_values().plot(kind="barh", title="Correlation with price")
mlflow.log_figure(plt.gcf(), "correlation_with_price.png")
plt.show()

# Does the price of earlier days predict today's price?
autocorr_1 = price_by_day.autocorr(lag=1)
autocorr_7 = price_by_day.autocorr(lag=7)
print("1 day  :", autocorr_1)
print("7 days :", autocorr_7)
mlflow.log_metric("autocorr_1_day", autocorr_1)
mlflow.log_metric("autocorr_7_days", autocorr_7)

mlflow.log_artifact(__file__, "source_code")       # saves a copy of this script

mlflow.end_run()