
import streamlit as st
import duckdb
import pandas as pd
import plotly.express as px
from datetime import date
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

# ==========================================================
# 1. PAGE CONFIGURATION
# ==========================================================

st.set_page_config(
    page_title="Tomato Ads | Restaurant Dashboard",
    layout="wide"
)

st.title("Restaurant Boost Dashboard")
st.caption("Your advertising performance at a glance")


# ==========================================================
# 2. DATABASE CONNECTION
# ==========================================================

@st.cache_resource
def get_connection():
    return duckdb.connect("tomato_ads.duckdb", read_only=True)

from scripts.prepare_deployment import prepare_database

prepare_database()
con = get_connection()


# ==========================================================
# 3. RESTAURANT SELECTION
# ==========================================================

restaurants = con.execute("""
    SELECT
        restaurant_id,
        restaurant_name,
        city,
        cuisine
    FROM dim_restaurant
    ORDER BY restaurant_name
""").df()

restaurant_options = restaurants.to_dict("records")

selected_restaurant = st.selectbox(
    "Select your restaurant",
    restaurant_options,
    format_func=lambda x: (
        f"{x['restaurant_name']} | {x['city']} | {x['restaurant_id']}"
    )
)

restaurant_id = selected_restaurant["restaurant_id"]
restaurant_name = selected_restaurant["restaurant_name"]
restaurant_city = selected_restaurant["city"]
restaurant_cuisine = selected_restaurant["cuisine"]


# ==========================================================
# 4. DATE FILTER
# ==========================================================

col1, col2 = st.columns(2)

with col1:
    start_date = st.date_input(
        "Start date",
        value=date(2026, 4, 6),
        min_value=date(2026, 4, 6),
        max_value=date(2026, 10, 4)
    )

with col2:
    end_date = st.date_input(
        "End date",
        value=date(2026, 10, 4),
        min_value=date(2026, 4, 6),
        max_value=date(2026, 10, 4)
    )

if start_date > end_date:
    st.error("Start date cannot be after end date.")
    st.stop()

start_sql = start_date.isoformat()
end_sql = end_date.isoformat()

restaurant_sql = "'" + restaurant_id.replace("'", "''") + "'"


# ==========================================================
# 5. RESTAURANT PROFILE
# ==========================================================

st.divider()

st.subheader(restaurant_name)

st.write(
    f"**City:** {restaurant_city}  |  "
    f"**Cuisine:** {restaurant_cuisine}  |  "
    f"**Restaurant ID:** {restaurant_id}"
)


# ==========================================================
# 6. CAMPAIGN METRICS AND ATTRIBUTION
# ==========================================================

metrics_sql = f"""
WITH restaurant_clicks AS (
    SELECT *
    FROM fact_ad_clicks
    WHERE restaurant_id = {restaurant_sql}
      AND click_date BETWEEN DATE '{start_sql}'
                         AND DATE '{end_sql}'
      AND is_in_campaign_window = TRUE
),

restaurant_impressions AS (
    SELECT *
    FROM fact_ad_impressions
    WHERE restaurant_id = {restaurant_sql}
      AND impression_date BETWEEN DATE '{start_sql}'
                              AND DATE '{end_sql}'
      AND is_in_campaign_window = TRUE
),

restaurant_orders AS (
    SELECT *
    FROM fact_orders
    WHERE restaurant_id = {restaurant_sql}
      AND order_date BETWEEN DATE '{start_sql}'
                         AND DATE '{end_sql}'
),

attribution_matches AS (
    SELECT
        o.order_id,
        o.gmv_net_inr,
        c.click_id,

        ROW_NUMBER() OVER (
            PARTITION BY o.order_id
            ORDER BY c.click_ts DESC
        ) AS click_rank

    FROM restaurant_orders o

    JOIN fact_ad_clicks c
      ON o.restaurant_id = c.restaurant_id
     AND o.customer_id = c.customer_id

    WHERE o.status = 'delivered'
      AND o.customer_id IS NOT NULL
      AND c.is_in_campaign_window = TRUE
      AND c.click_ts <= o.order_ts
      AND c.click_ts >= o.order_ts - INTERVAL 24 HOUR
),

attributed_orders AS (
    SELECT order_id, gmv_net_inr
    FROM attribution_matches
    WHERE click_rank = 1
),

campaign_budget AS (
    SELECT
        SUM(
            c.daily_budget_inr *
            (
                DATE_DIFF(
                    'day',
                    GREATEST(c.start_date, DATE '{start_sql}'),
                    LEAST(c.end_date, DATE '{end_sql}')
                ) + 1
            )
        ) AS available_budget

    FROM dim_campaign c

    WHERE c.restaurant_id = {restaurant_sql}
      AND c.start_date <= DATE '{end_sql}'
      AND c.end_date >= DATE '{start_sql}'
)

SELECT

    (SELECT COALESCE(SUM(cost_inr), 0)
     FROM restaurant_clicks) AS ad_spend,

    (SELECT COUNT(*)
     FROM restaurant_clicks) AS clicks,

    (SELECT COALESCE(SUM(impressions), 0)
     FROM restaurant_impressions) AS impressions,

    (SELECT COALESCE(SUM(viewable_impressions), 0)
     FROM restaurant_impressions) AS viewable_impressions,

    (SELECT COUNT(*)
     FROM attributed_orders) AS attributed_orders,

    (SELECT COALESCE(SUM(gmv_net_inr), 0)
     FROM attributed_orders) AS attributed_gmv,

    (SELECT COALESCE(SUM(gmv_net_inr), 0)
     FROM restaurant_orders
     WHERE status = 'delivered') AS total_gmv,

    (SELECT COUNT(*)
     FROM restaurant_orders
     WHERE status = 'delivered') AS delivered_orders,

    (SELECT COALESCE(available_budget, 0)
     FROM campaign_budget) AS available_budget

"""

metrics = con.execute(metrics_sql).df().iloc[0]

ad_spend = float(metrics["ad_spend"])
clicks = int(metrics["clicks"])
impressions = int(metrics["impressions"])
viewable_impressions = int(metrics["viewable_impressions"])
attributed_orders = int(metrics["attributed_orders"])
attributed_gmv = float(metrics["attributed_gmv"])
total_gmv = float(metrics["total_gmv"])
delivered_orders = int(metrics["delivered_orders"])
available_budget = float(metrics["available_budget"])

ctr = clicks / impressions * 100 if impressions else 0

conversion = (
    attributed_orders / clicks * 100
    if clicks else 0
)

roas = (
    attributed_gmv / ad_spend
    if ad_spend else 0
)

budget_utilisation = (
    ad_spend / available_budget * 100
    if available_budget else 0
)

aov = (
    total_gmv / delivered_orders
    if delivered_orders else 0
)


# ==========================================================
# 7. KPI CARDS
# ==========================================================

st.subheader("Your Boost Performance")

col1, col2, col3, col4 = st.columns(4)

col1.metric("Ad Spend", f"₹{ad_spend:,.0f}")
col2.metric("Attributed GMV", f"₹{attributed_gmv:,.0f}")
col3.metric("Attributed ROAS", f"{roas:.2f}x")
col4.metric("Budget Utilisation", f"{budget_utilisation:.1f}%")

col5, col6, col7, col8 = st.columns(4)

col5.metric("Impressions", f"{impressions:,}")
col6.metric("Clicks", f"{clicks:,}")
col7.metric("CTR", f"{ctr:.2f}%")
col8.metric("Attributed Orders", f"{attributed_orders:,}")

col9, col10, col11 = st.columns(3)

col9.metric("Click-to-Order Conversion", f"{conversion:.2f}%")
col10.metric("Viewable Impressions", f"{viewable_impressions:,}")
col11.metric("Overall AOV", f"₹{aov:,.2f}")

st.divider()


# ==========================================================
# 8. CAMPAIGN PERFORMANCE TABLE
# ==========================================================

st.subheader("Your Campaigns")

campaign_sql = f"""
SELECT
    c.campaign_id,
    c.objective,
    c.start_date,
    c.end_date,
    c.cpc_bid_inr,
    c.daily_budget_inr,

    COALESCE(SUM(a.cost_inr), 0) AS spend,
    COUNT(a.click_id) AS clicks

FROM dim_campaign c

LEFT JOIN fact_ad_clicks a
  ON c.campaign_id = a.campaign_id
 AND a.is_in_campaign_window = TRUE
 AND a.click_date BETWEEN DATE '{start_sql}'
                      AND DATE '{end_sql}'

WHERE c.restaurant_id = {restaurant_sql}

GROUP BY
    c.campaign_id,
    c.objective,
    c.start_date,
    c.end_date,
    c.cpc_bid_inr,
    c.daily_budget_inr

ORDER BY spend DESC
"""

campaign_df = con.execute(campaign_sql).df()

if not campaign_df.empty:

    campaign_df["spend"] = campaign_df["spend"].round(2)

    st.dataframe(
        campaign_df,
        use_container_width=True,
        hide_index=True
    )

else:
    st.info("No campaigns found for this restaurant.")


st.divider()


# ==========================================================
# 9. DAILY AD SPEND AND CLICK TREND
# ==========================================================

st.subheader("Daily Advertising Activity")

daily_sql = f"""
SELECT
    click_date,
    COUNT(*) AS clicks,
    SUM(cost_inr) AS spend

FROM fact_ad_clicks

WHERE restaurant_id = {restaurant_sql}
  AND is_in_campaign_window = TRUE
  AND click_date BETWEEN DATE '{start_sql}'
                     AND DATE '{end_sql}'

GROUP BY click_date
ORDER BY click_date
"""

daily_df = con.execute(daily_sql).df()

if not daily_df.empty:

    fig_spend = px.line(
        daily_df,
        x="click_date",
        y="spend",
        title="Daily Ad Spend",
        labels={
            "click_date": "Date",
            "spend": "Spend (INR)"
        }
    )

    st.plotly_chart(fig_spend, use_container_width=True)

    fig_clicks = px.bar(
        daily_df,
        x="click_date",
        y="clicks",
        title="Daily Clicks",
        labels={
            "click_date": "Date",
            "clicks": "Clicks"
        }
    )

    st.plotly_chart(fig_clicks, use_container_width=True)

else:
    st.info("No click activity for this date range.")


# ==========================================================
# 10. RESTAURANT GMV TREND
# ==========================================================

st.subheader("Your Sales Performance")

gmv_sql = f"""
SELECT
    order_date,
    SUM(gmv_net_inr) AS gmv,
    COUNT(*) AS delivered_orders

FROM fact_orders

WHERE restaurant_id = {restaurant_sql}
  AND status = 'delivered'
  AND order_date BETWEEN DATE '{start_sql}'
                     AND DATE '{end_sql}'

GROUP BY order_date
ORDER BY order_date
"""

gmv_df = con.execute(gmv_sql).df()

if not gmv_df.empty:

    fig_gmv = px.line(
        gmv_df,
        x="order_date",
        y="gmv",
        title="Daily Delivered GMV",
        labels={
            "order_date": "Date",
            "gmv": "GMV (INR)"
        }
    )

    st.plotly_chart(fig_gmv, use_container_width=True)

else:
    st.info("No delivered orders for this date range.")


# ==========================================================
# 11. CITY AND CUISINE BENCHMARKS
# ==========================================================

st.subheader("Market Benchmark")

benchmark_sql = f"""
SELECT
    r.city,
    r.cuisine,
    COUNT(*) AS delivered_orders,
    AVG(o.gmv_net_inr) AS average_order_value

FROM fact_orders o

JOIN dim_restaurant r
  ON o.restaurant_id = r.restaurant_id

WHERE o.status = 'delivered'
  AND r.city = '{restaurant_city.replace("'", "''")}'
  AND r.cuisine = '{restaurant_cuisine.replace("'", "''")}'
  AND o.order_date BETWEEN DATE '{start_sql}'
                       AND DATE '{end_sql}'

GROUP BY r.city, r.cuisine
"""

benchmark_df = con.execute(benchmark_sql).df()

if not benchmark_df.empty:

    benchmark_aov = float(
        benchmark_df.iloc[0]["average_order_value"] or 0
    )

    st.write(f"**City:** {restaurant_city}")
    st.write(f"**Cuisine:** {restaurant_cuisine}")

    col1, col2 = st.columns(2)

    col1.metric(
        "Your AOV",
        f"₹{aov:,.2f}"
    )

    col2.metric(
        "City-Cuisine Average AOV",
        f"₹{benchmark_aov:,.2f}"
    )

    st.caption(
        "Benchmark includes all restaurants in the selected city "
        "and cuisine, including the selected restaurant."
    )


# ==========================================================
# 12. METHODOLOGY
# ==========================================================

with st.expander("Metric definitions"):

    st.markdown("""
    - **Ad Spend:** Sum of eligible click costs within campaign dates.
    - **Attributed GMV:** Net GMV of delivered orders attributed to
      the latest same-customer, same-restaurant click within 24 hours.
    - **CTR:** Eligible clicks divided by eligible impressions.
    - **Conversion:** Attributed delivered orders divided by eligible clicks.
    - **Attributed ROAS:** Attributed GMV divided by ad spend.
    - **Budget Utilisation:** Click spend divided by the campaign's
      available budget over the selected date range.
    - **AOV:** Delivered GMV divided by delivered orders.
    
    Attributed ROAS is not incremental ROAS. It does not establish
    how much additional GMV advertising actually created.
    """)

st.caption("Tomato Ads | Restaurant Analytics")
