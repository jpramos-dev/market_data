
import streamlit as st

from config.theme import (
    apply_custom_style,
    configure_page,
    render_sidebar_brand,
)


configure_page()
apply_custom_style()
render_sidebar_brand()


overview_page = st.Page(
    "pages/1_Overview.py",
    title="Overview",
    icon=":material/dashboard:",
    default=True,
)

stocks_page = st.Page(
    "pages/2_Stocks.py",
    title="Stocks",
    icon=":material/show_chart:",
)

indicators_page = st.Page(
    "pages/3_Economic_Indicators.py",
    title="Economic Indicators",
    icon=":material/public:",
)


navigation = st.navigation(
    {
        "MARKET": [
            overview_page,
            stocks_page,
            indicators_page,
        ]
    },
    position="sidebar",
)

navigation.run()
