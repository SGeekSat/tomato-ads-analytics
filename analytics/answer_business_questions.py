
from pathlib import Path
import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "tomato_ads.duckdb"
OUTPUT = ROOT / "reports" / "business_answers.csv"

# Attribution assumption:
# A delivered order is attributed to the most recent click from the
# same customer and restaurant within 24 hours before the order.
# Only clicks inside the campaign's start/end dates are eligible.
#
# Revenue assumption:
# Net GMV = items_value_inr - discount_inr.
# Delivery fees are excluded.

ATTRIBUTION_CTE = """
WITH eligible_clicks AS (
    SELECT *
    FROM fact_ad_clicks
    WHERE is_in_campaign_window = TRUE
      AND customer_id IS NOT NULL
),
attribution_candidates AS (
    SELECT
        o.order_id,
        o.restaurant_id,
        o.customer_id,
        o.order_ts,
        o.gmv_net_inr,
        c.click_id,
        c.campaign_id,
        c.click_ts,
        ROW_NUMBER() OVER (
            PARTITION BY o.order_id
            ORDER BY c.click_ts DESC
        ) AS rn
    FROM fact_orders o
    JOIN eligible_clicks c
      ON o.customer_id = c.customer_id
     AND o.restaurant_id = c.restaurant_id
     AND c.click_ts <= o.order_ts
     AND o.order_ts <= c.click_ts + INTERVAL 24 HOUR
    WHERE o.status = 'delivered'
),
attributed_orders AS (
    SELECT *
    FROM attribution_candidates
    WHERE rn = 1
)
"""

QUERIES = {

# 1. What was total GMV over the six months?
"Q1 Total GMV": """
SELECT ROUND(SUM(gmv_net_inr), 2) AS total_gmv_inr
FROM fact_orders
WHERE status = 'delivered';
""",

# 2. How many restaurants ran Boost at least once?
"Q2 Restaurants using Boost": """
SELECT
    COUNT(DISTINCT restaurant_id) AS restaurants_using_boost,
    COUNT(*) AS campaign_count
FROM dim_campaign;
""",

# 3. What is the overall CTR of Boost?
"Q3 Overall CTR": """
WITH clicks AS (
    SELECT COUNT(*) AS total_clicks
    FROM fact_ad_clicks
    WHERE is_in_campaign_window = TRUE
),
impressions AS (
    SELECT SUM(impressions) AS total_impressions
    FROM fact_ad_impressions
    WHERE is_in_campaign_window = TRUE
)
SELECT
    total_clicks,
    total_impressions,
    ROUND(
        total_clicks * 100.0 / NULLIF(total_impressions, 0),
        4
    ) AS ctr_percent
FROM clicks, impressions;
""",

# 4. What share of Boost clicks led to an order?
# Corrected: numerator is attributed orders, not distinct click IDs.
"Q4 Click to Order Conversion": ATTRIBUTION_CTE + """
SELECT
    COUNT(*) AS attributed_orders,
    (
        SELECT COUNT(*)
        FROM fact_ad_clicks
        WHERE is_in_campaign_window = TRUE
    ) AS eligible_clicks,
    ROUND(
        COUNT(*) * 100.0 /
        NULLIF((
            SELECT COUNT(*)
            FROM fact_ad_clicks
            WHERE is_in_campaign_window = TRUE
        ), 0),
        4
    ) AS conversion_rate_percent
FROM attributed_orders;
""",

# 5. What was total ad spend?
"Q5 Total Ad Spend": """
SELECT
    ROUND(SUM(cost_inr), 2) AS total_recorded_spend_inr,
    ROUND(
        SUM(CASE
            WHEN is_in_campaign_window THEN cost_inr
            ELSE 0
        END), 2
    ) AS campaign_window_spend_inr
FROM fact_ad_clicks;
""",

# 6. What is the ROAS of Boost the way sales measures it?
# Sales ROAS = attributed net GMV / all recorded ad spend.
# A second figure uses only campaign-window spend.
"Q6 Sales ROAS": ATTRIBUTION_CTE + """
, revenue AS (
    SELECT SUM(gmv_net_inr) AS attributed_revenue
    FROM attributed_orders
),
spend AS (
    SELECT
        SUM(cost_inr) AS recorded_spend,
        SUM(CASE
            WHEN is_in_campaign_window THEN cost_inr
            ELSE 0
        END) AS campaign_window_spend
    FROM fact_ad_clicks
)
SELECT
    ROUND(attributed_revenue, 2) AS attributed_revenue_inr,
    ROUND(recorded_spend, 2) AS recorded_spend_inr,
    ROUND(campaign_window_spend, 2) AS campaign_window_spend_inr,
    ROUND(
        attributed_revenue / NULLIF(recorded_spend, 0), 4
    ) AS sales_roas,
    ROUND(
        attributed_revenue / NULLIF(campaign_window_spend, 0), 4
    ) AS campaign_window_roas
FROM revenue, spend;
""",

# 7. Which city has the highest CTR?
"Q7 City CTR": """
WITH click_counts AS (
    SELECT city, COUNT(*) AS clicks
    FROM fact_ad_clicks
    WHERE is_in_campaign_window = TRUE
    GROUP BY city
),
impression_counts AS (
    SELECT city, SUM(impressions) AS impressions
    FROM fact_ad_impressions
    WHERE is_in_campaign_window = TRUE
    GROUP BY city
)
SELECT
    c.city,
    c.clicks,
    i.impressions,
    ROUND(c.clicks * 100.0 / NULLIF(i.impressions, 0), 4)
        AS ctr_percent
FROM click_counts c
JOIN impression_counts i USING (city)
ORDER BY ctr_percent DESC;
""",

# 8. Which cuisine converts clicks to orders best?
# Corrected: count attributed orders for each cuisine.
"Q8 Cuisine Conversion": ATTRIBUTION_CTE + """
SELECT
    r.cuisine,
    COUNT(*) AS attributed_orders,
    (
        SELECT COUNT(*)
        FROM fact_ad_clicks c
        JOIN dim_restaurant dr
          ON c.restaurant_id = dr.restaurant_id
        WHERE c.is_in_campaign_window = TRUE
          AND dr.cuisine = r.cuisine
    ) AS eligible_clicks,
    ROUND(
        COUNT(*) * 100.0 /
        NULLIF((
            SELECT COUNT(*)
            FROM fact_ad_clicks c
            JOIN dim_restaurant dr
              ON c.restaurant_id = dr.restaurant_id
            WHERE c.is_in_campaign_window = TRUE
              AND dr.cuisine = r.cuisine
        ), 0),
        4
    ) AS conversion_rate_percent
FROM attributed_orders a
JOIN dim_restaurant r
  ON a.restaurant_id = r.restaurant_id
GROUP BY r.cuisine
ORDER BY conversion_rate_percent DESC;
""",

# 9. After launch, is AOV different at restaurants that ran Boost?
# Descriptive pre/post comparison, not a causal estimate.
"Q9 AOV Before and After Launch": """
WITH boost_restaurants AS (
    SELECT DISTINCT
        r.restaurant_id,
        r.city,
        CASE
            WHEN r.city IN ('Bengaluru', 'Hyderabad', 'Pune', 'Chennai')
                THEN DATE '2026-06-01'
            ELSE DATE '2026-07-27'
        END AS launch_date
    FROM dim_restaurant r
    JOIN dim_campaign c
      ON r.restaurant_id = c.restaurant_id
),
classified_orders AS (
    SELECT
        o.order_id,
        o.gmv_net_inr,
        CASE
            WHEN o.order_date < b.launch_date THEN 'Before launch'
            ELSE 'After launch'
        END AS period
    FROM fact_orders o
    JOIN boost_restaurants b
      ON o.restaurant_id = b.restaurant_id
    WHERE o.status = 'delivered'
)
SELECT
    period,
    COUNT(*) AS delivered_orders,
    ROUND(AVG(gmv_net_inr), 2) AS average_order_value_inr
FROM classified_orders
GROUP BY period
ORDER BY period;
""",

# 10. Which week had the lowest GMV in Kolkata, and by how much did it fall?
# Week 1 begins Monday 6 April 2026; reporting weeks are Monday-Sunday.
"Q10 Kolkata Lowest GMV Week": """
WITH weekly AS (
    SELECT
        1 + CAST(
            FLOOR(
                DATE_DIFF(
                    'day',
                    DATE '2026-04-06',
                    order_date
                ) / 7
            ) AS INTEGER
        ) AS reporting_week,
        SUM(gmv_net_inr) AS weekly_gmv
    FROM fact_orders
    WHERE city = 'Kolkata'
      AND status = 'delivered'
    GROUP BY reporting_week
),
ranked AS (
    SELECT
        reporting_week,
        weekly_gmv,
        LAG(weekly_gmv) OVER (
            ORDER BY reporting_week
        ) AS previous_week_gmv
    FROM weekly
)
SELECT
    reporting_week,
    ROUND(weekly_gmv, 2) AS weekly_gmv_inr,
    ROUND(previous_week_gmv, 2) AS previous_week_gmv_inr,
    ROUND(previous_week_gmv - weekly_gmv, 2) AS fall_inr,
    ROUND(
        (previous_week_gmv - weekly_gmv) * 100.0 /
        NULLIF(previous_week_gmv, 0),
        2
    ) AS fall_percent
FROM ranked
ORDER BY weekly_gmv ASC
LIMIT 1;
""",

# 11. What share of orders were cancelled and what share failed at payment?
"Q11 Order Status Shares": """
SELECT
    status,
    COUNT(*) AS order_count,
    ROUND(
        COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (),
        4
    ) AS share_percent
FROM fact_orders
GROUP BY status
ORDER BY order_count DESC;
""",

# 12. Which restaurant spent the most on Boost, and how much?
"Q12 Highest Spending Restaurant": """
SELECT
    r.restaurant_id,
    r.restaurant_name,
    r.city,
    ROUND(SUM(c.cost_inr), 2) AS total_spend_inr
FROM fact_ad_clicks c
JOIN dim_restaurant r
  ON c.restaurant_id = r.restaurant_id
WHERE c.is_in_campaign_window = TRUE
GROUP BY r.restaurant_id, r.restaurant_name, r.city
ORDER BY total_spend_inr DESC
LIMIT 1;
""",

# 13. What share of all ad spend comes from the top 10% of advertisers?
"Q13 Top 10 Percent Advertiser Spend": """
WITH advertiser_spend AS (
    SELECT
        restaurant_id,
        SUM(cost_inr) AS spend
    FROM fact_ad_clicks
    WHERE is_in_campaign_window = TRUE
    GROUP BY restaurant_id
),
ranked AS (
    SELECT
        *,
        ROW_NUMBER() OVER (ORDER BY spend DESC) AS rn,
        COUNT(*) OVER () AS advertiser_count
    FROM advertiser_spend
),
top_advertisers AS (
    SELECT *
    FROM ranked
    WHERE rn <= CEIL(advertiser_count * 0.10)
)
SELECT
    COUNT(*) AS top_10_percent_advertiser_count,
    ROUND(SUM(spend), 2) AS top_advertiser_spend_inr,
    ROUND(
        SUM(spend) * 100.0 /
        NULLIF((SELECT SUM(spend) FROM advertiser_spend), 0),
        4
    ) AS share_of_total_spend_percent
FROM top_advertisers;
""",

# 14. How did all-India GMV change in week 21 compared with week 20?
"Q14 Week 21 vs Week 20 GMV": """
WITH weekly AS (
    SELECT
        1 + CAST(
            FLOOR(
                DATE_DIFF(
                    'day',
                    DATE '2026-04-06',
                    order_date
                ) / 7
            ) AS INTEGER
        ) AS reporting_week,
        SUM(gmv_net_inr) AS weekly_gmv
    FROM fact_orders
    WHERE status = 'delivered'
    GROUP BY reporting_week
),
comparison AS (
    SELECT
        MAX(CASE WHEN reporting_week = 20
            THEN weekly_gmv END) AS week_20_gmv,
        MAX(CASE WHEN reporting_week = 21
            THEN weekly_gmv END) AS week_21_gmv
    FROM weekly
)
SELECT
    ROUND(week_20_gmv, 2) AS week_20_gmv_inr,
    ROUND(week_21_gmv, 2) AS week_21_gmv_inr,
    ROUND(week_21_gmv - week_20_gmv, 2) AS change_inr,
    ROUND(
        (week_21_gmv - week_20_gmv) * 100.0 /
        NULLIF(week_20_gmv, 0),
        4
    ) AS change_percent
FROM comparison;
""",

# 15. How many distinct customers clicked an ad and then ordered from that restaurant?
"Q15 Distinct Attributed Customers": ATTRIBUTION_CTE + """
SELECT
    COUNT(DISTINCT customer_id) AS distinct_attributed_customers
FROM attributed_orders;
"""
}


def main():
    if not DB.exists():
        raise FileNotFoundError(
            f"Database not found: {DB}\n"
            "Run: python scripts/build_database.py"
        )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(str(DB), read_only=True)

    try:
        results = []

        for question, sql in QUERIES.items():
            print(f"\n--- {question} ---")

            try:
                df = con.execute(sql).fetchdf()
                print(df.to_string(index=False))

                # Store one row per question. The result is serialized
                # as JSON so multi-row answers (e.g. city/cuisine) survive.
                results.append({
                    "question": question,
                    "sql": sql,
                    "result": df.to_json(orient="records")
                })

            except Exception as error:
                print(f"ERROR: {error}")
                results.append({
                    "question": question,
                    "sql": sql,
                    "result": f"ERROR: {error}"
                })

        pd.DataFrame(results).to_csv(OUTPUT, index=False)
        print(f"\nSaved answers and SQL to: {OUTPUT}")

    finally:
        con.close()


if __name__ == "__main__":
    main()
