import math
import urllib.request
import json
from datetime import datetime, timezone

import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Binodex AI Trading Dashboard",
    page_icon="📈",
    layout="wide",
)

API = "https://api.coingecko.com/api/v3"

st.markdown(
    """
    <style>
    .main {background-color: #0b1220;}
    [data-testid="stMetric"] {
        background: #121d30;
        border: 1px solid #26364f;
        padding: 14px;
        border-radius: 12px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("📈 Binodex AI Trading Dashboard")
st.caption("Live public crypto market data • AI-style indicators • Paper trading only")
st.warning(
    "PAPER TRADING ONLY — this dashboard does not connect to Binodex, place orders, "
    "or use real money. Signals are educational indicators, not financial advice."
)

@st.cache_data(ttl=60)
def get_market():
    url = (
        f"{API}/coins/markets?vs_currency=usd&order=market_cap_desc"
        "&per_page=20&page=1&sparkline=false&price_change_percentage=24h"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "BinodexDashboard/1.0"})
    with urllib.request.urlopen(req, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))

@st.cache_data(ttl=300)
def get_history(coin_id, days=7):
    url = f"{API}/coins/{coin_id}/market_chart?vs_currency=usd&days={days}"
    req = urllib.request.Request(url, headers={"User-Agent": "BinodexDashboard/1.0"})
    with urllib.request.urlopen(req, timeout=15) as response:
        raw = json.loads(response.read().decode("utf-8"))
    return pd.DataFrame(raw.get("prices", []), columns=["timestamp", "price"])

def money(value):
    return f"${value:,.2f}"

try:
    market = get_market()
    market_df = pd.DataFrame(market)
    if market_df.empty:
        raise ValueError("The market data provider returned no coins.")
except Exception as exc:
    st.error(
        "Couldn't retrieve live market data right now. The free public data service "
        "may be busy or temporarily unavailable. Try Refresh in a minute."
    )
    st.caption(f"Technical detail: {exc}")
    st.stop()

# Paper portfolio is stored only in this browser session.
if "paper_cash" not in st.session_state:
    st.session_state.paper_cash = 10000.0
if "paper_positions" not in st.session_state:
    st.session_state.paper_positions = {}
if "paper_log" not in st.session_state:
    st.session_state.paper_log = []

coin_options = {
    f"{row['name']} ({row['symbol'].upper()})": row
    for _, row in market_df.iterrows()
}
selected_label = st.sidebar.selectbox("Choose a coin", list(coin_options.keys()))
selected = coin_options[selected_label]
coin_id = selected["id"]
price = float(selected["current_price"] or 0)
change_24h = float(selected.get("price_change_percentage_24h") or 0)

st.sidebar.markdown("---")
st.sidebar.subheader("Paper trading controls")
st.sidebar.caption("These controls only simulate trades in this session.")
trade_amount = st.sidebar.number_input(
    "Paper trade amount (USD)", min_value=10.0, max_value=100000.0,
    value=250.0, step=25.0
)

if st.sidebar.button("🟢 Paper BUY", use_container_width=True):
    if price <= 0:
        st.sidebar.error("No valid price available.")
    elif trade_amount > st.session_state.paper_cash:
        st.sidebar.error("Not enough paper cash.")
    else:
        qty = trade_amount / price
        pos = st.session_state.paper_positions.get(coin_id, {"name": selected["name"], "qty": 0.0, "cost": 0.0})
        pos["qty"] += qty
        pos["cost"] += trade_amount
        st.session_state.paper_positions[coin_id] = pos
        st.session_state.paper_cash -= trade_amount
        st.session_state.paper_log.insert(0, {
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "side": "BUY", "coin": selected["symbol"].upper(),
            "amount": trade_amount, "price": price
        })
        st.sidebar.success("Paper buy recorded.")

if st.sidebar.button("🔴 Paper SELL ALL", use_container_width=True):
    pos = st.session_state.paper_positions.get(coin_id)
    if not pos or pos["qty"] <= 0:
        st.sidebar.error("No paper position in this coin.")
    else:
        proceeds = pos["qty"] * price
        st.session_state.paper_cash += proceeds
        st.session_state.paper_log.insert(0, {
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "side": "SELL", "coin": selected["symbol"].upper(),
            "amount": proceeds, "price": price
        })
        del st.session_state.paper_positions[coin_id]
        st.sidebar.success("Paper position closed.")

# Calculate portfolio value from currently available prices.
positions_value = 0.0
position_rows = []
for pid, pos in st.session_state.paper_positions.items():
    current = market_df.loc[market_df["id"] == pid]
    if not current.empty:
        current_price = float(current.iloc[0]["current_price"] or 0)
        value = pos["qty"] * current_price
        positions_value += value
        position_rows.append({
            "Coin": pos["name"],
            "Quantity": pos["qty"],
            "Cost basis": pos["cost"],
            "Current value": value,
            "Unrealized P/L": value - pos["cost"],
        })

portfolio_total = st.session_state.paper_cash + positions_value
pnl = portfolio_total - 10000.0

m1, m2, m3, m4 = st.columns(4)
m1.metric("Selected price", money(price), f"{change_24h:+.2f}% (24h)")
m2.metric("Paper cash", money(st.session_state.paper_cash))
m3.metric("Paper portfolio", money(portfolio_total))
m4.metric("Paper P/L", money(pnl), f"{(pnl/10000)*100:+.2f}%")

left, right = st.columns([1.6, 1])
with left:
    st.subheader(f"{selected['name']} price history")
    try:
        history = get_history(coin_id, 7)
        if history.empty:
            st.info("No chart history is available for this coin.")
        else:
            history["Time"] = pd.to_datetime(history["timestamp"], unit="ms")
            chart_df = history.set_index("Time")[["price"]]
            st.line_chart(chart_df, height=300)
    except Exception:
        st.info("Price history is temporarily unavailable. Current market data is shown above.")

with right:
    st.subheader("AI-style market signal")
    try:
        prices = history["price"].astype(float)
        short_avg = prices.tail(12).mean()
        long_avg = prices.tail(36).mean()
        if short_avg > long_avg * 1.003:
            signal = "BUY BIAS"
            explanation = "Recent average price is above the longer average."
        elif short_avg < long_avg * 0.997:
            signal = "SELL / AVOID BIAS"
            explanation = "Recent average price is below the longer average."
        else:
            signal = "NEUTRAL"
            explanation = "The short and longer averages are close together."
        st.subheader(signal)
        st.write(explanation)
        st.caption("Simple moving-average comparison; not machine learning and not a guarantee.")
    except Exception:
        st.info("Signal unavailable until enough price history loads.")

st.subheader("Top crypto market")
display_cols = ["market_cap_rank", "name", "symbol", "current_price", "price_change_percentage_24h", "market_cap"]
table = market_df[display_cols].copy()
table.columns = ["Rank", "Coin", "Symbol", "Price (USD)", "24h change (%)", "Market cap (USD)"]
st.dataframe(table, use_container_width=True, hide_index=True)

st.subheader("Paper portfolio positions")
if position_rows:
    st.dataframe(pd.DataFrame(position_rows), use_container_width=True, hide_index=True)
else:
    st.info("No open paper positions yet. Use the sidebar to simulate a buy.")

st.subheader("Paper trade history")
if st.session_state.paper_log:
    st.dataframe(pd.DataFrame(st.session_state.paper_log), use_container_width=True, hide_index=True)
else:
    st.caption("No simulated trades have been recorded.")

if st.button("↻ Refresh market data"):
    st.cache_data.clear()
    st.rerun()

st.caption(
    "Data source: CoinGecko public API. Prices may be delayed or unavailable. "
    "Paper positions reset when the app session is reset. No exchange account or API key is used."
)
