
import pandas as pd
import plotly.express as px
import streamlit as st
import streamlit.components.v1 as components

from database.connection import load_market_data
from config.theme import (
    COLORS,
    render_header,
    render_metric_card,
)


@st.cache_data(ttl=300)
def get_stocks_data():
    query = """
        SELECT
            symbol,
            trade_date,
            close,
            adjusted_close,
            daily_return_pct,
            volume
        FROM market_daily_dbt
        ORDER BY trade_date
    """

    df = load_market_data(query)

    if df.empty:
        return df

    df["trade_date"] = pd.to_datetime(df["trade_date"])
    df["close"] = pd.to_numeric(df["close"], errors="coerce")
    df["adjusted_close"] = pd.to_numeric(
        df["adjusted_close"], errors="coerce"
    )
    df["daily_return_pct"] = pd.to_numeric(
        df["daily_return_pct"], errors="coerce"
    )
    df["volume"] = pd.to_numeric(df["volume"], errors="coerce")

    return df.dropna(subset=["symbol", "trade_date"])


def configure_chart(fig, height=380):
    fig.update_layout(
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(
            family="Inter, sans-serif",
            color=COLORS["text"],
        ),
        margin=dict(l=15, r=15, t=35, b=15),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
        ),
        hovermode="x unified",
        xaxis=dict(
            showgrid=False,
            color=COLORS["muted"],
        ),
        yaxis=dict(
            gridcolor="rgba(174, 202, 240, 0.10)",
            color=COLORS["muted"],
        ),
    )

    return fig


def format_brl(value):
    if pd.isna(value):
        return "N/A"

    return (
        f"R$ {value:,.2f}"
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )


def render_individual_analysis(df, symbol):
    asset_df = (
        df[df["symbol"] == symbol]
        .sort_values("trade_date")
        .copy()
    )

    if asset_df.empty:
        st.warning("No data available for this asset.")
        return

    first_row = asset_df.iloc[0]
    last_row = asset_df.iloc[-1]

    first_price = first_row["adjusted_close"]
    last_price = last_row["adjusted_close"]

    period_return = (
        ((last_price / first_price) - 1) * 100
        if pd.notna(first_price)
        and pd.notna(last_price)
        and first_price != 0
        else 0
    )

    highest_price = asset_df["adjusted_close"].max()
    lowest_price = asset_df["adjusted_close"].min()

    st.markdown("### Performance Overview")

    metric_cols = st.columns(4)

    with metric_cols[0]:
        render_metric_card(
            "LATEST PRICE",
            format_brl(last_row["close"]),
            f"Trading day: {last_row['trade_date']:%d/%m/%Y}",
        )

    with metric_cols[1]:
        render_metric_card(
            "PERIOD RETURN",
            f"{period_return:+.2f}%",
            "Based on adjusted closing prices",
            "positive" if period_return >= 0 else "negative",
        )

    with metric_cols[2]:
        render_metric_card(
            "HIGHEST PRICE",
            format_brl(highest_price),
            "Adjusted closing price",
        )

    with metric_cols[3]:
        render_metric_card(
            "LOWEST PRICE",
            format_brl(lowest_price),
            "Adjusted closing price",
        )

    st.markdown("### Price History")

    price_fig = px.line(
        asset_df,
        x="trade_date",
        y="adjusted_close",
        labels={
            "trade_date": "Date",
            "adjusted_close": "Adjusted Price (BRL)",
        },
        title=f"{symbol} — Adjusted Closing Price",
    )

    price_fig.update_traces(
        line=dict(color=COLORS["primary"], width=2.5),
        fill="tozeroy",
        fillcolor="rgba(101, 184, 255, 0.08)",
    )

    st.plotly_chart(
        configure_chart(price_fig, 420),
        use_container_width=True,
    )

    left_col, right_col = st.columns(2)

    with left_col:
        st.markdown("### Daily Returns")

        returns_fig = px.bar(
            asset_df,
            x="trade_date",
            y="daily_return_pct",
            labels={
                "trade_date": "Date",
                "daily_return_pct": "Daily Return (%)",
            },
        )

        returns_fig.update_traces(
            marker_color=[
                COLORS["green"] if value >= 0 else COLORS["red"]
                for value in asset_df["daily_return_pct"].fillna(0)
            ]
        )

        st.plotly_chart(
            configure_chart(returns_fig, 350),
            use_container_width=True,
        )

    with right_col:
        st.markdown("### Trading Volume")

        volume_fig = px.bar(
            asset_df,
            x="trade_date",
            y="volume",
            labels={
                "trade_date": "Date",
                "volume": "Volume",
            },
        )

        volume_fig.update_traces(
            marker_color=COLORS["cyan"],
            opacity=0.75,
        )

        st.plotly_chart(
            configure_chart(volume_fig, 350),
            use_container_width=True,
        )

    # Historical Quotes
    history = asset_df[
        [
            "trade_date",
            "symbol",
            "close",
            "adjusted_close",
            "daily_return_pct",
            "volume",
        ]
    ].copy()

    history["trade_date"] = history["trade_date"].dt.strftime(
        "%d/%m/%Y"
    )

    history = history.rename(
        columns={
            "trade_date": "Date",
            "symbol": "Symbol",
            "close": "Close (BRL)",
            "adjusted_close": "Adjusted Close (BRL)",
            "daily_return_pct": "Daily Return (%)",
            "volume": "Volume",
        }
    )

    st.markdown("### Historical Quotes")

    display_history = history.copy()

    records_json = (
        display_history.to_json(
            orient="records",
            date_format="iso",
            force_ascii=False,
        )
        .replace("</", "<\\/")
    )

    table_html = """
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">

        <style>
            * {
                box-sizing: border-box;
            }

            body {
                margin: 0;
                padding: 0;
                background: transparent;
                color: #F2F6FC;
                font-family: Inter, sans-serif;
            }

            .table-wrapper {
                width: 100%;
                overflow: hidden;
                border: 1px solid rgba(174, 202, 240, 0.13);
                border-radius: 16px;
                background: rgba(17, 29, 50, 0.72);
                padding: 8px;
            }

            .table-scroll {
                width: 100%;
                overflow-x: auto;
            }

            table {
                width: 100%;
                border-collapse: separate;
                border-spacing: 0;
                font-size: 13px;
                color: #F2F6FC;
            }

            th {
                background: rgba(101, 184, 255, 0.12);
                color: #91CFFF;
                font-weight: 600;
                text-align: left;
                padding: 15px 14px;
                border-bottom: 1px solid rgba(174, 202, 240, 0.16);
                white-space: nowrap;
                cursor: pointer;
                user-select: none;
            }

            th:hover {
                background: rgba(101, 184, 255, 0.22);
            }

            td {
                padding: 13px 14px;
                border-bottom: 1px solid rgba(174, 202, 240, 0.07);
                white-space: nowrap;
            }

            tbody tr:nth-child(even) td {
                background: rgba(255, 255, 255, 0.018);
            }

            tbody tr:hover td {
                background: rgba(101, 184, 255, 0.09);
            }

            tbody tr:last-child td {
                border-bottom: none;
            }

            .numeric {
                text-align: right;
            }

            .sort-indicator {
                margin-left: 5px;
                color: #65B8FF;
            }

            .pagination {
                display: flex;
                align-items: center;
                justify-content: space-between;
                flex-wrap: wrap;
                gap: 12px;
                padding: 15px 5px 5px;
                color: #91A2BA;
                font-size: 12px;
            }

            .pagination-controls {
                display: flex;
                align-items: center;
                gap: 8px;
            }

            .page-size-options {
                display: flex;
                gap: 5px;
            }

            button {
                background: rgba(101, 184, 255, 0.10);
                color: #F2F6FC;
                border: 1px solid rgba(174, 202, 240, 0.16);
                border-radius: 8px;
                padding: 7px 11px;
                font-size: 12px;
                cursor: pointer;
            }

            .page-size-btn {
                min-width: 34px;
                background: rgba(101, 184, 255, 0.06);
                color: #91A2BA;
            }

            .page-size-btn.active {
                background: rgba(101, 184, 255, 0.22);
                color: #65B8FF;
                border-color: rgba(101, 184, 255, 0.45);
                font-weight: 600;
            }

            button:hover:not(:disabled) {
                background: rgba(101, 184, 255, 0.22);
                border-color: #65B8FF;
            }

            button:disabled {
                opacity: 0.35;
                cursor: not-allowed;
            }

            @media (max-width: 650px) {
                .pagination {
                    flex-direction: column;
                    align-items: flex-start;
                }

                .pagination-controls {
                    flex-wrap: wrap;
                }
            }
        </style>
    </head>

    <body>
        <div class="table-wrapper">

            <div class="pagination">
                <div id="page-info"></div>

                <div class="pagination-controls">
                    <span>Rows:</span>

                    <div class="page-size-options">
                        <button class="page-size-btn active"
                                data-size="10" type="button">10</button>
                        <button class="page-size-btn"
                                data-size="20" type="button">20</button>
                        <button class="page-size-btn"
                                data-size="50" type="button">50</button>
                    </div>

                    <button id="previous" type="button">Previous</button>
                    <span id="page-number"></span>
                    <button id="next" type="button">Next</button>
                </div>
            </div>

            <div class="table-scroll">
                <table>
                    <thead>
                        <tr id="header"></tr>
                    </thead>
                    <tbody id="table-body"></tbody>
                </table>
            </div>

        </div>

        <script>
            const rows = __DATA__;

            const columns = [
                { key: "Date", label: "Date", type: "date" },
                { key: "Symbol", label: "Symbol", type: "text" },
                { key: "Close (BRL)", label: "Close (BRL)", type: "number" },
                { key: "Adjusted Close (BRL)", label: "Adjusted Close (BRL)", type: "number" },
                { key: "Daily Return (%)", label: "Daily Return (%)", type: "number" },
                { key: "Volume", label: "Volume", type: "number" }
            ];

            let sortKey = "Date";
            let sortDirection = 1;
            let currentPage = 1;
            let pageSize = 10;

            function dateValue(value) {
                const parts = value.split("/");

                return new Date(
                    Number(parts[2]),
                    Number(parts[1]) - 1,
                    Number(parts[0])
                ).getTime();
            }

            function formatValue(column, value) {
                if (value === null || value === undefined) {
                    return "—";
                }

                if (column.key === "Date" || column.key === "Symbol") {
                    return String(value);
                }

                if (
                    column.key === "Close (BRL)" ||
                    column.key === "Adjusted Close (BRL)"
                ) {
                    return "R$ " + Number(value).toLocaleString(
                        "pt-BR",
                        {
                            minimumFractionDigits: 2,
                            maximumFractionDigits: 2
                        }
                    );
                }

                if (column.key === "Daily Return (%)") {
                    return Number(value).toFixed(2) + "%";
                }

                if (column.key === "Volume") {
                    return Number(value).toLocaleString("pt-BR", {
                        maximumFractionDigits: 0
                    });
                }

                return String(value);
            }

            function sortedRows() {
                return [...rows].sort((a, b) => {
                    const first = a[sortKey];
                    const second = b[sortKey];

                    let comparison = 0;

                    if (sortKey === "Date") {
                        comparison = dateValue(first) - dateValue(second);
                    } else if (
                        typeof first === "number" &&
                        typeof second === "number"
                    ) {
                        comparison = first - second;
                    } else {
                        comparison = String(first).localeCompare(
                            String(second)
                        );
                    }

                    return comparison * sortDirection;
                });
            }

            function renderTable() {
                const ordered = sortedRows();

                const totalPages = Math.max(
                    1,
                    Math.ceil(ordered.length / pageSize)
                );

                currentPage = Math.min(currentPage, totalPages);

                const start = (currentPage - 1) * pageSize;
                const pageRows = ordered.slice(start, start + pageSize);

                const header = document.getElementById("header");
                header.innerHTML = "";

                columns.forEach(column => {
                    const th = document.createElement("th");
                    th.textContent = column.label;

                    if (column.key === sortKey) {
                        const indicator = document.createElement("span");

                        indicator.className = "sort-indicator";
                        indicator.textContent =
                            sortDirection === 1 ? "▲" : "▼";

                        th.appendChild(indicator);
                    }

                    th.onclick = () => {
                        if (sortKey === column.key) {
                            sortDirection *= -1;
                        } else {
                            sortKey = column.key;
                            sortDirection = 1;
                        }

                        currentPage = 1;
                        renderTable();
                    };

                    header.appendChild(th);
                });

                const body = document.getElementById("table-body");
                body.innerHTML = "";

                pageRows.forEach(record => {
                    const tr = document.createElement("tr");

                    columns.forEach(column => {
                        const td = document.createElement("td");

                        td.textContent = formatValue(
                            column,
                            record[column.key]
                        );

                        if (column.type === "number") {
                            td.className = "numeric";
                        }

                        tr.appendChild(td);
                    });

                    body.appendChild(tr);
                });

                document.getElementById("page-info").textContent =
                    "Showing " +
                    (ordered.length ? start + 1 : 0) +
                    "–" +
                    Math.min(start + pageSize, ordered.length) +
                    " of " +
                    ordered.length +
                    " records";

                document.getElementById("page-number").textContent =
                    "Page " + currentPage + " of " + totalPages;

                document.getElementById("previous").disabled =
                    currentPage <= 1;

                document.getElementById("next").disabled =
                    currentPage >= totalPages;
            }

            document.getElementById("previous").onclick = () => {
                if (currentPage > 1) {
                    currentPage--;
                    renderTable();
                }
            };

            document.getElementById("next").onclick = () => {
                const totalPages = Math.ceil(rows.length / pageSize);

                if (currentPage < totalPages) {
                    currentPage++;
                    renderTable();
                }
            };

            document.querySelectorAll(".page-size-btn").forEach(button => {
                button.onclick = () => {
                    pageSize = Number(button.dataset.size);
                    currentPage = 1;

                    document.querySelectorAll(".page-size-btn").forEach(
                        item => {
                            item.classList.toggle("active", item === button);
                        }
                    );

                    renderTable();
                };
            });

            renderTable();
        </script>
    </body>
    </html>
    """

    table_html = table_html.replace("__DATA__", records_json)

    components.html(
        table_html,
        height=570,
        scrolling=True,
    )


def render_comparison_analysis(df, selected_symbols):
    comparison_df = df[
        df["symbol"].isin(selected_symbols)
    ].copy()

    comparison_df = comparison_df.sort_values(
        ["symbol", "trade_date"]
    )

    comparison_df["normalized_price"] = (
        comparison_df.groupby("symbol")["adjusted_close"]
        .transform(
            lambda series: (
                series / series.iloc[0] * 100
                if pd.notna(series.iloc[0]) and series.iloc[0] != 0
                else series * 0
            )
        )
    )

    st.markdown("### Relative Performance")

    fig = px.line(
        comparison_df,
        x="trade_date",
        y="normalized_price",
        color="symbol",
        labels={
            "trade_date": "Date",
            "normalized_price": "Performance Index (Base 100)",
            "symbol": "Asset",
        },
    )

    fig.add_hline(
        y=100,
        line_dash="dash",
        line_color=COLORS["muted"],
        opacity=0.5,
    )

    st.plotly_chart(
        configure_chart(fig, 450),
        use_container_width=True,
    )

    st.markdown("### Performance Comparison")

    performance = []

    for symbol in selected_symbols:
        asset = (
            comparison_df[
                comparison_df["symbol"] == symbol
            ]
            .sort_values("trade_date")
        )

        if asset.empty:
            continue

        first_price = asset["adjusted_close"].iloc[0]
        last_price = asset["adjusted_close"].iloc[-1]

        if (
            pd.isna(first_price)
            or pd.isna(last_price)
            or first_price == 0
        ):
            continue

        performance.append(
            {
                "Asset": symbol,
                "Period Return (%)": (
                    (last_price / first_price) - 1
                ) * 100,
            }
        )

    if performance:
        performance_df = pd.DataFrame(performance)

        performance_fig = px.bar(
            performance_df.sort_values("Period Return (%)"),
            x="Period Return (%)",
            y="Asset",
            orientation="h",
            color="Period Return (%)",
            color_continuous_scale=[
                COLORS["red"],
                COLORS["muted"],
                COLORS["green"],
            ],
        )

        performance_fig.update_layout(
            coloraxis_showscale=False,
        )

        st.plotly_chart(
            configure_chart(performance_fig, 300),
            use_container_width=True,
        )


def main():
    render_header(
        "Stocks",
        "Explore historical prices, returns and trading activity.",
        eyebrow="EQUITY MARKETS",
    )

    df = get_stocks_data()

    if df.empty:
        st.warning("No stock market data available.")
        return

    min_date = df["trade_date"].min().date()
    max_date = df["trade_date"].max().date()

    symbols = sorted(
        df["symbol"].dropna().unique().tolist()
    )

    mode_col, asset_col = st.columns([1, 2])

    with mode_col:
        analysis_mode = st.selectbox(
            "Analysis Mode",
            ["Individual Asset", "Compare Assets"],
        )

    with asset_col:
        if analysis_mode == "Individual Asset":
            selected_symbols = [
                st.selectbox("Select Asset", symbols)
            ]
        else:
            selected_symbols = st.multiselect(
                "Select Assets",
                options=symbols,
                default=symbols,
            )

    st.session_state.setdefault(
        "stocks_date_range",
        (min_date, max_date),
    )

    def reset_filters():
        st.session_state["stocks_date_range"] = (
            min_date,
            max_date,
        )

    date_col, reset_col = st.columns([5, 1])

    with date_col:
        selected_period = st.date_input(
            "Period",
            min_value=min_date,
            max_value=max_date,
            format="DD/MM/YYYY",
            key="stocks_date_range",
        )

    with reset_col:
        st.write("")
        st.button(
            "Reset",
            use_container_width=True,
            on_click=reset_filters,
        )

    if not selected_symbols:
        st.info("Select at least one asset to continue.")
        return

    if not isinstance(selected_period, (tuple, list)) or len(selected_period) != 2:
        st.info("Select a start and end date.")
        return

    start_date, end_date = selected_period

    filtered_df = df[
        (df["trade_date"].dt.date >= start_date)
        & (df["trade_date"].dt.date <= end_date)
        & (df["symbol"].isin(selected_symbols))
    ].copy()

    if filtered_df.empty:
        st.warning("No data found for the selected filters.")
        return

    st.divider()

    if analysis_mode == "Individual Asset":
        render_individual_analysis(
            filtered_df,
            selected_symbols[0],
        )
    else:
        render_comparison_analysis(
            filtered_df,
            selected_symbols,
        )

    st.caption(
        "Source: Market Data Warehouse · "
        f"Showing {len(filtered_df):,} records."
    )


main()
