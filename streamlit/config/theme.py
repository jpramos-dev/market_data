
import streamlit as st


COLORS = {
    "background": "#080F1E",
    "surface": "#111D32",
    "surface_light": "#192943",
    "primary": "#65B8FF",
    "cyan": "#65D8E8",
    "green": "#36D6A0",
    "red": "#FF7185",
    "text": "#F2F6FC",
    "muted": "#91A2BA",
    "border": "rgba(174, 202, 240, 0.13)",
}


def configure_page():
    st.set_page_config(
        page_title="Market Data",
        page_icon=":material/monitoring:",
        layout="wide",
        initial_sidebar_state="expanded",
    )


def apply_custom_style():
    st.markdown(
        """
        <style>
        @import url(
            'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap'
        );

        :root {
            --background: #080F1E;
            --surface: rgba(19, 33, 55, 0.70);
            --surface-strong: rgba(25, 43, 67, 0.82);
            --primary: #65B8FF;
            --cyan: #65D8E8;
            --green: #36D6A0;
            --red: #FF7185;
            --text: #F2F6FC;
            --muted: #91A2BA;
            --border: rgba(174, 202, 240, 0.13);
        }

        html, body, [class*="css"] {
            font-family: 'Inter', sans-serif;
        }

        .stApp {
            background:
                radial-gradient(
                    ellipse at 12% 0%,
                    rgba(48, 103, 165, 0.22),
                    transparent 38%
                ),
                radial-gradient(
                    ellipse at 90% 15%,
                    rgba(69, 71, 154, 0.16),
                    transparent 35%
                ),
                linear-gradient(
                    135deg,
                    #080F1E 0%,
                    #0B1425 50%,
                    #0A1020 100%
                );
            color: var(--text);
        }

[data-testid="stHeader"] {
    background: transparent !important;
}


        [data-testid="stMainBlockContainer"] {
            max-width: 1500px;          
            padding-top: 2.5rem;
            padding-bottom: 3rem;
        }

        [data-testid="stSidebar"] {
            background: rgba(9, 18, 33, 0.88);
            border-right: 1px solid var(--border);
            backdrop-filter: blur(24px);
            -webkit-backdrop-filter: blur(24px);
        }

        [data-testid="stSidebar"] > div:first-child {
            background: transparent;
        }

        [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {
            color: var(--muted);
        }

        [data-testid="stSidebarNav"] {
            padding-top: 1rem;
        }

        [data-testid="stSidebarNav"] a {
            border-radius: 12px;
            margin: 5px 10px;
            transition: all 0.2s ease;
        }

        [data-testid="stSidebarNav"] a:hover {
            background: rgba(101, 184, 255, 0.10);
        }

        [data-testid="stSidebarNav"] a[aria-current="page"] {
            background: rgba(101, 184, 255, 0.15);
            border: 1px solid rgba(101, 184, 255, 0.20);
        }

        h1, h2, h3 {
            color: var(--text) !important;
            letter-spacing: -0.035em;
        }

        h1 {
            font-size: 2.2rem !important;
            font-weight: 800 !important;
        }

        h2 {
            font-size: 1.35rem !important;
            font-weight: 700 !important;
        }

        h3 {
            font-size: 1.05rem !important;
            font-weight: 600 !important;
        }

        p, label, span {
            color: inherit;
        }

        [data-testid="stCaptionContainer"] {
            color: var(--muted);
        }

        [data-testid="stMetric"] {
            background: transparent;
        }

        [data-testid="stVerticalBlockBorderWrapper"] {
            background: var(--surface);
            border: 1px solid var(--border);
            border-radius: 20px;
            backdrop-filter: blur(22px);
            -webkit-backdrop-filter: blur(22px);
            box-shadow:
                0 12px 36px rgba(0, 0, 0, 0.16),
                inset 0 1px 0 rgba(255, 255, 255, 0.045);
        }

        [data-testid="stSelectbox"] > div > div,
        [data-testid="stMultiSelect"] > div > div,
        [data-testid="stDateInput"] > div > div {
            background: rgba(24, 40, 63, 0.78);
            border: 1px solid var(--border);
            border-radius: 12px;
        }

        [data-baseweb="tag"] {
            background: rgba(65, 139, 207, 0.25) !important;
            border-radius: 8px !important;
        }

        [data-testid="stButton"] button {
            border-radius: 12px;
            border: 1px solid var(--border);
            background: rgba(101, 184, 255, 0.13);
            color: var(--text);
            transition: all 0.2s ease;
        }

        [data-testid="stButton"] button:hover {
            border-color: var(--primary);
            background: rgba(101, 184, 255, 0.22);
            color: white;
        }

        [data-testid="stPlotlyChart"] {
            border-radius: 16px;
            overflow: hidden;
        }

        hr {
            border-color: var(--border);
        }

        .brand {
            padding: 1.2rem 0.7rem 2rem 0.7rem;
        }

        .brand-title {
            font-size: 1.15rem;
            font-weight: 800;
            letter-spacing: 0.08em;
            color: #F2F6FC;
        }

        .brand-subtitle {
            color: #91A2BA;
            font-size: 0.70rem;
            letter-spacing: 0.12em;
            text-transform: uppercase;
            margin-top: 5px;
        }

        .page-eyebrow {
            color: #65B8FF;
            font-size: 0.72rem;
            font-weight: 700;
            letter-spacing: 0.16em;
            text-transform: uppercase;
            margin-bottom: 0.55rem;
        }

        .page-description {
            color: #91A2BA;
            font-size: 0.95rem;
            margin-top: -0.7rem;
        }

        .glass-card {
            background:
                linear-gradient(
                    145deg,
                    rgba(34, 56, 86, 0.76),
                    rgba(15, 28, 47, 0.72)
                );
            border: 1px solid rgba(174, 202, 240, 0.15);
            border-radius: 20px;
            padding: 22px;
            min-height: 135px;
            backdrop-filter: blur(22px);
            -webkit-backdrop-filter: blur(22px);
            box-shadow:
                0 12px 32px rgba(0, 0, 0, 0.17),
                inset 0 1px 0 rgba(255, 255, 255, 0.07);
            transition:
                transform 0.2s ease,
                border-color 0.2s ease;
        }

        .glass-card:hover {
            transform: translateY(-3px);
            border-color: rgba(101, 184, 255, 0.35);
        }

        .metric-label {
            color: #91A2BA;
            font-size: 0.78rem;
            font-weight: 500;
            margin-bottom: 14px;
        }

        .metric-value {
            color: #F2F6FC;
            font-size: clamp(1.35rem, 2vw, 1.9rem);
            font-weight: 700;
            letter-spacing: -0.045em;
            overflow-wrap: anywhere;
        }

        .metric-detail {
            color: #91A2BA;
            font-size: 0.75rem;
            margin-top: 9px;
        }

        .positive {
            color: #36D6A0 !important;
        }

        .negative {
            color: #FF7185 !important;
        }

        .neutral {
            color: #65B8FF !important;
        }

        .status-dot {
            display: inline-block;
            width: 8px;
            height: 8px;
            background: #36D6A0;
            border-radius: 50%;
            margin-right: 7px;
            box-shadow: 0 0 10px rgba(54, 214, 160, 0.65);
        }

        @media (max-width: 768px) {
            [data-testid="stMainBlockContainer"] {
                padding: 1.3rem 1rem 2rem 1rem;
            }

            h1 {
                font-size: 1.75rem !important;
            }

            .glass-card {
                min-height: 115px;
                padding: 17px;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_header(title, description, eyebrow="MARKET ANALYTICS"):
    st.markdown(
        f"""
        <div class="page-eyebrow">{eyebrow}</div>
        <h1>{title}</h1>
        <div class="page-description">{description}</div>
        """,
        unsafe_allow_html=True,
    )


def render_metric_card(label, value, detail="", accent="neutral"):
    st.markdown(
        f"""
        <div class="glass-card">
            <div class="metric-label">{label}</div>
            <div class="metric-value {accent}">{value}</div>
            <div class="metric-detail">{detail}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar_brand():
    st.sidebar.markdown(
        """
        <div class="brand">
            <div class="brand-title">◈ MARKET DATA</div>
            <div class="brand-subtitle">Brazilian Financial Analytics</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
