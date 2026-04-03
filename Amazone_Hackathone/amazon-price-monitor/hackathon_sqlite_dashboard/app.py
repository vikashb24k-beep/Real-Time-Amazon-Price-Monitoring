from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from config import SETTINGS
from database import (
    get_available_asins,
    get_dashboard_metrics,
    get_latest_products_df,
    get_price_history_df,
    get_recent_alerts_df,
    get_scrape_runs_df,
    get_seller_comparison_df,
    has_any_data,
    init_database,
)

init_database()

st.set_page_config(
    page_title=SETTINGS.project_name,
    page_icon=":money_with_wings:",
    layout="wide",
)


def apply_custom_css() -> None:
    st.markdown(
        """
        <style>
        .stApp {
            background: #f4f7fb;
        }
        [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #0f172a 0%, #172554 100%);
            color: #f8fafc;
        }
        [data-testid="stSidebar"] * {
            color: white;
        }
        [data-testid="stSidebar"] div[data-baseweb="select"] > div {
            background: #f8fafc !important;
            border: 1px solid #cbd5e1 !important;
            color: #0f172a !important;
            box-shadow: none !important;
        }
        [data-testid="stSidebar"] div[data-baseweb="select"] * {
            color: #0f172a !important;
            -webkit-text-fill-color: #0f172a !important;
        }
        [data-testid="stSidebar"] div[data-baseweb="select"] input::placeholder {
            color: #64748b !important;
            -webkit-text-fill-color: #64748b !important;
            opacity: 1 !important;
        }
        [data-testid="stSidebar"] div[data-baseweb="select"] svg {
            fill: #475569 !important;
            color: #475569 !important;
        }
        [data-testid="stSidebar"] .stButton > button {
            background: #f8fafc !important;
            color: #0f172a !important;
            border: 1px solid #cbd5e1 !important;
            font-weight: 600;
        }
        [data-testid="stSidebar"] .stButton > button:hover {
            background: #e2e8f0 !important;
            border-color: #94a3b8 !important;
            color: #020617 !important;
        }
        [data-testid="stSidebar"] .stButton > button * {
            color: inherit !important;
        }
        .block-container {
            padding-top: 1.4rem;
            padding-bottom: 2rem;
        }
        .metric-card {
            background: white;
            border: 1px solid #e5e7eb;
            border-radius: 18px;
            padding: 20px 22px;
            box-shadow: 0 10px 30px rgba(15, 23, 42, 0.06);
            min-height: 116px;
        }
        .metric-title {
            font-size: 0.9rem;
            color: #64748b;
            margin-bottom: 0.4rem;
        }
        .metric-value {
            font-size: 2rem;
            font-weight: 700;
            color: #0f172a;
            line-height: 1.1;
        }
        .metric-subtitle {
            font-size: 0.85rem;
            color: #64748b;
            margin-top: 0.35rem;
        }
        .brand-box {
            background: rgba(255,255,255,0.08);
            border: 1px solid rgba(255,255,255,0.12);
            padding: 16px;
            border-radius: 18px;
            margin-bottom: 16px;
        }
        .brand-title {
            font-size: 1.2rem;
            font-weight: 700;
            line-height: 1.3;
        }
        .highlight-box {
            background: linear-gradient(135deg, #eff6ff 0%, #dbeafe 100%);
            border: 1px solid #bfdbfe;
            border-radius: 18px;
            padding: 20px;
        }
        .small-pill {
            display: inline-block;
            padding: 4px 10px;
            border-radius: 999px;
            background: #dcfce7;
            color: #166534;
            font-size: 0.8rem;
            font-weight: 600;
        }
        .alert-item {
            border-bottom: 1px solid #e5e7eb;
            padding: 10px 0;
        }
        .alert-item:last-child {
            border-bottom: none;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def format_currency(value: float | None) -> str:
    if value is None or pd.isna(value):
        return "N/A"
    return f"Rs {value:,.2f}"


def render_metric_card(title: str, value: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-title">{title}</div>
            <div class="metric-value">{value}</div>
            <div class="metric-subtitle">{subtitle}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_dashboard(selected_asin: str | None, lookback_days: int) -> None:
    metrics = get_dashboard_metrics()
    latest_products = get_latest_products_df()
    alerts = get_recent_alerts_df(10)
    history = get_price_history_df(selected_asin, days=lookback_days) if selected_asin else pd.DataFrame()
    offers = get_seller_comparison_df(selected_asin) if selected_asin else pd.DataFrame()

    st.title("Dashboard")
    st.caption("Track prices, compare sellers, and monitor Buy Box changes for Amazon India.")

    metric_columns = st.columns(4)
    with metric_columns[0]:
        render_metric_card("Total Products", str(metrics["total_products"]), "Currently being tracked")
    with metric_columns[1]:
        render_metric_card("Price Drops", str(metrics["price_drops_24h"]), "In the last 24 hours")
    with metric_columns[2]:
        render_metric_card("Buy Box Changes", str(metrics["buy_box_changes_24h"]), "In the last 24 hours")
    with metric_columns[3]:
        render_metric_card("Active Alerts", str(metrics["active_alerts"]), "Unread alert events")

    st.markdown("")
    st.subheader("Tracked Products")
    products_panel = latest_products.copy()
    if not products_panel.empty:
        products_panel["Current Price"] = products_panel["current_price"].apply(format_currency)
        products_panel["Previous Price"] = products_panel["previous_price"].apply(format_currency)
        products_panel["Last Updated"] = pd.to_datetime(products_panel["last_updated"]).dt.strftime("%d %b %Y, %I:%M %p")
        products_panel = products_panel.rename(
            columns={
                "asin": "ASIN",
                "title": "Product Title",
                "buy_box_seller": "Buy Box Seller",
                "availability": "Availability",
            }
        )[
            ["ASIN", "Product Title", "Current Price", "Previous Price", "Buy Box Seller", "Availability", "Last Updated"]
        ]
    st.dataframe(products_panel, use_container_width=True, hide_index=True)

    top_row = st.columns([1.4, 1])
    with top_row[0]:
        st.subheader("Price Trend")
        if history.empty:
            st.info("No history yet. Run the scraper or load demo data from the sidebar.")
        else:
            trend_df = history[["scraped_at", "price"]].rename(columns={"scraped_at": "Time", "price": "Price"})
            trend_df = trend_df.sort_values("Time").set_index("Time")
            st.line_chart(trend_df, height=320)

    with top_row[1]:
        st.subheader("Lowest Price Highlight")
        if latest_products.empty:
            st.info("No product snapshots available.")
        else:
            lowest = latest_products.sort_values("current_price").iloc[0]
            st.markdown(
                f"""
                <div class="highlight-box">
                    <div class="metric-title">Best current deal</div>
                    <div class="metric-value">{format_currency(lowest['current_price'])}</div>
                    <div class="metric-subtitle"><strong>{lowest['title']}</strong></div>
                    <div class="metric-subtitle">ASIN: {lowest['asin']}</div>
                    <div class="metric-subtitle">Buy Box seller: {lowest['buy_box_seller'] or 'Unknown'}</div>
                    <div style="margin-top: 10px;">
                        <span class="small-pill">{lowest['availability'] or 'Status unavailable'}</span>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    bottom_row = st.columns([1.1, 0.9])
    with bottom_row[0]:
        st.subheader("Seller Comparison")
        if selected_asin and not offers.empty:
            display_offers = offers.copy()
            display_offers["offer_price"] = display_offers["offer_price"].apply(format_currency)
            display_offers["is_buy_box"] = display_offers["is_buy_box"].map({1: "Yes", 0: "No", True: "Yes", False: "No"})
            display_offers = display_offers.rename(
                columns={
                    "seller_name": "Seller",
                    "offer_price": "Price",
                    "availability": "Availability",
                    "delivery_info": "Delivery",
                    "is_buy_box": "Buy Box",
                }
            )[["Seller", "Price", "Availability", "Delivery", "Buy Box"]]
            st.dataframe(display_offers, use_container_width=True, hide_index=True)
        else:
            st.info("Select an ASIN from the sidebar after data is loaded.")

    with bottom_row[1]:
        st.subheader("Recent Notifications")
        if alerts.empty:
            st.info("No alerts yet.")
        else:
            for _, row in alerts.iterrows():
                time_text = pd.to_datetime(row["created_at"]).strftime("%d %b %Y %I:%M %p")
                st.markdown(
                    f"""
                    <div class="alert-item">
                        <div><strong>{row['message']}</strong></div>
                        <div style="color:#64748b;font-size:0.85rem;">{row['alert_type']} • {row['asin']} • {time_text}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )


def render_tracked_products_page() -> None:
    st.title("Tracked Products")
    latest_products = get_latest_products_df()
    history = get_price_history_df(days=90)

    if latest_products.empty:
        st.warning("No data found. Load demo data or run the scraper first.")
        return

    st.subheader("Latest product snapshot")
    display = latest_products.copy()
    display["current_price"] = display["current_price"].apply(format_currency)
    display["previous_price"] = display["previous_price"].apply(format_currency)
    st.dataframe(display, use_container_width=True, hide_index=True)

    st.subheader("Raw price history")
    history_display = history.copy()
    if not history_display.empty:
        history_display["price"] = history_display["price"].apply(format_currency)
    st.dataframe(history_display, use_container_width=True, hide_index=True)


def render_alerts_page() -> None:
    st.title("Price Alerts")
    alerts = get_recent_alerts_df(100)
    if alerts.empty:
        st.info("No alerts found yet.")
        return

    display = alerts.copy()
    display["previous_value"] = display["previous_value"].apply(format_currency)
    display["current_value"] = display["current_value"].apply(format_currency)
    display["created_at"] = pd.to_datetime(display["created_at"]).dt.strftime("%d %b %Y, %I:%M %p")
    st.dataframe(display, use_container_width=True, hide_index=True)


def render_runbook_page() -> None:
    st.title("Runbook")
    st.markdown(
        """
        This project is intentionally beginner-friendly:

        1. Start MongoDB locally or with Docker.
        2. Use `seed_demo.py` if you want to see the dashboard immediately.
        3. Use `scraper.py` to collect real Amazon India pages.
        4. Use `scheduler.py` to run the scraper every hour.
        """
    )

    st.subheader("Quick commands")
    st.code(
        "docker run -d --name amazon-monitor-mongo -p 27017:27017 mongo:7\n"
        "pip install -r requirements.txt\n"
        "python seed_demo.py\n"
        "streamlit run app.py\n"
        "python scraper.py --models 6205 6203\n"
        "python scheduler.py",
        language="bash",
    )

    st.subheader("Recent scrape runs")
    runs = get_scrape_runs_df()
    if runs.empty:
        st.info("No scrape runs recorded yet.")
    else:
        st.dataframe(runs, use_container_width=True, hide_index=True)

    st.subheader("Scaling suggestions")
    st.markdown(
        """
        - Add rotating proxies so Amazon sees traffic from different IPs.
        - Upgrade from Selenium to Playwright for more reliable modern browser automation.
        - Move from local MongoDB to MongoDB Atlas or a replica set when team usage grows.
        - Add email or Slack notifications after price drops.
        - Save raw HTML so selector fixes are easier when Amazon changes its layout.
        """
    )


def main() -> None:
    apply_custom_css()

    with st.sidebar:
        st.markdown(
            f"""
            <div class="brand-box">
                <div class="brand-title">{SETTINGS.project_name}</div>
                <div style="font-size:0.9rem;opacity:0.85;margin-top:6px;">
                    MongoDB + Streamlit hackathon dashboard
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        page = st.radio(
            "Navigation",
            ["Dashboard", "Tracked Products", "Price Alerts", "Runbook"],
            label_visibility="collapsed",
        )

        st.markdown("---")
        available_asins = get_available_asins()
        selected_asin = st.selectbox(
            "Focus ASIN",
            options=available_asins,
            index=0 if available_asins else None,
            placeholder="Load data to pick a product",
        )
        lookback_days = st.selectbox("Chart Window", options=[7, 14, 30, 60], index=2)

        st.markdown("---")
        if st.button("Load Demo Data", use_container_width=True):
            from seed_demo import seed_demo_data

            with st.spinner("Generating demo history..."):
                seed_demo_data()
            st.success("Demo data loaded successfully.")
            st.rerun()

        if st.button("Run Scraper Now", use_container_width=True):
            try:
                from scraper import run_monitoring_job

                with st.spinner("Running the Amazon scraper..."):
                    summary = run_monitoring_job(models=SETTINGS.default_models)
                st.success(
                    f"Scraper finished. Saved {summary['products_saved']} products and "
                    f"raised {summary['alerts_raised']} alerts."
                )
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    if not has_any_data():
        st.info(
            "Your MongoDB database is empty. Click 'Load Demo Data' in the sidebar for a ready-made "
            "dashboard, or click 'Run Scraper Now' after installing Selenium dependencies."
        )

    if page == "Dashboard":
        render_dashboard(selected_asin, lookback_days)
    elif page == "Tracked Products":
        render_tracked_products_page()
    elif page == "Price Alerts":
        render_alerts_page()
    else:
        render_runbook_page()

    st.caption(f"Last refreshed at {datetime.now().strftime('%d %b %Y %I:%M:%S %p')}")


if __name__ == "__main__":
    main()
