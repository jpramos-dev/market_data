
import json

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


# --------------------------------------------------
# DATA
# --------------------------------------------------

INDICATOR_INFO = {
    "selic": {
        "name": "Selic Daily Rate",
        "card_name": "SELIC DAILY",
        "unit": "Daily rate (%)",
        "description": "Daily percentage rate",
        "format": "percent",
        "color": COLORS["primary"],
    },
    "ipca": {
        "name": "IPCA",
        "card_name": "IPCA MONTHLY",
        "unit": "Monthly variation (%)",
        "description": "Monthly inflation rate",
        "format": "percent",
        "color": COLORS["green"],
    },
    "dolar": {
        "name": "USD/BRL",
        "card_name": "USD / BRL",
        "unit": "Exchange rate (BRL)",
        "description": "Brazilian reais per US dollar",
        "format": "currency",
        "color": COLORS["cyan"],
    },
}


@st.cache_data(ttl=300)
def get_indicators_data():
    query = """
        SELECT
            indicator,
            date,
            value
        FROM indicators
        ORDER BY date
    """

    df = load_market_data(query)

    if df.empty:
        return df

    df["indicator"] = (
        df["indicator"]
        .astype(str)
        .str.lower()
        .str.strip()
    )

    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce",
    )

    df["value"] = pd.to_numeric(
        df["value"],
        errors="coerce",
    )

    df = df.dropna(
        subset=["indicator", "date", "value"]
    )

    df = df[
        df["indicator"].isin(INDICATOR_INFO)
    ].copy()

    return df.sort_values(
        ["indicator", "date"]
    )


# --------------------------------------------------
# FORMATTING
# --------------------------------------------------

def format_brl(value):
    if pd.isna(value):
        return "N/A"

    return (
        f"R$ {value:,.4f}"
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )


def format_percent(value, decimals=4):
    if pd.isna(value):
        return "N/A"

    return f"{value:.{decimals}f}%".replace(".", ",")


def format_indicator_value(indicator, value):
    if indicator == "dolar":
        return format_brl(value)

    if indicator == "selic":
        return format_percent(value, 6)

    return format_percent(value, 2)


def format_date(value):
    return value.strftime("%d/%m/%Y")


# --------------------------------------------------
# CHART CONFIGURATION
# --------------------------------------------------

def configure_chart(fig, height=420):
    fig.update_layout(
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(
            family="Inter, sans-serif",
            color=COLORS["text"],
        ),
        margin=dict(
            l=15,
            r=15,
            t=35,
            b=15,
        ),
        hovermode="x unified",
        showlegend=False,
        xaxis=dict(
            showgrid=False,
            color=COLORS["muted"],
            zeroline=False,
        ),
        yaxis=dict(
            gridcolor="rgba(174, 202, 240, 0.10)",
            color=COLORS["muted"],
            zeroline=False,
        ),
    )

    return fig


# --------------------------------------------------
# HISTORICAL TABLE
# --------------------------------------------------

def render_history_table(df, indicator):
    history = df[
        ["date", "value"]
    ].copy()

    history = history.sort_values(
        "date",
        ascending=False,
    )

    history["date"] = history["date"].dt.strftime(
        "%Y-%m-%d"
    )

    history = history.rename(
        columns={
            "date": "Date",
            "value": "Value",
        }
    )

    records_json = (
        history.to_json(
            orient="records",
            force_ascii=False,
        )
        .replace("</", "<\\/")
    )

    unit = (
        "BRL"
        if indicator == "dolar"
        else "%"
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
            const unit = "__UNIT__";

            const columns = [
                { key: "Date", label: "Date", type: "date" },
                { key: "Value", label: "Value", type: "number" }
            ];

            let sortKey = "Date";
            let sortDirection = -1;
            let currentPage = 1;
            let pageSize = 10;

            function formatValue(column, value) {
                if (value === null || value === undefined) {
                    return "—";
                }

                if (column.key === "Date") {
                    const parts = value.split("-");

                    return (
                        parts[2] + "/" +
                        parts[1] + "/" +
                        parts[0]
                    );
                }

                const number = Number(value);

                if (unit === "BRL") {
                    return "R$ " + number.toLocaleString(
                        "pt-BR",
                        {
                            minimumFractionDigits: 4,
                            maximumFractionDigits: 4
                        }
                    );
                }

                return number.toLocaleString(
                    "pt-BR",
                    {
                        minimumFractionDigits: 2,
                        maximumFractionDigits: 6
                    }
                ) + "%";
            }

            function sortedRows() {
                return [...rows].sort((a, b) => {
                    let comparison = 0;

                    if (sortKey === "Date") {
                        comparison = a.Date.localeCompare(b.Date);
                    } else {
                        comparison = Number(a.Value) - Number(b.Value);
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

                const pageRows = ordered.slice(
                    start,
                    start + pageSize
                );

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
                            item.classList.toggle(
                                "active",
                                item === button
                            );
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

    table_html = (
        table_html
        .replace("__DATA__", records_json)
        .replace("__UNIT__", unit)
    )

    components.html(
        table_html,
        height=570,
        scrolling=True,
    )


# --------------------------------------------------
# MAIN PAGE
# --------------------------------------------------

def main():
    render_header(
        "Economic Indicators",
        "Monitor Brazilian macroeconomic indicators and historical trends.",
        eyebrow="MACROECONOMIC DATA",
    )

    df = get_indicators_data()

    if df.empty:
        st.warning(
            "No economic indicator data available. "
            "Check the database connection and indicators table."
        )
        return

    st.write("")

    # --------------------------------------------------
    # LATEST INDICATOR METRICS
    # --------------------------------------------------

    latest_data = (
        df.sort_values("date")
        .groupby("indicator", as_index=False)
        .tail(1)
        .set_index("indicator")
    )

    metric_cols = st.columns(3, gap="medium")

    metric_order = [
        "selic",
        "ipca",
        "dolar",
    ]

    for col, indicator in zip(metric_cols, metric_order):
        with col:
            if indicator not in latest_data.index:
                render_metric_card(
                    INDICATOR_INFO[indicator]["card_name"],
                    "N/A",
                    "No data available",
                )
                continue

            latest = latest_data.loc[indicator]

            render_metric_card(
                INDICATOR_INFO[indicator]["card_name"],
                format_indicator_value(
                    indicator,
                    latest["value"],
                ),
                f"Latest observation: {format_date(latest['date'])}",
                "neutral",
            )

    st.write("")
    st.write("")

    # --------------------------------------------------
    # ANALYSIS FILTERS
    # --------------------------------------------------

    mode_col, description_col = st.columns([1, 2])

    with mode_col:
        selected_indicator = st.selectbox(
            "Analysis Mode",
            options=list(INDICATOR_INFO.keys()),
            format_func=lambda value: INDICATOR_INFO[value]["name"],
            key="economic_selected_indicator",
        )

    indicator_df = df[
        df["indicator"] == selected_indicator
    ].copy()

    if indicator_df.empty:
        st.warning("No data available for this indicator.")
        return

    with description_col:
        st.write("")
        st.caption(
            INDICATOR_INFO[selected_indicator]["description"]
            + " · "
            + INDICATOR_INFO[selected_indicator]["unit"]
        )

    min_date = indicator_df["date"].min().date()
    max_date = indicator_df["date"].max().date()

    date_key = f"economic_indicators_date_range_{selected_indicator}"

    default_range = (min_date, max_date)

    if date_key not in st.session_state:
        st.session_state[date_key] = default_range
    else:
        current_range = st.session_state[date_key]

        if (
            not isinstance(current_range, (tuple, list))
            or len(current_range) != 2
            or current_range[0] < min_date
            or current_range[1] > max_date
        ):
            st.session_state[date_key] = default_range

    def reset_filters():
        st.session_state[date_key] = default_range

    date_col, reset_col = st.columns([5, 1])

    with date_col:
        selected_period = st.date_input(
            "Period",
            min_value=min_date,
            max_value=max_date,
            format="DD/MM/YYYY",
            key=date_key,
        )

    with reset_col:
        st.write("")
        st.button(
            "Reset",
            use_container_width=True,
            help="Restore the default date range.",
            on_click=reset_filters,
        )

    if (
        not isinstance(selected_period, (tuple, list))
        or len(selected_period) != 2
    ):
        st.info("Select a start and end date.")
        return

    start_date, end_date = selected_period

    if start_date > end_date:
        st.warning("The start date cannot be after the end date.")
        return

    filtered_df = indicator_df[
        indicator_df["date"].dt.date.between(
            start_date,
            end_date,
        )
    ].copy()

    if filtered_df.empty:
        st.warning(
            "No data available for the selected date range."
        )
        return

    st.divider()

    # --------------------------------------------------
    # HISTORICAL ANALYSIS
    # --------------------------------------------------

    st.markdown("### Historical Analysis")

    st.caption(
        f"{INDICATOR_INFO[selected_indicator]['name']} · "
        f"{len(filtered_df):,} observations"
    )

    chart_data = filtered_df.sort_values("date")

    if selected_indicator == "ipca":
        fig = px.bar(
            chart_data,
            x="date",
            y="value",
            labels={
                "date": "Date",
                "value": "Monthly variation (%)",
            },
        )

        fig.update_traces(
            marker_color=INDICATOR_INFO[selected_indicator]["color"],
            opacity=0.85,
            hovertemplate=(
                "%{x|%d/%m/%Y}<br>"
                "%{y:.2f}%<extra></extra>"
            ),
        )

    else:
        fig = px.line(
            chart_data,
            x="date",
            y="value",
            labels={
                "date": "Date",
                "value": INDICATOR_INFO[selected_indicator]["unit"],
            },
        )

        fig.update_traces(
            line=dict(
                color=INDICATOR_INFO[selected_indicator]["color"],
                width=2.5,
            ),
            fill="tozeroy",
            fillcolor="rgba(101, 184, 255, 0.08)",
            hovertemplate=(
                "%{x|%d/%m/%Y}<br>"
                "%{y:.6f}<extra></extra>"
            ),
        )

    fig = configure_chart(fig, 430)

    st.plotly_chart(
        fig,
        use_container_width=True,
    )

    # --------------------------------------------------
    # HISTORICAL DATA
    # --------------------------------------------------

    st.write("")
    st.markdown("### Historical Data")

    render_history_table(
        filtered_df,
        selected_indicator,
    )

    st.caption(
        "Source: Brazilian Central Bank (BCB) · "
        f"Selected period: {format_date(pd.Timestamp(start_date))} "
        f"to {format_date(pd.Timestamp(end_date))} · "
        f"Showing {len(filtered_df):,} records."
    )


main()
