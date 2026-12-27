
import pandas as pd
import plotly.express as px
import streamlit as st

from database.connection import load_market_data
from config.theme import render_header, render_metric_card


@st.cache_data(ttl=300)
def get_overview_data():
    query = """
        SELECT
            symbol,
            trade_date,
            close,
            adjusted_close,
            daily_return_pct,
            volume
        FROM market_daily_dbt
        ORDER BY trade_date, symbol
    """

    return load_market_data(query)


def return_accent(value):
    """Pick the metric-card accent from the actual sign of the return."""
    if value > 0:
        return "positive"
    if value < 0:
        return "negative"
    return "neutral"


def configure_chart(fig, height=380):
    fig.update_layout(
        template="plotly_dark",
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(
            family="Inter, sans-serif",
            color="#B7C5D9",
            size=11,
        ),
        margin=dict(l=15, r=15, t=25, b=15),
        hovermode="x unified",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
        ),
        xaxis=dict(
            showgrid=False,
            zeroline=False,
        ),
        yaxis=dict(
            gridcolor="rgba(174,202,240,0.10)",
            zeroline=False,
        ),
    )

    return fig


render_header(
    "Market Overview",
    "A consolidated view of Brazilian financial markets and asset performance.",
)

st.write("")

df = get_overview_data()

if df.empty:
    st.warning(
        "No market data available. Check the database connection "
        "and the market_daily_dbt model."
    )
    st.stop()


df["trade_date"] = pd.to_datetime(df["trade_date"])


# --------------------------------------------------
# FILTERS
# --------------------------------------------------

min_date = df["trade_date"].min().date()
max_date = df["trade_date"].max().date()

all_symbols = sorted(df["symbol"].dropna().unique())

# Default filter values
st.session_state.setdefault(
    "overview_date_range",
    (min_date, max_date),
)

st.session_state.setdefault(
    "overview_selected_symbols",
    all_symbols,
)

filter_col, reset_col = st.columns([5, 1])

with filter_col:
    selected_period = st.date_input(
        "Period",
        min_value=min_date,
        max_value=max_date,
        format="DD/MM/YYYY",
        key="overview_date_range",
    )

def reset_filters():
    st.session_state["overview_date_range"] = (
        min_date,
        max_date,
    )

    st.session_state["overview_selected_symbols"] = (
        all_symbols
    )


with reset_col:
    st.button(
        "Reset",
        use_container_width=True,
        help="Restore all filters to their default values.",
        on_click=reset_filters,
    )

if len(selected_period) != 2:
    st.stop()

start_date, end_date = selected_period

if start_date > end_date:
    st.warning("The start date cannot be after the end date.")
    st.stop()

df = df[
    df["trade_date"].dt.date.between(start_date, end_date)
].copy()

if df.empty:
    st.warning(
        "No market data available for the selected date range."
    )
    st.stop()


# --------------------------------------------------
# FILTERED METRICS
# --------------------------------------------------

latest_date = df["trade_date"].max()

latest_data = df[
    df["trade_date"] == latest_date
].copy()

symbols = sorted(df["symbol"].dropna().unique())

returns = latest_data.dropna(
    subset=["daily_return_pct"]
)

best_asset = (
    returns.loc[returns["daily_return_pct"].idxmax()]
    if not returns.empty
    else None
)

worst_asset = (
    returns.loc[returns["daily_return_pct"].idxmin()]
    if not returns.empty
    else None
)


col1, col2, col3, col4 = st.columns(4, gap="medium")

with col1:
    render_metric_card(
        "MONITORED ASSETS",
        str(len(symbols)),
        "Assets in the selected period",
        "neutral",
    )

with col2:
    render_metric_card(
        "LATEST TRADING DAY",
        latest_date.strftime("%d/%m/%Y"),
        "Latest session in selected period",
        "neutral",
    )

with col3:
    if best_asset is not None:
        best_value = float(best_asset["daily_return_pct"])

        render_metric_card(
            "TOP PERFORMER",
            best_asset["symbol"],
            f"{best_value:+.2f}% daily return",
            return_accent(best_value),
        )
    else:
        render_metric_card(
            "TOP PERFORMER",
            "N/A",
            "No return data available",
        )

with col4:
    if worst_asset is not None:
        worst_value = float(worst_asset["daily_return_pct"])

        render_metric_card(
            "LOWEST PERFORMER",
            worst_asset["symbol"],
            f"{worst_value:+.2f}% daily return",
            return_accent(worst_value),
        )
    else:
        render_metric_card(
            "LOWEST PERFORMER",
            "N/A",
            "No return data available",
        )


st.write("")
st.write("")

left, right = st.columns([1.65, 1], gap="large")


with left:
    with st.container(border=True):
        st.subheader("Price Performance")
        st.caption("Historical adjusted closing prices")

        selected_symbols = st.multiselect(
            "Select assets",
            options=all_symbols,
            default=all_symbols,
            label_visibility="collapsed",
            key="overview_selected_symbols",
        )

        if selected_symbols:
            price_data = df[
                df["symbol"].isin(selected_symbols)
            ]

            fig = px.line(
                price_data,
                x="trade_date",
                y="adjusted_close",
                color="symbol",
                labels={
                    "trade_date": "Date",
                    "adjusted_close": "Adjusted price (BRL)",
                    "symbol": "Asset",
                },
            )

            fig.update_traces(
                line=dict(width=2.3),
                hovertemplate=(
                    "%{x|%d/%m/%Y}<br>"
                    "BRL %{y:.2f}<extra>%{fullData.name}</extra>"
                ),
            )

            fig = configure_chart(fig, 390)

            st.plotly_chart(
                fig,
                use_container_width=True,
            )
        else:
            st.info("Select at least one asset.")


with right:
    with st.container(border=True):
        st.subheader("Daily Returns")
        st.caption(
            f"Performance on {latest_date.strftime('%d/%m/%Y')}"
        )

        performance = latest_data[
            ["symbol", "daily_return_pct"]
        ].dropna()

        if not performance.empty:
            performance = performance.sort_values(
                "daily_return_pct",
                ascending=True,
            )

            performance["color_group"] = performance[
                "daily_return_pct"
            ].apply(
                lambda value: (
                    "Positive" if value >= 0 else "Negative"
                )
            )

            fig = px.bar(
                performance,
                x="daily_return_pct",
                y="symbol",
                orientation="h",
                color="color_group",
                color_discrete_map={
                    "Positive": "#36D6A0",
                    "Negative": "#FF7185",
                },
                labels={
                    "daily_return_pct": "Return (%)",
                    "symbol": "Asset",
                    "color_group": "Performance",
                },
            )

            fig.update_traces(
                marker_line_width=0,
                hovertemplate=(
                    "%{y}<br>%{x:.2f}%<extra></extra>"
                ),
            )

            fig = configure_chart(fig, 390)

            fig.update_layout(
                showlegend=False,
            )

            st.plotly_chart(
                fig,
                use_container_width=True,
            )
        else:
            st.info("No daily returns available.")


st.caption(
    f"Data source: market_daily_dbt · "
    f"Selected period: {start_date.strftime('%d/%m/%Y')} "
    f"to {end_date.strftime('%d/%m/%Y')} · "
    f"Last available date: {latest_date.strftime('%d/%m/%Y')}"
)
