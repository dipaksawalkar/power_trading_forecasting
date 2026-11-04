"""Website for the IEX day-ahead price forecast.   Run from the project folder:   streamlit run app.py

Pages: Outlook, Price patterns, Accuracy, Models, Goals and savings, How it works.
Reads: table forecast_daily, table clean_data, data/processed/rolling_compare.csv, models/best_daily.joblib
"""
from datetime import date
from pathlib import Path

import altair as alt
import joblib
import numpy as np
import pandas as pd
import streamlit as st
from sqlalchemy import inspect, text

from src.db import CLEAN_TABLE, engine
from src.features.daily_features import load_days
from src.models.metrics import mape

st.set_page_config(page_title="Power price outlook | IEX India", page_icon="⚡", layout="wide")

INK, SKY, CHEAP, TYPICAL, DEAR, MUTED = "#0E1B2C", "#1F6F8B", "#1E9E8A", "#8EA3B8", "#E8833A", "#5B6B7C"
BASELINE_COLOR = "#B7C2CE"

# ------------------------------------------------------------
# Look
# ------------------------------------------------------------
st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500;12..96,700&family=Instrument+Sans:wght@400;500;600&display=swap');
html, body, .stApp, .stApp p, .stApp li, .stApp label, .stApp button, .stApp [data-testid="stMarkdownContainer"],
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stDataFrame"] {{ font-family: 'Instrument Sans', system-ui, sans-serif; }}
h1, h2, h3, .hero, .big {{ font-family: 'Bricolage Grotesque', 'Instrument Sans', sans-serif !important; color: {INK}; letter-spacing: -0.01em; }}
[data-testid="stToolbar"], footer {{ display: none; }}
.block-container {{ padding-top: 2.2rem; max-width: 1180px; }}
[data-testid="stSidebar"] {{ background: {INK}; }}
[data-testid="stSidebar"] * {{ color: #E6EDF4; }}
[data-testid="stSidebar"] [role="radiogroup"] label {{ padding: 6px 0; font-size: 1.02rem; }}
.brand {{ font-family: 'Bricolage Grotesque', sans-serif; font-size: 1.5rem; font-weight: 700; line-height: 1.15; margin-bottom: 4px; }}
.brand-sub {{ color: #9DB0C4 !important; font-size: .86rem; margin-bottom: 22px; }}
.hero {{ font-size: 2.7rem; font-weight: 700; line-height: 1.1; margin: 4px 0 10px; max-width: 880px; }}
.lede {{ font-size: 1.12rem; color: {MUTED}; max-width: 760px; line-height: 1.55; margin-bottom: 22px; }}
.card {{ background: #fff; border-radius: 14px; padding: 16px 18px; border: 1px solid #DCE4EC; height: 100%; }}
.card .k {{ color: {MUTED}; font-size: .9rem; }}
.card .big {{ font-size: 2rem; font-weight: 700; line-height: 1.15; margin: 2px 0; }}
.card .s {{ color: {MUTED}; font-size: .88rem; line-height: 1.4; }}
.tiles {{ display: grid; grid-template-columns: repeat(7, 1fr); gap: 10px; margin: 6px 0 18px; }}
.tile {{ background: #fff; border-radius: 12px; padding: 12px 10px 12px; border: 1px solid #DCE4EC; border-top: 7px solid {TYPICAL}; text-align: center; }}
.tile.cheap {{ border-top-color: {CHEAP}; }} .tile.dear {{ border-top-color: {DEAR}; }}
.tile .d {{ font-weight: 600; }} .tile .n {{ color: {MUTED}; font-size: .82rem; }}
.tile .p {{ font-family: 'Bricolage Grotesque', sans-serif; font-size: 1.45rem; font-weight: 700; margin: 6px 0 0; }}
.tile .r {{ color: {MUTED}; font-size: .76rem; }}
.tile .l {{ font-size: .82rem; font-weight: 600; margin-top: 6px; }}
.tile.cheap .l {{ color: {CHEAP}; }} .tile.dear .l {{ color: #C4631F; }}
.pill {{ display: inline-block; padding: 3px 10px; border-radius: 99px; font-size: .82rem; font-weight: 600; }}
.pill.met {{ background: #D9F2EC; color: #0F6B5C; }} .pill.part {{ background: #FCE9D4; color: #9A4B10; }}
.pill.no {{ background: #F8DADA; color: #A12B2B; }} .pill.na {{ background: #E3E8EE; color: #46586B; }}
.flow {{ display: grid; grid-template-columns: repeat(6, 1fr); gap: 8px; margin: 10px 0 16px; }}
.step {{ background: #fff; border: 1px solid #DCE4EC; border-radius: 12px; padding: 12px; font-size: .88rem; line-height: 1.35; }}
.step b {{ display: block; font-family: 'Bricolage Grotesque', sans-serif; font-size: 1rem; margin-bottom: 4px; }}
.note {{ background: #fff; border-left: 5px solid {SKY}; border-radius: 8px; padding: 12px 16px; color: {INK}; margin: 8px 0 16px; }}
@media (max-width: 900px) {{ .tiles {{ grid-template-columns: repeat(2, 1fr); }} .flow {{ grid-template-columns: repeat(2, 1fr); }} .hero {{ font-size: 2rem; }} }}
</style>
""", unsafe_allow_html=True)


def money(x):
    return f"₹{x:,.0f}"


def card(label, big, small=""):
    return f'<div class="card"><div class="k">{label}</div><div class="big">{big}</div><div class="s">{small}</div></div>'


def pill(kind, label):
    return f'<span class="pill {kind}">{label}</span>'


# ------------------------------------------------------------
# Data (cached for 10 minutes)
# ------------------------------------------------------------
@st.cache_data(ttl=600)
def get_days():
    return load_days()


@st.cache_data(ttl=600)
def get_forecasts():
    if not inspect(engine).has_table("forecast_daily"):
        return pd.DataFrame()
    return pd.read_sql("SELECT * FROM forecast_daily", engine, parse_dates=["origin_date", "date"])


@st.cache_data(ttl=600)
def get_blocks(start):
    query = text(f"SELECT timestamp, mcp_rs_mwh FROM {CLEAN_TABLE} WHERE timestamp >= :start")
    return pd.read_sql(query, engine, params={"start": start}, parse_dates=["timestamp"])


@st.cache_data(ttl=600)
def get_test():
    file = Path("data/processed/rolling_compare.csv")
    return pd.read_csv(file, parse_dates=["day"]) if file.exists() else pd.DataFrame()


@st.cache_resource(ttl=600)
def get_model():
    file = Path("models/best_daily.joblib")
    if not file.exists():
        return {}
    saved = joblib.load(file)
    saved["trained_on"] = pd.Timestamp(file.stat().st_mtime, unit="s").date()
    return saved


days, forecasts, test, saved = get_days(), get_forecasts(), get_test(), get_model()
best = saved.get("name", "random_forest")
NAMES = {"random_forest": "Random forest", "extra_trees": "Extra trees", "lightgbm": "LightGBM", "hist_gb": "Gradient boosting",
         "svr": "Support vector regression", "ridge": "Ridge (straight-line)", "same_day_N_days_ago": "Simple guess"}


def scores(frame, column):
    error = (frame["actual"] - frame[column]).abs()
    return {"MAE": error.mean(), "MAPE": mape(frame["actual"], frame[column]), "WAPE": error.sum() / frame["actual"].sum() * 100}


def error_ranges():
    """Where the real price usually lands compared with the forecast (10% to 90% of past cases), per forecast day."""
    out = {}
    for h, g in test.groupby("days_ahead"):
        ratio = (g["actual"] / g[best]).replace([np.inf, -np.inf], np.nan).dropna()
        out[h] = (ratio.quantile(0.1), ratio.quantile(0.9))
    return out


def need_test():
    if test.empty:
        st.warning("No test results yet. Run:  python -m src.models.compare_models")
        st.stop()


# ------------------------------------------------------------
# Sidebar
# ------------------------------------------------------------
with st.sidebar:
    st.markdown('<div class="brand">Power price outlook</div><div class="brand-sub">IEX India day-ahead market</div>', unsafe_allow_html=True)
    page = st.radio("Go to", ["Outlook", "Price patterns", "Accuracy", "Models", "Goals and savings", "How it works"], label_visibility="collapsed")
    st.markdown("---")
    last_day = days["price"].last_valid_index()
    age = (pd.Timestamp(date.today()) - last_day).days
    st.markdown(f"Data up to **{last_day:%d %b %Y}**")
    st.markdown("🟢 Up to date" if age <= 1 else f"🟠 {age} days old. Run run_daily.py")


# ------------------------------------------------------------
# Page 1: Outlook
# ------------------------------------------------------------
def page_outlook():
    if forecasts.empty:
        st.warning("No forecast yet. Run:  python run_daily.py")
        return
    origin = forecasts["origin_date"].max()
    latest = forecasts[forecasts["origin_date"] == origin].sort_values("date").reset_index(drop=True)
    price = latest["forecast_avg_price_rs_mwh"]
    recent = days["price"].dropna().loc[:origin].tail(90)
    last_week = recent.tail(7).mean()
    first = latest.iloc[0]
    change = (first["forecast_avg_price_rs_mwh"] / last_week - 1) * 100
    direction = "about the same as" if abs(change) < 3 else (f"{abs(change):.0f}% higher than" if change > 0 else f"{abs(change):.0f}% lower than")

    when = "Tomorrow" if first["date"].date() == date.today() + pd.Timedelta(days=1) else f'{first["date"]:%A %d %b}'
    st.markdown(f'<div class="hero">{when}: expect about {money(first["forecast_avg_price_rs_mwh"])} per MWh</div>', unsafe_allow_html=True)
    cheapest, dearest = latest.loc[price.idxmin()], latest.loc[price.idxmax()]
    st.markdown(f'<div class="lede">That is {direction} last week\'s average of {money(last_week)}. '
                f'Over the next 7 days, {cheapest["date"]:%A} looks cheapest ({money(cheapest["forecast_avg_price_rs_mwh"])}) '
                f'and {dearest["date"]:%A} dearest ({money(dearest["forecast_avg_price_rs_mwh"])}). '
                f'Made on {origin:%d %b %Y} with the {NAMES.get(best, best).lower()} model.</div>', unsafe_allow_html=True)

    ranges = error_ranges() if not test.empty else {}
    low_cut, high_cut = recent.quantile(1 / 3), recent.quantile(2 / 3)
    tiles = ""
    for _, row in latest.iterrows():
        p, h = row["forecast_avg_price_rs_mwh"], int(row["days_ahead"])
        kind, label = ("cheap", "Cheaper than usual") if p <= low_cut else (("dear", "Dearer than usual") if p >= high_cut else ("", "Typical"))
        rng = f'{money(p * ranges[h][0])} to {money(p * ranges[h][1])}' if h in ranges else ""
        tiles += (f'<div class="tile {kind}"><div class="d">{row["date"]:%a}</div><div class="n">{row["date"]:%d %b}</div>'
                  f'<div class="p">{money(p)}</div><div class="r">likely {rng}</div><div class="l">{label}</div></div>')
    st.markdown(f'<div class="tiles">{tiles}</div>', unsafe_allow_html=True)
    st.caption("Prices are the day's average in ₹ per MWh. \"Cheaper / dearer than usual\" compares with the last 90 days. "
               "\"Likely\" is the range where the real price landed in 8 of 10 past cases at that distance.")

    history = days["price"].dropna().loc[origin - pd.Timedelta(days=45):origin].reset_index()
    history.columns = ["date", "price"]
    history["series"] = "Real price"
    line = latest[["date", "forecast_avg_price_rs_mwh"]].rename(columns={"forecast_avg_price_rs_mwh": "price"})
    line["series"] = "Forecast"
    bridge = pd.DataFrame({"date": [history["date"].iloc[-1]], "price": [history["price"].iloc[-1]], "series": ["Forecast"]})
    data = pd.concat([history, bridge, line])
    colors = alt.Scale(domain=["Real price", "Forecast"], range=[SKY, DEAR])
    layers = [alt.Chart(data).mark_line(point=True, strokeWidth=2.5).encode(
        x=alt.X("date:T", title=None), y=alt.Y("price:Q", title="Average price (₹ per MWh)"),
        color=alt.Color("series:N", title=None, scale=colors),
        tooltip=["date:T", "series:N", alt.Tooltip("price:Q", format=",.0f")])]
    if ranges:
        band = latest[["date", "days_ahead", "forecast_avg_price_rs_mwh"]].copy()
        band["low"] = [p * ranges[int(h)][0] for p, h in zip(band["forecast_avg_price_rs_mwh"], band["days_ahead"])]
        band["high"] = [p * ranges[int(h)][1] for p, h in zip(band["forecast_avg_price_rs_mwh"], band["days_ahead"])]
        layers.insert(0, alt.Chart(band).mark_area(opacity=0.18, color=DEAR).encode(x="date:T", y="low:Q", y2="high:Q"))
    st.altair_chart(alt.layer(*layers).properties(height=360), width="stretch")
    st.markdown('<div class="note"><b>How to read this.</b> The orange line is the forecast and the shaded band is the likely range. '
                'The band widens further ahead because the future is less certain. Use days 1 to 3 for firm plans and days 4 to 7 as a guide.</div>',
                unsafe_allow_html=True)


# ------------------------------------------------------------
# Page 2: Price patterns
# ------------------------------------------------------------
def page_patterns():
    st.markdown('<div class="hero">How electricity prices behave</div>', unsafe_allow_html=True)
    st.markdown('<div class="lede">Prices on the exchange follow clear rhythms: they dip when the sun is strong and rise in the evening. '
                'The forecast learns these rhythms and adjusts them to the latest conditions.</div>', unsafe_allow_html=True)
    blocks = get_blocks(str(days["price"].last_valid_index().date() - pd.Timedelta(days=180)))
    blocks["hour"] = blocks["timestamp"].dt.hour
    blocks["weekday"] = blocks["timestamp"].dt.day_name().str[:3]
    grid = blocks.groupby(["weekday", "hour"])["mcp_rs_mwh"].mean().reset_index()
    order = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    st.subheader("When is power cheap? (last 6 months)")
    st.altair_chart(alt.Chart(grid).mark_rect().encode(
        x=alt.X("hour:O", title="Hour of the day"), y=alt.Y("weekday:O", sort=order, title=None),
        color=alt.Color("mcp_rs_mwh:Q", title="₹ per MWh", scale=alt.Scale(scheme="tealblues", reverse=False)),
        tooltip=["weekday", "hour", alt.Tooltip("mcp_rs_mwh:Q", format=",.0f", title="Average ₹ per MWh")]).properties(height=260), width="stretch")
    midday = blocks[blocks["hour"].between(11, 14)]["mcp_rs_mwh"].mean()
    evening = blocks[blocks["hour"].between(18, 21)]["mcp_rs_mwh"].mean()
    st.markdown(f'<div class="note">Midday (11:00 to 15:00) averages <b>{money(midday)}</b>, the evening (18:00 to 22:00) <b>{money(evening)}</b>. '
                'Solar output pushes midday prices down. This is why shifting flexible demand to the cheap hours pays.</div>', unsafe_allow_html=True)

    left, right = st.columns(2)
    with left:
        st.subheader("Average price by month")
        monthly = days["price"].dropna().resample("MS").mean().reset_index()
        monthly.columns = ["month", "price"]
        st.altair_chart(alt.Chart(monthly).mark_area(line={"color": SKY}, color=SKY, opacity=0.2).encode(
            x=alt.X("month:T", title=None), y=alt.Y("price:Q", title="₹ per MWh"),
            tooltip=["month:T", alt.Tooltip("price:Q", format=",.0f")]).properties(height=280), width="stretch")
    with right:
        st.subheader("How often the price hits the ₹10,000 cap")
        cap = (days["cap_share"].dropna().resample("MS").mean() * 100).reset_index()
        cap.columns = ["month", "share"]
        st.altair_chart(alt.Chart(cap).mark_bar(color=DEAR).encode(
            x=alt.X("month:T", title=None), y=alt.Y("share:Q", title="% of 15-minute slots"),
            tooltip=["month:T", alt.Tooltip("share:Q", format=".1f")]).properties(height=280), width="stretch")
    st.caption("The exchange limits the price to ₹10,000 per MWh. In tight months many slots sit at that limit, which makes prices hard to predict.")

    st.subheader("Does the weather matter?")
    weather = {"clrsky": "Sunshine", "t2m": "Temperature", "ws10m": "Wind speed", "qv2m": "Humidity"}
    corr = pd.DataFrame({"Weather": list(weather.values()),
                         "Link with price": [days["price"].corr(days[c]) for c in weather]})
    c1, c2 = st.columns([1, 1])
    with c1:
        st.altair_chart(alt.Chart(corr).mark_bar().encode(
            x=alt.X("Link with price:Q", scale=alt.Scale(domain=[-1, 1]), title="Link with daily price (-1 to +1)"), y=alt.Y("Weather:N", sort="-x", title=None),
            color=alt.condition(alt.datum["Link with price"] > 0, alt.value(DEAR), alt.value(SKY)),
            tooltip=["Weather", alt.Tooltip("Link with price:Q", format=".2f")]).properties(height=220), width="stretch")
    with c2:
        sample = days[["price", "clrsky"]].dropna()
        st.altair_chart(alt.Chart(sample).mark_circle(opacity=0.35, color=SKY, size=28).encode(
            x=alt.X("clrsky:Q", title="Sunshine (clear-sky solar energy)", scale=alt.Scale(zero=False)), y=alt.Y("price:Q", title="Daily price (₹ per MWh)"),
            tooltip=[alt.Tooltip("price:Q", format=",.0f")]).properties(height=220), width="stretch")
    st.caption("A link near +1 means the price rises with it, near -1 means it falls, near 0 means little relation. "
               "Weather helps, but the biggest driver is recent prices and the day of the week.")


# ------------------------------------------------------------
# Page 3: Accuracy
# ------------------------------------------------------------
def page_accuracy():
    need_test()
    st.markdown('<div class="hero">How accurate is the forecast?</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="lede">We tested the model the honest way. Every week it was rebuilt using only older data, then forecast the next week, '
                f'repeated over the last {test["day"].nunique()} days. The comparison is a simple guess: the price on the same weekday a few days earlier.</div>', unsafe_allow_html=True)
    by_day = pd.DataFrame({h: {**{f"m_{k}": v for k, v in scores(g, best).items()}, **{f"b_{k}": v for k, v in scores(g, "same_day_N_days_ago").items()}}
                           for h, g in test.groupby("days_ahead")}).T
    overall_m, overall_b = scores(test, best), scores(test, "same_day_N_days_ago")
    c1, c2, c3, c4 = st.columns(4)
    c1.markdown(card("Tomorrow's typical miss", money(by_day.loc[1, "m_MAE"]), f"about {by_day.loc[1, 'm_WAPE']:.0f}% of the price"), unsafe_allow_html=True)
    c2.markdown(card("A week ahead, typical miss", money(by_day.loc[7, "m_MAE"]), f"about {by_day.loc[7, 'm_WAPE']:.0f}% of the price"), unsafe_allow_html=True)
    c3.markdown(card("Better than a simple guess", f"{(1 - overall_m['MAE'] / overall_b['MAE']) * 100:.0f}%", "lower average miss over all 7 days"), unsafe_allow_html=True)
    c4.markdown(card("Better on every day?", "Yes" if (by_day["m_MAE"] < by_day["b_MAE"]).all() else "Not all", "model against the simple guess, days 1 to 7"), unsafe_allow_html=True)

    st.subheader("Miss by how far ahead we look")
    long = by_day.reset_index().rename(columns={"index": "Days ahead"})[["Days ahead", "m_MAE", "b_MAE"]]
    long = long.melt("Days ahead", var_name="who", value_name="miss")
    long["who"] = long["who"].map({"m_MAE": "Our model", "b_MAE": "Simple guess"})
    st.altair_chart(alt.Chart(long).mark_bar().encode(
        x=alt.X("Days ahead:O", title="Days ahead"), y=alt.Y("miss:Q", title="Average miss (₹ per MWh), lower is better"),
        xOffset="who:N", color=alt.Color("who:N", title=None, scale=alt.Scale(domain=["Our model", "Simple guess"], range=[SKY, BASELINE_COLOR])),
        tooltip=["Days ahead", "who", alt.Tooltip("miss:Q", format=",.0f")]).properties(height=300), width="stretch")

    show = by_day.rename(columns={"m_MAE": "Model miss (₹)", "b_MAE": "Simple guess miss (₹)", "m_MAPE": "Model MAPE %", "b_MAPE": "Simple guess MAPE %", "m_WAPE": "Model WAPE %"})
    show.index.name = "Days ahead"
    st.dataframe(show[["Model miss (₹)", "Simple guess miss (₹)", "Model MAPE %", "Simple guess MAPE %", "Model WAPE %"]].round(1), width="stretch")
    with st.expander("What do MAE, MAPE and WAPE mean?"):
        st.write("**Miss (MAE):** the average gap between forecast and real price, in ₹ per MWh. "
                 "**MAPE:** the average gap as a percentage of each day's price. "
                 "**WAPE:** the total gap divided by the total price. It is steadier than MAPE when some days are very cheap. "
                 "The project target was a MAPE below 10%.")

    st.subheader("Forecast against what really happened")
    horizon = st.slider("Look at forecasts made this many days ahead", 1, 7, 1)
    g = test[test["days_ahead"] == horizon].sort_values("day")
    plot = g.melt(id_vars="day", value_vars=["actual", best, "same_day_N_days_ago"], var_name="s", value_name="price")
    plot["s"] = plot["s"].replace({"actual": "Real price", best: "Our model", "same_day_N_days_ago": "Simple guess"})
    st.altair_chart(alt.Chart(plot).mark_line(strokeWidth=2).encode(
        x=alt.X("day:T", title=None), y=alt.Y("price:Q", title="Average price (₹ per MWh)"),
        color=alt.Color("s:N", title=None, scale=alt.Scale(domain=["Real price", "Our model", "Simple guess"], range=[INK, DEAR, BASELINE_COLOR])),
        tooltip=["day:T", "s:N", alt.Tooltip("price:Q", format=",.0f")]).properties(height=340), width="stretch")

    st.subheader(f"How big are the misses? ({horizon} day{'s' if horizon > 1 else ''} ahead)")
    miss = (g["actual"] - g[best]).rename("miss").to_frame()
    st.altair_chart(alt.Chart(miss).mark_bar(color=SKY).encode(
        x=alt.X("miss:Q", bin=alt.Bin(maxbins=30), title="Real minus forecast (₹ per MWh). Left: real price was lower"),
        y=alt.Y("count()", title="Number of days")).properties(height=240), width="stretch")
    st.caption("Most misses are small and centred on zero. The long tails are days when prices suddenly collapsed or jumped.")

    st.subheader("Live check: our saved forecasts against real prices")
    if forecasts.empty:
        st.write("No saved forecasts yet.")
        return
    actual = days["price"].rename("actual").rename_axis("date").reset_index()
    live = forecasts.merge(actual, on="date").dropna(subset=["actual"])
    if live.empty:
        st.write("The forecast days have not happened yet. This fills in as the days pass.")
        return
    live["miss"] = (live["actual"] - live["forecast_avg_price_rs_mwh"]).abs()
    st.write(f"{len(live)} forecasts checked so far. Average miss: **{money(live['miss'].mean())}** "
             f"({live['miss'].sum() / live['actual'].sum() * 100:.1f}% of the price).")
    st.dataframe(live.sort_values("date", ascending=False)[["origin_date", "date", "days_ahead", "forecast_avg_price_rs_mwh", "actual", "miss"]]
                 .rename(columns={"origin_date": "Made on", "date": "For day", "days_ahead": "Days ahead", "forecast_avg_price_rs_mwh": "Forecast",
                                  "actual": "Real", "miss": "Miss"}).round(0), hide_index=True, width="stretch")


# ------------------------------------------------------------
# Page 4: Models
# ------------------------------------------------------------
LABELS = {"day_of_week": "Day of the week", "is_weekend": "Weekend", "month": "Month", "day_of_year": "Time of year",
          "price_fresh": "Newest price we know", "price_lag_7d": "Price 1 week ago", "price_lag_14d": "Price 2 weeks ago",
          "price_lag_21d": "Price 3 weeks ago", "price_lag_28d": "Price 4 weeks ago", "price_avg_4weeks": "Same weekday, last 4 weeks",
          "price_last_7d_mean": "Last 7 days average", "price_last_28d_mean": "Last 28 days average", "price_last_7d_std": "Price swings, last week",
          "price_std_fresh": "Price swings, newest day", "cap_share_fresh": "Time at price cap, newest day", "cap_share_last_7d": "Time at price cap, last week",
          "bid_ratio_fresh": "Buyers versus sellers", "t2m_fresh": "Temperature", "clrsky_fresh": "Sunshine", "ws10m_fresh": "Wind", "qv2m_fresh": "Humidity"}


def page_models():
    need_test()
    st.markdown('<div class="hero">Six models, one winner</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="lede">We trained six different kinds of model on the same data and tested them the same way. '
                f'The best result in this run is <b>{NAMES.get(best, best)}</b>, which is the model now making the forecast.</div>', unsafe_allow_html=True)
    names = [c for c in test.columns if c not in ["day", "days_ahead", "actual"]]
    table = pd.DataFrame({NAMES.get(n, n): scores(test, n) for n in names}).T.sort_values("MAE")
    table.index.name = "Model"
    table = table.reset_index()
    table["Kind"] = np.where(table["Model"].str.startswith("Simple"), "Simple guess", "Model")
    st.altair_chart(alt.Chart(table).mark_bar().encode(
        x=alt.X("MAE:Q", title="Average miss (₹ per MWh), lower is better"), y=alt.Y("Model:N", sort="x", title=None),
        color=alt.Color("Kind:N", legend=None, scale=alt.Scale(domain=["Model", "Simple guess"], range=[SKY, BASELINE_COLOR])),
        tooltip=["Model", alt.Tooltip("MAE:Q", format=",.0f"), alt.Tooltip("MAPE:Q", format=".1f"), alt.Tooltip("WAPE:Q", format=".1f")]).properties(height=300), width="stretch")
    st.markdown('<div class="note">The top tree-based models are very close, so the winner is partly luck. '
                'The straight-line (Ridge) and support vector models are no better than the simple guess: prices move in jumps that trees capture and straight lines cannot.</div>', unsafe_allow_html=True)

    st.subheader("Which model is best at which distance?")
    by_h = pd.DataFrame({NAMES.get(n, n): test.groupby("days_ahead").apply(lambda g: (g["actual"] - g[n]).abs().mean(), include_groups=False) for n in names})
    by_h = by_h.reset_index().melt("days_ahead", var_name="Model", value_name="miss")
    st.altair_chart(alt.Chart(by_h).mark_line(point=True).encode(
        x=alt.X("days_ahead:O", title="Days ahead"), y=alt.Y("miss:Q", title="Average miss (₹ per MWh)"), color=alt.Color("Model:N", title=None),
        tooltip=["Model", "days_ahead", alt.Tooltip("miss:Q", format=",.0f")]).properties(height=340), width="stretch")

    st.subheader("What the winning model pays attention to")
    horizon = st.select_slider("Forecast distance (days ahead)", options=list(range(1, 8)), value=1, key="imp")
    model = saved.get("models", {}).get(horizon)
    if model is not None and hasattr(model, "feature_importances_"):
        imp = pd.DataFrame({"Input": [LABELS.get(c, c) for c in saved["inputs"]], "Weight": model.feature_importances_ * 100})
        imp = imp.sort_values("Weight", ascending=False).head(10)
        st.altair_chart(alt.Chart(imp).mark_bar(color=SKY).encode(
            x=alt.X("Weight:Q", title="Share of the model's attention (%)"), y=alt.Y("Input:N", sort="-x", title=None),
            tooltip=["Input", alt.Tooltip("Weight:Q", format=".1f")]).properties(height=320), width="stretch")
        st.caption("Closer to tomorrow the newest prices dominate. Further out the model leans on weekly patterns and recent averages.")
    else:
        st.write("This model type does not report which inputs it used.")
    with st.expander("The six models in plain words"):
        st.write("**Random forest / Extra trees:** hundreds of decision trees, each voting on the price. "
                 "**LightGBM / Gradient boosting:** trees built one after another, each fixing the previous one's mistakes. "
                 "**Ridge:** a weighted sum of the inputs. **Support vector regression:** fits a smooth curve through the data.")


# ------------------------------------------------------------
# Page 5: Goals and savings
# ------------------------------------------------------------
def buying_test(days_to_buy):
    t = test.copy()
    t["origin"] = t["day"] - pd.to_timedelta(t["days_ahead"], unit="D")
    rows = []
    for _, g in t.groupby("origin"):
        if len(g) < 7:
            continue
        rows.append({"flat": g["actual"].mean() * days_to_buy,
                     "model": g.nsmallest(days_to_buy, best)["actual"].sum(),
                     "guess": g.nsmallest(days_to_buy, "same_day_N_days_ago")["actual"].sum(),
                     "perfect": g.nsmallest(days_to_buy, "actual")["actual"].sum()})
    costs = pd.DataFrame(rows)
    out = {}
    for k in ["model", "guess", "perfect"]:
        out[k] = ((1 - costs[k].sum() / costs["flat"].sum()) * 100, (1 - costs[k].quantile(0.9) / costs["flat"].quantile(0.9)) * 100)
    return out, len(costs)


def page_goals():
    need_test()
    st.markdown('<div class="hero">Did we meet the project goals?</div>', unsafe_allow_html=True)
    st.markdown('<div class="lede">The project set targets for accuracy, savings and risk. Here is each one, measured on the same honest test.</div>', unsafe_allow_html=True)
    by_h = {h: scores(g, best) for h, g in test.groupby("days_ahead")}
    base = {h: scores(g, "same_day_N_days_ago") for h, g in test.groupby("days_ahead")}
    overall = scores(test, best)
    beats = all(by_h[h]["MAE"] < base[h]["MAE"] for h in by_h)
    result, windows = buying_test(3)
    saving, risk = result["model"]
    day1 = by_h[1]["MAPE"]
    goals = [
        ("Forecast error (MAPE) below 10%", "Accuracy", f"Tomorrow {day1:.1f}%, a week ahead {by_h[7]['MAPE']:.1f}%, all days {overall['MAPE']:.1f}%",
         pill("part", "Close for tomorrow") if day1 < 12 else pill("no", "Not met")),
        ("Better than baseline models", "Accuracy", "Lower miss than the simple guess on " + ("every" if beats else "some") + " forecast day",
         pill("met", "Met") if beats else pill("part", "Partly met")),
        ("5 to 10% saving on energy purchases", "Savings", f"{saving:.1f}% cheaper than buying evenly (example: buy on the 3 cheapest of 7 days)",
         pill("met", "Met") if saving >= 5 else (pill("part", "Just short") if saving >= 3 else pill("no", "Not met"))),
        ("15 to 20% less financial risk", "Risk", f"Cost of the worst 10% of weeks changed by {risk:+.1f}% (even a perfect forecast: {result['perfect'][1]:+.1f}%)",
         pill("no", "Not met this way")),
        ("10 to 15% higher trading returns", "Returns", "Needs the client's trading positions, which this project does not have", pill("na", "Not tested")),
    ]
    html = "".join(f'<div class="card" style="margin-bottom:10px;display:grid;grid-template-columns:2.2fr 3.2fr 1.2fr;gap:14px;align-items:center">'
                   f'<div><b>{g}</b><div class="s">{kind}</div></div><div class="s" style="font-size:.95rem">{res}</div><div style="text-align:right">{status}</div></div>'
                   for g, kind, res, status in goals)
    st.markdown(html, unsafe_allow_html=True)
    st.markdown('<div class="note"><b>The honest summary.</b> The model clearly beats the simple guess and is close to the 10% error target for tomorrow. '
                'Accuracy falls with distance, and timing purchases alone cannot cut risk by 15 to 20%. That target needs a different tool, such as hedging.</div>', unsafe_allow_html=True)

    st.subheader("Savings simulator")
    st.write("Imagine demand you can move to any day within the next week. Each day we pick the days the forecast calls cheapest and pay the real price. "
             "We compare with buying evenly.")
    n = st.slider("Days you need to buy within each 7-day window", 1, 6, 3)
    result, windows = buying_test(n)
    c1, c2, c3 = st.columns(3)
    c1.markdown(card("With our forecast", f"{result['model'][0]:.1f}% cheaper", "than buying evenly"), unsafe_allow_html=True)
    c2.markdown(card("With the simple guess", f"{result['guess'][0]:.1f}% cheaper", "than buying evenly"), unsafe_allow_html=True)
    c3.markdown(card("With a perfect forecast", f"{result['perfect'][0]:.1f}% cheaper", "the best anyone could do"), unsafe_allow_html=True)
    chart = pd.DataFrame({"Strategy": ["Our forecast", "Simple guess", "Perfect forecast"], "Saving": [result["model"][0], result["guess"][0], result["perfect"][0]]})
    st.altair_chart(alt.Chart(chart).mark_bar().encode(
        x=alt.X("Saving:Q", title="Saving against buying evenly (%)"), y=alt.Y("Strategy:N", sort=None, title=None),
        color=alt.Color("Strategy:N", legend=None, scale=alt.Scale(domain=["Our forecast", "Simple guess", "Perfect forecast"], range=[SKY, BASELINE_COLOR, CHEAP])),
        tooltip=["Strategy", alt.Tooltip("Saving:Q", format=".1f")]).properties(height=170), width="stretch")
    st.caption(f"Based on {windows} overlapping 7-day windows from the test period. This is an example, not the client's real demand, so treat it as an indication.")


# ------------------------------------------------------------
# Page 6: How it works
# ------------------------------------------------------------
def page_how():
    st.markdown('<div class="hero">How it works</div>', unsafe_allow_html=True)
    st.markdown('<div class="lede">Every morning the system collects the newest prices and weather, checks the data, cleans it, and produces a fresh 7-day forecast.</div>', unsafe_allow_html=True)
    steps = [("Collect", "Prices from IEX, weather from NASA for six big cities."), ("Store", "Everything goes into one MySQL table, no duplicates."),
             ("Check", "Is the data fresh, complete, and in a sane range? If not, stop."), ("Clean", "Fill small gaps, mark what was filled."),
             ("Learn", "Retrain weekly. Six models compete, the best is kept."), ("Forecast", "Average price for each of the next 7 days.")]
    st.markdown('<div class="flow">' + "".join(f'<div class="step"><b>{i}. {t}</b>{d}</div>' for i, (t, d) in enumerate(steps, 1)) + "</div>", unsafe_allow_html=True)

    left, right = st.columns(2)
    with left:
        st.subheader("What the model looks at")
        st.write("- **Calendar:** day of week, weekend, month, time of year\n"
                 "- **Recent prices:** newest known day, last 7 and 28 days, the same weekday in the last 4 weeks\n"
                 "- **Price swings:** how much prices moved lately and how often they hit the cap\n"
                 "- **Buyers versus sellers:** demand and supply bids on the exchange\n"
                 "- **Weather:** temperature, sunshine, wind and humidity")
        st.markdown('<div class="note"><b>No peeking.</b> For a forecast N days ahead the model only sees information that is at least N days old, '
                    'exactly as in real use. Automatic tests check this.</div>', unsafe_allow_html=True)
    with right:
        st.subheader("Good to know")
        st.write("- Forecasts are statistical estimates, not trading advice.\n"
                 "- Accuracy drops for days further ahead.\n"
                 "- Sudden events (outages, weather shocks, rule changes) are not predicted.\n"
                 "- The forecast is for the daily average, not for single hours.")

    st.subheader("Data and system health")
    last_day = days["price"].last_valid_index()
    c1, c2, c3, c4 = st.columns(4)
    c1.markdown(card("Last day with prices", f"{last_day:%d %b}", f"{(pd.Timestamp(date.today()) - last_day).days} day(s) old"), unsafe_allow_html=True)
    c2.markdown(card("Days of history", f"{days['price'].notna().sum():,}", f"from {days.index.min():%b %Y}"), unsafe_allow_html=True)
    c3.markdown(card("Model", NAMES.get(best, best), f"trained {saved.get('trained_on', '-')}"), unsafe_allow_html=True)
    c4.markdown(card("Forecasts saved", f"{forecasts['origin_date'].nunique() if not forecasts.empty else 0}", "one per day the system ran"), unsafe_allow_html=True)

    with st.expander("Words used on this site"):
        st.write("**MWh:** a megawatt-hour, the unit electricity is traded in. **MCP:** market clearing price, the price at which the exchange settles each 15-minute slot. "
                 "**Day-ahead market:** buyers and sellers agree prices for tomorrow today. **Price cap:** the exchange's upper limit, ₹10,000 per MWh. "
                 "**Baseline / simple guess:** forecasting with the price from the same weekday a few days earlier, with no model.")
    st.caption("Market data: Indian Energy Exchange (IEX India), used with attribution. This site shows summaries and forecasts, not IEX's raw data. Weather: NASA POWER.")


{"Outlook": page_outlook, "Price patterns": page_patterns, "Accuracy": page_accuracy, "Models": page_models,
 "Goals and savings": page_goals, "How it works": page_how}[page]()