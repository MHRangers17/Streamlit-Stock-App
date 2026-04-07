import json
import os
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import yfinance as yf
from datetime import datetime, timedelta

# ── Page config ───────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Stock Dashboard",
    page_icon="📈",
    layout="wide",
)

WATCHLIST_FILE = os.path.join(os.path.dirname(__file__), "watchlist.json")

DEFAULT_TICKERS = ["AAPL", "MSFT", "GOOGL", "AMZN", "NVDA"]

# ── Watchlist persistence ─────────────────────────────────────────────────────

def load_watchlist() -> list[str]:
    if os.path.exists(WATCHLIST_FILE):
        try:
            with open(WATCHLIST_FILE) as f:
                return json.load(f)
        except Exception:
            pass
    return DEFAULT_TICKERS.copy()


def save_watchlist(tickers: list[str]) -> None:
    with open(WATCHLIST_FILE, "w") as f:
        json.dump(tickers, f)


if "watchlist" not in st.session_state:
    st.session_state.watchlist = load_watchlist()

# ── Data fetching ─────────────────────────────────────────────────────────────

@st.cache_data(ttl=300)
def fetch_history(ticker: str, period: str, interval: str) -> pd.DataFrame:
    t = yf.Ticker(ticker)
    df = t.history(period=period, interval=interval)
    df.index = pd.to_datetime(df.index)
    if df.index.tz is not None:
        df.index = df.index.tz_localize(None)
    return df


@st.cache_data(ttl=300)
def fetch_info(ticker: str) -> dict:
    try:
        return yf.Ticker(ticker).info or {}
    except Exception:
        return {}


@st.cache_data(ttl=300)
def fetch_financials(ticker: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    t = yf.Ticker(ticker)
    income = t.income_stmt
    balance = t.balance_sheet
    return income, balance


# ── Helpers ───────────────────────────────────────────────────────────────────

def fmt_large(n) -> str:
    if n is None or (isinstance(n, float) and pd.isna(n)):
        return "N/A"
    try:
        n = float(n)
    except (TypeError, ValueError):
        return "N/A"
    if abs(n) >= 1e12:
        return f"${n/1e12:.2f}T"
    if abs(n) >= 1e9:
        return f"${n/1e9:.2f}B"
    if abs(n) >= 1e6:
        return f"${n/1e6:.2f}M"
    return f"${n:,.0f}"


def fmt_pct(n) -> str:
    if n is None or (isinstance(n, float) and pd.isna(n)):
        return "N/A"
    try:
        return f"{float(n)*100:.2f}%"
    except (TypeError, ValueError):
        return "N/A"


def fmt_ratio(n, decimals=2) -> str:
    if n is None or (isinstance(n, float) and pd.isna(n)):
        return "N/A"
    try:
        return f"{float(n):.{decimals}f}"
    except (TypeError, ValueError):
        return "N/A"


# ── Sidebar ───────────────────────────────────────────────────────────────────

with st.sidebar:
    st.title("📈 Stock Dashboard")
    st.divider()

    # Watchlist management
    st.subheader("Watchlist")

    with st.form("add_ticker_form", clear_on_submit=True):
        new_ticker = st.text_input("Add ticker", placeholder="e.g. TSLA").strip().upper()
        if st.form_submit_button("Add") and new_ticker:
            if new_ticker not in st.session_state.watchlist:
                st.session_state.watchlist.append(new_ticker)
                save_watchlist(st.session_state.watchlist)
                st.rerun()

    if st.session_state.watchlist:
        remove_ticker = st.selectbox(
            "Remove ticker", ["— select —"] + st.session_state.watchlist
        )
        if st.button("Remove") and remove_ticker != "— select —":
            st.session_state.watchlist.remove(remove_ticker)
            save_watchlist(st.session_state.watchlist)
            st.rerun()

    st.divider()

    # Ticker selector
    st.subheader("View")
    selected_ticker = st.selectbox(
        "Select ticker", st.session_state.watchlist, index=0
    )

    # Time range
    period_options = {
        "1 Week": ("7d", "1h"),
        "1 Month": ("1mo", "1d"),
        "3 Months": ("3mo", "1d"),
        "6 Months": ("6mo", "1d"),
        "1 Year": ("1y", "1d"),
        "2 Years": ("2y", "1wk"),
        "5 Years": ("5y", "1wk"),
    }
    period_label = st.selectbox("Time range", list(period_options.keys()), index=4)
    period, interval = period_options[period_label]

    # Chart type
    chart_type = st.radio("Chart type", ["Candlestick", "Line"], horizontal=True)

    # Overlays
    st.subheader("Overlays")
    show_sma20 = st.checkbox("SMA 20", value=True)
    show_sma50 = st.checkbox("SMA 50", value=True)
    show_sma200 = st.checkbox("SMA 200", value=False)
    show_volume = st.checkbox("Volume", value=True)
    show_bb = st.checkbox("Bollinger Bands", value=False)

# ── Main area ─────────────────────────────────────────────────────────────────

if not selected_ticker:
    st.info("Add tickers to your watchlist using the sidebar.")
    st.stop()

info = fetch_info(selected_ticker)
hist = fetch_history(selected_ticker, period, interval)

if hist.empty:
    st.error(f"No data returned for **{selected_ticker}**. Check the ticker symbol.")
    st.stop()

company_name = info.get("longName") or info.get("shortName") or selected_ticker
current_price = info.get("currentPrice") or info.get("regularMarketPrice") or hist["Close"].iloc[-1]
prev_close = info.get("previousClose") or hist["Close"].iloc[-2] if len(hist) > 1 else None
price_change = current_price - prev_close if prev_close else None
price_change_pct = price_change / prev_close * 100 if prev_close else None

# Header
col_title, col_price = st.columns([3, 1])
with col_title:
    st.title(f"{company_name} ({selected_ticker})")
    exchange = info.get("exchange", "")
    sector = info.get("sector", "")
    industry = info.get("industry", "")
    meta_parts = [x for x in [exchange, sector, industry] if x]
    if meta_parts:
        st.caption(" · ".join(meta_parts))

with col_price:
    delta_str = f"{price_change:+.2f} ({price_change_pct:+.2f}%)" if price_change is not None else None
    st.metric(
        label="Price",
        value=f"${current_price:.2f}",
        delta=delta_str,
    )

st.divider()

# ── Key metrics ───────────────────────────────────────────────────────────────

m = st.columns(8)
metrics = [
    ("Market Cap", fmt_large(info.get("marketCap"))),
    ("P/E Ratio", fmt_ratio(info.get("trailingPE"))),
    ("Fwd P/E", fmt_ratio(info.get("forwardPE"))),
    ("EPS (TTM)", fmt_ratio(info.get("trailingEps"), 2)),
    ("Div Yield", fmt_pct(info.get("dividendYield"))),
    ("52W High", f"${info['fiftyTwoWeekHigh']:.2f}" if info.get("fiftyTwoWeekHigh") else "N/A"),
    ("52W Low", f"${info['fiftyTwoWeekLow']:.2f}" if info.get("fiftyTwoWeekLow") else "N/A"),
    ("Volume", f"{info.get('regularMarketVolume', 0):,}" if info.get("regularMarketVolume") else "N/A"),
]
for col, (label, value) in zip(m, metrics):
    col.metric(label, value)

st.divider()

# ── Tabs ──────────────────────────────────────────────────────────────────────

tab_chart, tab_watchlist, tab_financials, tab_about = st.tabs([
    "Price Chart", "Watchlist Overview", "Financials", "About"
])

# ── Price Chart tab ───────────────────────────────────────────────────────────

with tab_chart:
    df = hist.copy()

    # Compute indicators
    if show_sma20 and len(df) >= 20:
        df["SMA20"] = df["Close"].rolling(20).mean()
    if show_sma50 and len(df) >= 50:
        df["SMA50"] = df["Close"].rolling(50).mean()
    if show_sma200 and len(df) >= 200:
        df["SMA200"] = df["Close"].rolling(200).mean()
    if show_bb and len(df) >= 20:
        sma = df["Close"].rolling(20).mean()
        std = df["Close"].rolling(20).std()
        df["BB_upper"] = sma + 2 * std
        df["BB_lower"] = sma - 2 * std

    rows = 2 if show_volume else 1
    row_heights = [0.75, 0.25] if show_volume else [1.0]

    fig = make_subplots(
        rows=rows, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.04,
        row_heights=row_heights,
    )

    # Price trace
    if chart_type == "Candlestick":
        fig.add_trace(
            go.Candlestick(
                x=df.index,
                open=df["Open"],
                high=df["High"],
                low=df["Low"],
                close=df["Close"],
                name=selected_ticker,
                increasing_line_color="#26a69a",
                decreasing_line_color="#ef5350",
            ),
            row=1, col=1,
        )
    else:
        fig.add_trace(
            go.Scatter(
                x=df.index, y=df["Close"],
                mode="lines",
                name=selected_ticker,
                line=dict(color="#2196f3", width=1.5),
            ),
            row=1, col=1,
        )

    # Overlays
    overlay_colors = {"SMA20": "#ff9800", "SMA50": "#9c27b0", "SMA200": "#f44336"}
    for col_name, color in overlay_colors.items():
        if col_name in df.columns:
            fig.add_trace(
                go.Scatter(
                    x=df.index, y=df[col_name],
                    mode="lines", name=col_name,
                    line=dict(color=color, width=1.2, dash="dot"),
                ),
                row=1, col=1,
            )

    if "BB_upper" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df.index, y=df["BB_upper"],
                mode="lines", name="BB Upper",
                line=dict(color="#607d8b", width=1, dash="dash"),
                showlegend=True,
            ),
            row=1, col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=df.index, y=df["BB_lower"],
                mode="lines", name="BB Lower",
                line=dict(color="#607d8b", width=1, dash="dash"),
                fill="tonexty",
                fillcolor="rgba(96,125,139,0.08)",
                showlegend=True,
            ),
            row=1, col=1,
        )

    # Volume
    if show_volume:
        colors = [
            "#26a69a" if c >= o else "#ef5350"
            for c, o in zip(df["Close"], df["Open"])
        ]
        fig.add_trace(
            go.Bar(x=df.index, y=df["Volume"], name="Volume", marker_color=colors),
            row=2, col=1,
        )

    fig.update_layout(
        height=600,
        margin=dict(t=20, b=0, l=0, r=0),
        xaxis_rangeslider_visible=False,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    fig.update_xaxes(showgrid=True, gridcolor="rgba(128,128,128,0.15)")
    fig.update_yaxes(showgrid=True, gridcolor="rgba(128,128,128,0.15)")

    st.plotly_chart(fig, use_container_width=True)

    # Raw OHLCV data
    with st.expander("Raw OHLCV data"):
        st.dataframe(
            df[["Open", "High", "Low", "Close", "Volume"]].sort_index(ascending=False),
            use_container_width=True,
        )

# ── Watchlist Overview tab ────────────────────────────────────────────────────

with tab_watchlist:
    st.subheader("Watchlist Summary")

    if st.button("Refresh watchlist data"):
        st.cache_data.clear()

    rows = []
    progress = st.progress(0)
    for i, ticker in enumerate(st.session_state.watchlist):
        progress.progress((i + 1) / len(st.session_state.watchlist), text=f"Loading {ticker}…")
        inf = fetch_info(ticker)
        price = inf.get("currentPrice") or inf.get("regularMarketPrice")
        prev = inf.get("previousClose")
        chg = (price - prev) / prev * 100 if price and prev else None
        rows.append({
            "Ticker": ticker,
            "Name": inf.get("shortName", ticker),
            "Price": f"${price:.2f}" if price else "N/A",
            "Change %": f"{chg:+.2f}%" if chg is not None else "N/A",
            "Market Cap": fmt_large(inf.get("marketCap")),
            "P/E": fmt_ratio(inf.get("trailingPE")),
            "52W High": f"${inf['fiftyTwoWeekHigh']:.2f}" if inf.get("fiftyTwoWeekHigh") else "N/A",
            "52W Low": f"${inf['fiftyTwoWeekLow']:.2f}" if inf.get("fiftyTwoWeekLow") else "N/A",
        })
    progress.empty()

    wl_df = pd.DataFrame(rows)
    st.dataframe(wl_df, use_container_width=True, hide_index=True)

    # Mini sparklines
    st.subheader("7-Day Sparklines")
    spark_cols = st.columns(min(len(st.session_state.watchlist), 5))
    for i, ticker in enumerate(st.session_state.watchlist):
        col_idx = i % 5
        spark_df = fetch_history(ticker, "7d", "1h")
        if not spark_df.empty:
            close = spark_df["Close"]
            color = "#26a69a" if close.iloc[-1] >= close.iloc[0] else "#ef5350"
            spark_fig = go.Figure(go.Scatter(
                x=spark_df.index, y=close,
                mode="lines", line=dict(color=color, width=1.5),
                fill="tozeroy", fillcolor=f"rgba({'38,166,154' if color == '#26a69a' else '239,83,80'},0.15)",
            ))
            spark_fig.update_layout(
                height=100, margin=dict(t=0, b=0, l=0, r=0),
                xaxis=dict(visible=False), yaxis=dict(visible=False),
                plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                showlegend=False,
            )
            with spark_cols[col_idx]:
                st.caption(ticker)
                st.plotly_chart(spark_fig, use_container_width=True, key=f"spark_{ticker}_{i}")

# ── Financials tab ────────────────────────────────────────────────────────────

with tab_financials:
    st.subheader(f"Financials — {selected_ticker}")

    income, balance = fetch_financials(selected_ticker)

    if income is not None and not income.empty:
        st.markdown("**Income Statement (Annual)**")

        # Plot revenue and net income
        try:
            rev_row = next(
                (r for r in ["Total Revenue", "Revenue"] if r in income.index), None
            )
            ni_row = next(
                (r for r in ["Net Income", "Net Income Common Stockholders"] if r in income.index), None
            )
            if rev_row and ni_row:
                fin_df = pd.DataFrame({
                    "Revenue": income.loc[rev_row],
                    "Net Income": income.loc[ni_row],
                }).sort_index()
                fin_df.index = fin_df.index.astype(str).str[:10]

                fin_fig = go.Figure()
                fin_fig.add_trace(go.Bar(
                    x=fin_df.index, y=fin_df["Revenue"] / 1e9,
                    name="Revenue ($B)", marker_color="#2196f3"
                ))
                fin_fig.add_trace(go.Bar(
                    x=fin_df.index, y=fin_df["Net Income"] / 1e9,
                    name="Net Income ($B)", marker_color="#4caf50"
                ))
                fin_fig.update_layout(
                    barmode="group", height=350,
                    margin=dict(t=20, b=0, l=0, r=0),
                    yaxis_title="Billions USD",
                    plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                )
                fin_fig.update_xaxes(showgrid=False)
                fin_fig.update_yaxes(showgrid=True, gridcolor="rgba(128,128,128,0.15)")
                st.plotly_chart(fin_fig, use_container_width=True)
        except Exception:
            pass

        with st.expander("Full income statement"):
            st.dataframe(income, use_container_width=True)
    else:
        st.info("Income statement data not available for this ticker.")

    if balance is not None and not balance.empty:
        with st.expander("Balance sheet"):
            st.dataframe(balance, use_container_width=True)
    else:
        st.info("Balance sheet data not available for this ticker.")

# ── About tab ─────────────────────────────────────────────────────────────────

with tab_about:
    long_summary = info.get("longBusinessSummary")
    if long_summary:
        st.markdown(long_summary)
    else:
        st.info("No company description available.")

    about_cols = st.columns(3)
    about_fields = [
        ("Headquarters", f"{info.get('city', '')}, {info.get('state', '')} {info.get('country', '')}".strip(", ")),
        ("Website", info.get("website", "N/A")),
        ("Employees", f"{info.get('fullTimeEmployees', 0):,}" if info.get("fullTimeEmployees") else "N/A"),
        ("CEO", info.get("companyOfficers", [{}])[0].get("name", "N/A") if info.get("companyOfficers") else "N/A"),
        ("Revenue (TTM)", fmt_large(info.get("totalRevenue"))),
        ("Gross Margin", fmt_pct(info.get("grossMargins"))),
        ("Operating Margin", fmt_pct(info.get("operatingMargins"))),
        ("Profit Margin", fmt_pct(info.get("profitMargins"))),
        ("Return on Equity", fmt_pct(info.get("returnOnEquity"))),
    ]
    for i, (label, value) in enumerate(about_fields):
        about_cols[i % 3].markdown(f"**{label}:** {value}")
