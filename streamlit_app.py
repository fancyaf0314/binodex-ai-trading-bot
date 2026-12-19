
import streamlit as st
import pandas as pd
import urllib.request
import json
import time

st.set_page_config(page_title="Multi-Pair Signal Scanner", page_icon="📡", layout="wide")

PAIRS = {
    "EUR/USD": "EURUSD=X",
    "GBP/USD": "GBPUSD=X",
    "USD/JPY": "JPY=X",
    "AUD/USD": "AUDUSD=X",
    "NZD/USD": "NZDUSD=X",
    "USD/CAD": "CAD=X",
    "USD/CHF": "CHF=X",
    "EUR/JPY": "EURJPY=X",
}

@st.cache_data(ttl=60)
def get_data(symbol):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=5d&interval=5m"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=12) as response:
        raw = json.loads(response.read().decode())
    result = raw["chart"]["result"][0]
    quote = result["indicators"]["quote"][0]
    df = pd.DataFrame({
        "close": quote["close"],
        "high": quote["high"],
        "low": quote["low"],
    }).dropna()
    return df

def analyze(df):
    close = df["close"]
    if len(close) < 40:
        return "WAIT", 0, "Not enough data"

    ema9 = close.ewm(span=9).mean()
    ema21 = close.ewm(span=21).mean()
    change = close.pct_change()
    gain = change.clip(lower=0).rolling(14).mean()
    loss = -change.clip(upper=0).rolling(14).mean()
    rs = gain / loss.replace(0, float("nan"))
    rsi = 100 - (100 / (1 + rs))
    current_rsi = rsi.iloc[-1]

    score = 0
    reasons = []

    if ema9.iloc[-1] > ema21.iloc[-1]:
        score += 1
        reasons.append("EMA trend up")
    else:
        score -= 1
        reasons.append("EMA trend down")

    if close.iloc[-1] > close.iloc[-4]:
        score += 1
        reasons.append("Short momentum up")
    else:
        score -= 1
        reasons.append("Short momentum down")

    if current_rsi < 35:
        score += 1
        reasons.append("RSI oversold")
    elif current_rsi > 65:
        score -= 1
        reasons.append("RSI overbought")

    strength = int(abs(score) / 3 * 100)

    if score >= 2:
        signal = "UP"
    elif score <= -2:
        signal = "DOWN"
    else:
        signal = "WAIT"

    return signal, strength, " • ".join(reasons)

st.title("📡 Multi-Pair Signal Scanner")
st.caption("Independent FX reference scanner • Paper analysis only • Not connected to BinoDex")

st.warning(
    "These are public FX reference prices, not BinoDex OTC quotes. "
    "Signals may differ from OTC prices. No real trades are placed."
)

col1, col2 = st.columns(2)
with col1:
    st.metric("Markets monitored", len(PAIRS))
with col2:
    st.metric("Data interval", "5 minutes")

if st.button("🔄 SCAN ALL MARKETS", type="primary", use_container_width=True):
    st.cache_data.clear()

results = []
progress = st.progress(0)
status = st.empty()

for i, (pair, symbol) in enumerate(PAIRS.items()):
    status.write(f"Scanning {pair}...")
    try:
        df = get_data(symbol)
        signal, strength, reason = analyze(df)
        results.append({
            "Pair": pair,
            "Signal": signal,
            "Strength (rule score)": f"{strength}%",
            "Price": f"{df['close'].iloc[-1]:.5f}",
            "Analysis": reason,
        })
    except Exception as e:
        results.append({
            "Pair": pair,
            "Signal": "NO DATA",
            "Strength (rule score)": "—",
            "Price": "—",
            "Analysis": "Data unavailable",
        })
    progress.progress((i + 1) / len(PAIRS))

status.empty()
progress.empty()

st.subheader("Live market signals")
table = pd.DataFrame(results)
st.dataframe(table, use_container_width=True, hide_index=True)

active = [r for r in results if r["Signal"] in ("UP", "DOWN")]
st.subheader("Best current setups")

  if active:
     active.sort(key=lambda x: int(x["Strength (rule score)"].replace("%", "")), reverse=True)
     for item in active:
        st.write(f"**{item['Pair']} — {item['Signal']}**")
        st.write(f"Rule score: {item['Strength (rule score)']} | Price: {item['Price']}")
        st.caption(item["Analysis"])

else:
    st.info("No strong setups right now. WAIT is a valid signal.")

st.subheader("Timing guidance")
st.write(
    "Wait for a completed 5-minute candle before reviewing a signal. "
    "No expiry duration has been validated yet. Do not treat the 5-minute "
    "chart interval as a proven trade expiry."
)

st.caption("Rule-based indicators only. No guaranteed accuracy or profits.")
