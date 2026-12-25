
import streamlit as st
import requests
import pandas as pd

st.set_page_config(page_title="Solana AI Trader", page_icon="◎", layout="wide")

START = 50.00
MAX_TRADE = 5.00

if "cash" not in st.session_state:
    st.session_state.cash = START
if "positions" not in st.session_state:
    st.session_state.positions = {}
if "trades" not in st.session_state:
    st.session_state.trades = []

st.title("◎ SOLANA AI TRADER")
st.caption("Autonomous trading platform — Paper mode")

st.warning("PAPER TRADING ONLY. No real wallet is connected.")

st.sidebar.title("Safety settings")
st.sidebar.metric("Starting balance", "$50.00")
st.sidebar.metric("Maximum trade", "$5.00")
st.sidebar.metric("Daily loss limit", "$3.00")
st.sidebar.info("Real-money trading is disabled.")

@st.cache_data(ttl=30)
def scan():
    url = "https://api.dexscreener.com/latest/dex/search"
    response = requests.get(url, params={"q": "SOL"}, timeout=15)
    response.raise_for_status()
    pairs = response.json().get("pairs", [])
    results = []
    seen = set()

    for p in pairs:
        if p.get("chainId") != "solana":
            continue

        token = p.get("baseToken", {})
        address = token.get("address")

        if not address or address in seen:
            continue
        seen.add(address)

        liquidity = (p.get("liquidity") or {}).get("usd", 0)
        volume = (p.get("volume") or {}).get("h24", 0)
        change = (p.get("priceChange") or {}).get("h1", 0)
        transactions = (p.get("txns") or {}).get("h1", {})
        buys = transactions.get("buys", 0)
        sells = transactions.get("sells", 0)

        score = 0
        score += 30 if liquidity >= 50000 else 15 if liquidity >= 15000 else 0
        score += 25 if volume >= 100000 else 10 if volume >= 25000 else 0
        score += 20 if buys > sells else 0
        score += 15 if 0 < change <= 15 else 0
        score -= 15 if change > 25 else 0

        results.append({
            "Token": token.get("symbol", "?"),
            "Pair": token.get("symbol", "?") + "/" + (p.get("quoteToken") or {}).get("symbol", "?"),
            "Address": address,
            "Price": float(p.get("priceUsd") or 0),
            "Liquidity": liquidity,
            "Volume": volume,
            "Change %": change,
            "Buys": buys,
            "Sells": sells,
            "Score": max(0, min(100, score)),
            "URL": p.get("url", "")
        })

    return sorted(results, key=lambda x: x["Score"], reverse=True)

try:
    market = scan()
    st.success("Solana market scanner connected.")
except Exception as error:
    market = []
    st.error("Market scanner unavailable: " + str(error))

prices = {x["Address"]: x["Price"] for x in market}

equity = st.session_state.cash + sum(
    p["quantity"] * prices.get(a, p["entry"])
    for a, p in st.session_state.positions.items()
)

profit = equity - START

a, b, c = st.columns(3)
a.metric("Paper account", f"${equity:.2f}", f"{profit:+.2f}")
b.metric("Available cash", f"${st.session_state.cash:.2f}")
c.metric("Open positions", len(st.session_state.positions))

st.subheader("AI Token Scanner")

if market:
    st.dataframe(pd.DataFrame([
        {
            "Token": x["Pair"],
            "Score": x["Score"],
            "Price": x["Price"],
            "Liquidity": x["Liquidity"],
            "24h Volume": x["Volume"],
            "1h Change": x["Change %"]
        }
        for x in market[:25]
    ]), use_container_width=True, hide_index=True)

if st.button("Refresh scanner"):
    scan.clear()
    st.rerun()

st.subheader("Paper Trading")

qualified = [
    x for x in market
    if x["Score"] >= 60
    and x["Liquidity"] >= 15000
    and x["Price"] > 0
]

if qualified:
    choices = {
        x["Pair"] + " — Score " + str(x["Score"]): x
        for x in qualified[:30]
    }

    selected_name = st.selectbox("Select token", list(choices))
    selected = choices[selected_name]

    amount = st.number_input(
        "Trade amount",
        min_value=1.0,
        max_value=MAX_TRADE,
        value=5.0
    )

    if st.button("SIMULATE BUY"):
        address = selected["Address"]

        if amount > st.session_state.cash:
            st.error("Insufficient paper balance.")
        elif address in st.session_state.positions:
            st.error("Position already open.")
        else:
            quantity = amount / selected["Price"]

            st.session_state.cash -= amount
            st.session_state.positions[address] = {
                "pair": selected["Pair"],
                "quantity": quantity,
                "entry": selected["Price"]
            }

            st.session_state.trades.insert(0, {
                "Action": "PAPER BUY",
                "Token": selected["Pair"],
                "Amount": amount
            })

            st.success("Simulated buy recorded.")
            st.rerun()

    if selected["Address"] in st.session_state.positions:
        if st.button("SIMULATE SELL"):
            pos = st.session_state.positions.pop(selected["Address"])
            proceeds = pos["quantity"] * selected["Price"]
            st.session_state.cash += proceeds

            st.session_state.trades.insert(0, {
                "Action": "PAPER SELL",
                "Token": selected["Pair"],
                "Amount": proceeds
            })

            st.success("Simulated sale recorded.")
            st.rerun()

st.subheader("Open Positions")

if st.session_state.positions:
    st.write(st.session_state.positions)
else:
    st.caption("No open positions.")

st.subheader("Trade History")

if st.session_state.trades:
    st.dataframe(pd.DataFrame(st.session_state.trades), use_container_width=True)
else:
    st.caption("No trades yet.")

st.caption("This prototype does not execute real trades or automatically trade. Paper balances may reset when the app restarts.")
