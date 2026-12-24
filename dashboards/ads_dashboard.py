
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
    page_title="Tomato Ads | Performance",
    layout="wide"
)

st.title("Tomato Ads Performance Dashboard")
st.caption("Boost Advertising | 6 April – 4 October 2026")


# ==========================================================
# 2. DATABASE CONNECTION
# ==========================================================

DB_PATH = "tomato_ads.duckdb"


@st.cache_resource
def get_connection():
    return duckdb.connect(DB_PATH, read_only=True)
from scripts.prepare_deployment import prepare_database

prepare_database()

con = get_connection()


# ==========================================================
# 3. LOAD FILTER OPTIONS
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

cities = sorted(restaurants["city"].dropna().unique().tolist())
cuisines = sorted(restaurants["cuisine"].dropna().unique().tolist())


# ==========================================================
# 4. SIDEBAR FILTERS
# ==========================================================

st.sidebar.header("Dashboard Filters")

selected_cities = st.sidebar.multiselect(
    "Cities",
    options=cities,
    default=cities
)

selected_cuisines = st.sidebar.multiselect(
    "Cuisines",
    options=cuisines,
    default=cuisines
)

start_date = st.sidebar.date_input(
    "Start date",
    value=date(2026, 4, 6),
    min_value=date(2026, 4, 6),
    max_value=date(2026, 10, 4)
)

end_date = st.sidebar.date_input(
    "End date",
    value=date(2026, 10, 4),
    min_value=date(2026, 4, 6),
    max_value=date(2026, 10, 4)
)

if start_date > end_date:
    st.error("Start date cannot be after end date.")
    st.stop()

if not selected_cities or not selected_cuisines:
    st.warning("Please select at least one city and cuisine.")
    st.stop()


# Escape strings before inserting them into SQL.
city_list = ", ".join(
    "'" + x.replace("'", "''") + "'"
    for x in selected_cities
)

cuisine_list = ", ".join(
    "'" + x.replace("'", "''") + "'"
    for x in selected_cuisines
)

start_sql = start_date.isoformat()
end_sql = end_date.isoformat()


# ==========================================================
# 5. KPI CALCULATIONS
# ==========================================================

metrics_sql = f"""
WITH filtered_orders AS (
    SELECT o.*
    FROM fact_orders o
    JOIN dim_restaurant r
      ON o.restaurant_id = r.restaurant_id
    WHERE r.city IN ({city_list})
      AND r.cuisine IN ({cuisine_list})
      AND o.order_date BETWEEN DATE '{start_sql}'
                           AND DATE '{end_sql}'
),

spend_clicks AS (
    SELECT c.*
    FROM fact_ad_clicks c
    JOIN dim_restaurant r
      ON c.restaurant_id = r.restaurant_id
    WHERE r.city IN ({city_list})
      AND r.cuisine IN ({cuisine_list})
      AND c.click_date BETWEEN DATE '{start_sql}'
                           AND DATE '{end_sql}'
      AND c.is_in_campaign_window = TRUE
),

attribution_clicks AS (
    SELECT c.*
    FROM fact_ad_clicks c
    JOIN dim_restaurant r
      ON c.restaurant_id = r.restaurant_id
    WHERE r.city IN ({city_list})
      AND r.cuisine IN ({cuisine_list})
      AND c.click_date BETWEEN
          DATE '{start_sql}' - INTERVAL 1 DAY
          AND DATE '{end_sql}'
      AND c.is_in_campaign_window = TRUE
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
    FROM filtered_orders o
    JOIN attribution_clicks c
      ON o.customer_id = c.customer_id
     AND o.restaurant_id = c.restaurant_id
     AND c.click_ts <= o.order_ts
     AND c.click_ts >= o.order_ts - INTERVAL 24 HOUR
    WHERE o.status = 'delivered'
      AND o.customer_id IS NOT NULL
),

attributed_orders AS (
    SELECT order_id, gmv_net_inr
    FROM attribution_matches
    WHERE click_rank = 1
),

filtered_impressions AS (
    SELECT i.*
    FROM fact_ad_impressions i
    JOIN dim_restaurant r
      ON i.restaurant_id = r.restaurant_id
    WHERE r.city IN ({city_list})
      AND r.cuisine IN ({cuisine_list})
      AND i.impression_date BETWEEN DATE '{start_sql}'
                                AND DATE '{end_sql}'
      AND i.is_in_campaign_window = TRUE
)

SELECT

    (SELECT COALESCE(SUM(gmv_net_inr), 0)
     FROM filtered_orders
     WHERE status = 'delivered') AS total_gmv,

    (SELECT COALESCE(SUM(cost_inr), 0)
     FROM spend_clicks) AS ad_spend,

    (SELECT COUNT(*)
     FROM spend_clicks) AS clicks,

    (SELECT COALESCE(SUM(impressions), 0)
     FROM filtered_impressions) AS impressions,

    (SELECT COUNT(*)
     FROM attributed_orders) AS attributed_orders,

    (SELECT COALESCE(SUM(gmv_net_inr), 0)
     FROM attributed_orders) AS attributed_gmv

"""

metrics = con.execute(metrics_sql).df().iloc[0]

total_gmv = float(metrics["total_gmv"])
ad_spend = float(metrics["ad_spend"])
clicks = int(metrics["clicks"])
impressions = int(metrics["impressions"])
attributed_orders = int(metrics["attributed_orders"])
attributed_gmv = float(metrics["attributed_gmv"])

ctr = clicks / impressions * 100 if impressions else 0
conversion = attributed_orders / clicks * 100 if clicks else 0
roas = attributed_gmv / ad_spend if ad_spend else 0


# ==========================================================
# 6. KPI DISPLAY
# ==========================================================

st.subheader("Overall Advertising Performance")

col1, col2, col3, col4 = st.columns(4)

col1.metric("Total GMV", f"₹{total_gmv / 1000000:.2f}M")
col2.metric("Ad Spend", f"₹{ad_spend / 1000000:.2f}M")
col3.metric("CTR", f"{ctr:.2f}%")
col4.metric("Attributed ROAS", f"{roas:.2f}x")

col5, col6, col7 = st.columns(3)

col5.metric("Eligible Clicks", f"{clicks:,}")
col6.metric("Attributed Orders", f"{attributed_orders:,}")
col7.metric("Attributed Conversion", f"{conversion:.2f}%")

st.divider()


# ==========================================================
# 7. CITY-WISE GMV
# ==========================================================

st.subheader("City-wise GMV")

city_sql = f"""
SELECT
    o.city,
    SUM(o.gmv_net_inr) AS gmv
FROM fact_orders o
JOIN dim_restaurant r
  ON o.restaurant_id = r.restaurant_id
WHERE o.status = 'delivered'
  AND r.city IN ({city_list})
  AND r.cuisine IN ({cuisine_list})
  AND o.order_date BETWEEN DATE '{start_sql}'
                       AND DATE '{end_sql}'
GROUP BY o.city
ORDER BY gmv DESC
"""

city_df = con.execute(city_sql).df()

fig_city = px.bar(
    city_df,
    x="city",
    y="gmv",
    title="GMV by City",
    labels={
        "city": "City",
        "gmv": "GMV (INR)"
    },
    text_auto=".3s"
)

st.plotly_chart(fig_city, use_container_width=True)


# ==========================================================
# 8. DAILY GMV TREND
# ==========================================================

st.subheader("Daily GMV Trend")

daily_sql = f"""
SELECT
    o.order_date,
    SUM(o.gmv_net_inr) AS gmv
FROM fact_orders o
JOIN dim_restaurant r
  ON o.restaurant_id = r.restaurant_id
WHERE o.status = 'delivered'
  AND r.city IN ({city_list})
  AND r.cuisine IN ({cuisine_list})
  AND o.order_date BETWEEN DATE '{start_sql}'
                       AND DATE '{end_sql}'
GROUP BY o.order_date
ORDER BY o.order_date
"""

daily_df = con.execute(daily_sql).df()

fig_daily = px.line(
    daily_df,
    x="order_date",
    y="gmv",
    title="Daily GMV Trend",
    labels={
        "order_date": "Date",
        "gmv": "GMV (INR)"
    }
)

st.plotly_chart(fig_daily, use_container_width=True)


# ==========================================================
# 9. CAMPAIGN PERFORMANCE
# ==========================================================

st.subheader("Campaign Performance")

campaign_sql = f"""
SELECT
    c.campaign_id,
    r.restaurant_name,
    r.city,
    SUM(a.cost_inr) AS spend,
    COUNT(a.click_id) AS clicks
FROM fact_ad_clicks a
JOIN dim_campaign c
  ON a.campaign_id = c.campaign_id
JOIN dim_restaurant r
  ON c.restaurant_id = r.restaurant_id
WHERE a.is_in_campaign_window = TRUE
  AND a.click_date BETWEEN DATE '{start_sql}'
                       AND DATE '{end_sql}'
  AND r.city IN ({city_list})
  AND r.cuisine IN ({cuisine_list})
GROUP BY
    c.campaign_id,
    r.restaurant_name,
    r.city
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
    st.info("No campaign data for the selected filters.")


# ==========================================================
# 10. CUISINE PERFORMANCE
# ==========================================================

st.subheader("Cuisine-wise Performance")

cuisine_sql = f"""
SELECT
    r.cuisine,
    COUNT(DISTINCT o.order_id) AS delivered_orders,
    SUM(o.gmv_net_inr) AS gmv,
    AVG(o.gmv_net_inr) AS average_order_value
FROM fact_orders o
JOIN dim_restaurant r
  ON o.restaurant_id = r.restaurant_id
WHERE o.status = 'delivered'
  AND r.city IN ({city_list})
  AND r.cuisine IN ({cuisine_list})
  AND o.order_date BETWEEN DATE '{start_sql}'
                       AND DATE '{end_sql}'
GROUP BY r.cuisine
ORDER BY gmv DESC
"""

cuisine_df = con.execute(cuisine_sql).df()

fig_cuisine = px.bar(
    cuisine_df,
    x="cuisine",
    y="gmv",
    title="GMV by Cuisine",
    labels={
        "cuisine": "Cuisine",
        "gmv": "GMV (INR)"
    }
)

st.plotly_chart(fig_cuisine, use_container_width=True)

st.dataframe(
    cuisine_df,
    use_container_width=True,
    hide_index=True
)


# ==========================================================
# 11. DATA EXPORT
# ==========================================================

st.subheader("Export Campaign Data")

csv_data = campaign_df.to_csv(index=False).encode("utf-8")

st.download_button(
    label="Download Campaign Performance CSV",
    data=csv_data,
    file_name="tomato_campaign_performance.csv",
    mime="text/csv"
)


# ==========================================================
# 12. METRIC DEFINITIONS
# ==========================================================

with st.expander("Metric definitions and methodology"):

    st.markdown("""
    - **GMV:** Delivered-order net item value after discounts.
      Delivery fees are excluded.
    - **Ad Spend:** Cost of eligible clicks within campaign dates.
    - **CTR:** Eligible clicks / eligible impressions.
    - **Attributed Conversion:** Attributed delivered orders / eligible clicks.
    - **Attributed ROAS:** Attributed GMV / eligible ad spend.
    - **Attribution rule:** Latest eligible click from the same
      customer and restaurant within 24 hours before the order.
    - **Incremental ROAS:** Not calculated by this dashboard.
      Refer to the separate Difference-in-Differences analysis.
    """)

st.caption(
    "Tomato Ads Analytics | Internal analytical dashboard"
)
