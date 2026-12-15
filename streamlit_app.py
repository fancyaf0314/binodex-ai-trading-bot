
import streamlit as st
import pandas as pd
import urllib.request
import urllib.parse
import json
import math
import html
from datetime import datetime, timedelta, timezone

st.set_page_config(
    page_title="Binodex AI Trading Terminal",
    page_icon="📈",
    layout="wide"
)

# ---------------- CONFIGURATION ----------------

PAIRS = {
    "AUD/USD": "AUDUSD=X",
    "NZD/USD": "NZDUSD=X",
    "EUR/USD": "EURUSD=X",
    "GBP/USD": "GBPUSD=X",
    "USD/JPY": "JPY=X"
}

st.markdown("""
<style>
.stApp {background:#101827;color:white}
[data-testid="stSidebar"] {background:#182337}
h1,h2,h3,p,label {color:white}
div.stButton > button {
    border-radius:9px;
    height:48px;
    font-weight:bold;
}
.metric-card {
    background:#1d2b40;
    padding:16px;
    border-radius:12px;
    border:1px solid #34445c;
}
.signal {
    background:#1d2b40;
    padding:18px;
    border-radius:12px;
    text-align:center;
}
</style>
""", unsafe_allow_html=True)

# ---------------- MARKET DATA ----------------

@st.cache_data(ttl=15)
def get_prices(pair, interval):
    ticker = PAIRS[pair]
    url = (
        "https://query1.finance.yahoo.com/v8/finance/chart/"
        + urllib.parse.quote(ticker, safe="=")
        + f"?range=1d&interval={interval}"
    )

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(request, timeout=12) as response:
        data = json.loads(response.read())

    result = data["chart"]["result"][0]
    quote = result["indicators"]["quote"][0]

    df = pd.DataFrame({
        "Time": pd.to_datetime(result["timestamp"], unit="s"),
        "Open": quote["open"],
        "High": quote["high"],
        "Low": quote["low"],
        "Close": quote["close"],
        "Volume": quote.get("volume") or [0] * len(result["timestamp"])
    })

    df = df.dropna(subset=["Open", "High", "Low", "Close"])
    return df.tail(100).reset_index(drop=True)


def demo_prices():
    rows = []
    price = 0.6500

    for i in range(100):
        old = price
        price += math.sin(i / 5) * 0.00012
        price += math.sin(i / 2) * 0.00006
        price += 0.000025
        rows.append({
            "Time": datetime.now() - timedelta(minutes=100-i),
            "Open": old,
            "High": max(old, price) + 0.00008,
            "Low": min(old, price) - 0.00008,
            "Close": price,
            "Volume": 100 + i * 3
        })

    return pd.DataFrame(rows)


def indicators(df):
    df = df.copy()
    df["EMA9"] = df["Close"].ewm(span=9, adjust=False).mean()
    df["EMA21"] = df["Close"].ewm(span=21, adjust=False).mean()

    change = df["Close"].diff()
    gain = change.clip(lower=0).rolling(14).mean()
    loss = (-change.clip(upper=0)).rolling(14).mean()

    rs = gain / loss.replace(0, float("nan"))
    df["RSI"] = 100 - (100 / (1 + rs))
    df["RSI"] = df["RSI"].fillna(50)

    df["Momentum"] = df["Close"].diff(5)
    return df


# ---------------- CANDLE CHART ----------------

def make_chart(df):
    width, height = 1000, 470
    left, right = 65, 965
    top, bottom = 30, 265

    highest = df["High"].max()
    lowest = df["Low"].min()
    spread = max(highest - lowest, 0.00001)

    def y(value):
        return bottom - ((value - lowest) / spread) * (bottom-top)

    def x(index):
        return left + index * (right-left) / max(len(df)-1, 1)

    parts = [
        f'<svg viewBox="0 0 {width} {height}" '
        'width="100%" xmlns="http://www.w3.org/2000/svg">',
        '<rect width="100%" height="100%" fill="#111d2e"/>'
    ]

    # Price grid
    for i in range(5):
        yy = top + i * (bottom-top) / 4
        parts.append(
            f'<line x1="{left}" y1="{yy}" x2="{right}" y2="{yy}" '
            'stroke="#34445b" stroke-dasharray="4 5"/>'
        )

    # Price labels
    for i in range(5):
        value = highest - i * spread / 4
        parts.append(
            f'<text x="5" y="{top+i*(bottom-top)/4+4}" '
            'fill="#aab8ca" font-size="12">'
            f'{value:.5f}</text>'
        )

    candle_width = max(3, min(11, 800 / len(df)))

    for i, row in df.iterrows():
        xx = x(i)
        color = "#27d69a" if row["Close"] >= row["Open"] else "#f06479"

        parts.append(
            f'<line x1="{xx}" y1="{y(row["High"])}" '
            f'x2="{xx}" y2="{y(row["Low"])}" '
            f'stroke="{color}" stroke-width="2"/>'
        )

        body_top = y(max(row["Open"], row["Close"]))
        body_bottom = y(min(row["Open"], row["Close"]))
        body_height = max(2, body_bottom-body_top)

        parts.append(
            f'<rect x="{xx-candle_width/2}" y="{body_top}" '
            f'width="{candle_width}" height="{body_height}" '
            f'fill="{color}"/>'
        )

    # EMA lines
    for column, color in [
        ("EMA9", "#f5bd4f"),
        ("EMA21", "#a88aff")
    ]:
        points = " ".join(
            f'{x(i)},{y(row[column])}'
            for i, row in df.iterrows()
        )
        parts.append(
            f'<polyline points="{points}" fill="none" '
            f'stroke="{color}" stroke-width="2.5"/>'
        )

    # Volume
    max_volume = max(float(df["Volume"].max()), 1)
    for i, row in df.iterrows():
        xx = x(i)
        bar_height = float(row["Volume"]) / max_volume * 40
        color = "#27d69a" if row["Close"] >= row["Open"] else "#f06479"
        parts.append(
            f'<rect x="{xx-2}" y="{330-bar_height}" width="4" '
            f'height="{bar_height}" fill="{color}" opacity=".65"/>'
        )

    # RSI
    parts.append(
        '<text x="10" y="365" fill="#b9a3ff" font-size="15">RSI (14)</text>'
    )
    parts.append(
        '<line x1="65" y1="405" x2="965" y2="405" '
        'stroke="#53647c" stroke-dasharray="5 5"/>'
    )

    rsi_points = " ".join(
        f'{x(i)},{450-(row["RSI"]/100)*70}'
        for i, row in df.iterrows()
    )
    parts.append(
        f'<polyline points="{rsi_points}" fill="none" '
        'stroke="#b9a3ff" stroke-width="2.5"/>'
    )

    parts.append(
        '<text x="10" y="415" fill="#aab8ca" font-size="12">30</text>'
        '<text x="10" y="385" fill="#aab8ca" font-size="12">70</text>'
    )
    parts.append('</svg>')

    return "".join(parts)


# ---------------- SIDEBAR ----------------

st.sidebar.title("⚙️ Trading Controls")

pair = st.sidebar.selectbox("Choose market", list(PAIRS.keys()))
interval = st.sidebar.selectbox(
    "Chart timeframe",
    ["1m", "5m", "15m"]
)

st.sidebar.divider()
st.sidebar.subheader("Paper Trading")

amount = st.sidebar.number_input(
    "Trade amount ($)",
    min_value=1.0,
    max_value=1000.0,
    value=5.0,
    step=1.0
)

duration = st.sidebar.selectbox(
    "Trade duration",
    [30, 60, 180, 300],
    format_func=lambda x: f"{x} seconds"
)

st.sidebar.caption("Simulation only. No real orders are sent.")

# ---------------- LOAD DATA ----------------

if st.sidebar.button("🔄 Refresh market data", use_container_width=True):
    get_prices.clear()

try:
    prices = get_prices(pair, interval)
    data_source = "External market feed"
except Exception:
    prices = demo_prices()
    data_source = "DEMO DATA — live feed unavailable"

df = indicators(prices)
last = df.iloc[-1]
price = float(last["Close"])
rsi = float(last["RSI"])

if last["EMA9"] > last["EMA21"] and rsi > 50:
    signal = "UP"
elif last["EMA9"] < last["EMA21"] and rsi < 50:
    signal = "DOWN"
else:
    signal = "WAIT"

# ---------------- HEADER ----------------

st.title("📈 BINODEX AI TRADING TERMINAL")
st.caption("Candlestick charts • EMA • RSI • UP/DOWN paper trading")

st.warning(
    "PAPER TRADING ONLY. This dashboard does not connect to Binodex "
    "or place real-money orders. External market prices are not "
    "Binodex OTC quotes."
)

st.caption(f"Market: {pair} | Data: {data_source}")

# ---------------- METRICS ----------------

c1, c2, c3, c4 = st.columns(4)

c1.metric("Current price", f"{price:.5f}")
c2.metric("RSI (14)", f"{rsi:.1f}")
c3.metric("EMA 9", f"{last['EMA9']:.5f}")
c4.metric("EMA 21", f"{last['EMA21']:.5f}")

# ---------------- CHART ----------------

st.subheader(f"{pair} — Candlestick Chart")

st.markdown(
    f'<div style="background:#111d2e;padding:12px;'
    f'border-radius:12px">{make_chart(df)}</div>',
    unsafe_allow_html=True
)

st.markdown(
    "🟡 EMA 9 &nbsp;&nbsp; 🟣 EMA 21 &nbsp;&nbsp; "
    "🟢 Bullish candle &nbsp;&nbsp; 🔴 Bearish candle"
)

# ---------------- SIGNAL ----------------

st.subheader("AI-style Market Signal")

if signal == "UP":
    st.success("🟢 UP BIAS — EMA and RSI agree")
elif signal == "DOWN":
    st.error("🔴 DOWN BIAS — EMA and RSI agree")
else:
    st.warning("🟡 WAIT — No clear agreement")

st.caption(
    "Rule-based indicators, not a trained AI model or a guarantee "
    "of future price direction."
)

# ---------------- PAPER TRADES ----------------

if "trades" not in st.session_state:
    st.session_state.trades = []

if "balance" not in st.session_state:
    st.session_state.balance = 100.0

st.divider()
st.subheader("Paper Trading Controls")

b1, b2 = st.columns(2)

with b1:
    st.markdown("### 🟢 UP")
    if st.button("▲ PAPER BUY / UP", use_container_width=True):
        st.session_state.trades.append({
            "Direction": "UP",
            "Entry": price,
            "Amount": amount,
            "Expiry": datetime.now(timezone.utc) + timedelta(seconds=duration),
            "Status": "OPEN",
            "P/L": 0.0
        })
        st.success("Paper UP trade opened.")

with b2:
    st.markdown("### 🔴 DOWN")
    if st.button("▼ PAPER SELL / DOWN", use_container_width=True):
        st.session_state.trades.append({
            "Direction": "DOWN",
            "Entry": price,
            "Amount": amount,
            "Expiry": datetime.now(timezone.utc) + timedelta(seconds=duration),
            "Status": "OPEN",
            "P/L": 0.0
        })
        st.success("Paper DOWN trade opened.")

# Settle expired simulations on the next refresh/rerun
now = datetime.now(timezone.utc)

for trade in st.session_state.trades:
    if trade["Status"] == "OPEN" and now >= trade["Expiry"]:
        won = (
            price > trade["Entry"]
            if trade["Direction"] == "UP"
            else price < trade["Entry"]
        )

        trade["Status"] = "WIN" if won else "LOSS"
        trade["P/L"] = (
            trade["Amount"] * 0.95
            if won else -trade["Amount"]
        )
        st.session_state.balance += trade["P/L"]

# ---------------- RESULTS ----------------

trades = st.session_state.trades
closed = [t for t in trades if t["Status"] != "OPEN"]
open_trades = [t for t in trades if t["Status"] == "OPEN"]

wins = sum(t["Status"] == "WIN" for t in closed)
total_pl = sum(t["P/L"] for t in closed)

a, b, c, d = st.columns(4)

a.metric("Paper balance", f"${st.session_state.balance:.2f}")
b.metric("Closed trades", len(closed))
c.metric("Wins", wins)
d.metric("Paper P/L", f"${total_pl:+.2f}")

st.subheader("Open Positions")

if open_trades:
    for trade in open_trades:
        st.info(
            f'{trade["Direction"]} | Entry: {trade["Entry"]:.5f} | '
            f'Amount: ${trade["Amount"]:.2f} | '
            f'Expiry: {trade["Expiry"].strftime("%H:%M:%S UTC")}'
        )
    st.caption("Refresh market data to check for expired trades.")
else:
    st.write("No open paper positions.")

st.subheader("Trade History")

if trades:
    history = pd.DataFrame([
        {
            "Direction": t["Direction"],
            "Entry": round(t["Entry"], 5),
            "Amount": t["Amount"],
            "Status": t["Status"],
            "P/L": round(t["P/L"], 2)
        }
        for t in reversed(trades)
    ])
    st.dataframe(history, use_container_width=True)
else:
    st.write("Your simulated trade history will appear here.")

st.caption(
    "Simulation uses a hypothetical 95% payout. "
    "Results do not represent actual Binodex execution or returns."
)
