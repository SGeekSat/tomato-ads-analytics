
-- =========================================
-- 1. DIMENSION: RESTAURANTS
-- =========================================

CREATE OR REPLACE TABLE dim_restaurant AS

SELECT
    restaurant_id,
    name AS restaurant_name,
    city,
    cuisine,
    rating,
    avg_item_price,
    CAST(onboarded_at AS DATE) AS onboarded_at

FROM raw_restaurants;


-- =========================================
-- 2. DIMENSION: CAMPAIGNS
-- =========================================

CREATE OR REPLACE TABLE dim_campaign AS

SELECT
    campaign_id,
    restaurant_id,
    CAST(start_date AS DATE) AS start_date,
    CAST(end_date AS DATE) AS end_date,
    cpc_bid_inr,
    daily_budget_inr,
    objective

FROM raw_campaigns;


-- =========================================
-- 3. DIMENSION: DATE
-- =========================================

CREATE OR REPLACE TABLE dim_date AS

SELECT
    calendar_date,
    EXTRACT(YEAR FROM calendar_date) AS year,
    EXTRACT(MONTH FROM calendar_date) AS month,
    EXTRACT(DAY FROM calendar_date) AS day,
    EXTRACT(DOW FROM calendar_date) AS day_of_week,
    EXTRACT(WEEK FROM calendar_date) AS calendar_week,
    CASE
        WHEN calendar_date BETWEEN DATE '2026-04-06'
                               AND DATE '2026-04-12'
        THEN 1
        ELSE 1 + CAST(
            FLOOR(
                DATE_DIFF(
                    'day',
                    DATE '2026-04-06',
                    calendar_date
                ) / 7
            ) AS INTEGER
        )
    END AS reporting_week

FROM (
    SELECT unnest(
        generate_series(
            DATE '2026-04-06',
            DATE '2026-10-04',
            INTERVAL 1 DAY
        )
    )::DATE AS calendar_date
);


-- =========================================
-- 4. FACT: ORDERS
-- =========================================

CREATE OR REPLACE TABLE fact_orders AS

WITH ranked_orders AS (

    SELECT
        o.*,
        r.city AS restaurant_city,

        ROW_NUMBER() OVER (
            PARTITION BY o.order_id
            ORDER BY
                (o.customer_id IS NOT NULL) DESC,
                (o.city = r.city) DESC,
                (o.status = 'delivered') DESC,
                o.order_ts,
                o.items_value_inr DESC
        ) AS row_num

    FROM raw_orders o

    LEFT JOIN dim_restaurant r
        ON o.restaurant_id = r.restaurant_id
),

deduplicated AS (

    SELECT *
    FROM ranked_orders
    WHERE row_num = 1

)

SELECT

    order_id,
    restaurant_id,
    customer_id,

    city AS source_city,

    COALESCE(restaurant_city, city) AS city,

    CAST(order_ts AS TIMESTAMP) AS order_ts,
    CAST(order_ts AS DATE) AS order_date,

    platform,
    app_version,
    payment_method,

    items_value_inr,
    delivery_fee_inr,
    discount_inr,

    status,

    CASE
        WHEN status = 'delivered'
        THEN items_value_inr
        ELSE 0
    END AS gmv_gross_inr,

    CASE
        WHEN status = 'delivered'
        THEN items_value_inr - discount_inr
        ELSE 0
    END AS gmv_net_inr

FROM deduplicated;


-- =========================================
-- 5. FACT: AD CLICKS
-- =========================================

CREATE OR REPLACE TABLE fact_ad_clicks AS

SELECT

    c.click_id,
    c.restaurant_id,
    c.customer_id,
    c.campaign_id,

    CAST(c.click_ts AS TIMESTAMP) AS click_ts,
    CAST(c.click_ts AS DATE) AS click_date,

    c.cost_inr,
    c.platform,

    r.city,

    CASE
        WHEN CAST(c.click_ts AS DATE)
             BETWEEN p.start_date AND p.end_date
        THEN TRUE
        ELSE FALSE
    END AS is_in_campaign_window

FROM raw_ad_clicks c

LEFT JOIN dim_restaurant r
    ON c.restaurant_id = r.restaurant_id

LEFT JOIN dim_campaign p
    ON c.campaign_id = p.campaign_id;


-- =========================================
-- 6. FACT: AD IMPRESSIONS
-- =========================================

CREATE OR REPLACE TABLE fact_ad_impressions AS

SELECT

    i.campaign_id,
    p.restaurant_id,
    r.city,

    CAST(i.date AS DATE) AS impression_date,

    i.impressions,
    i.viewable_impressions,

    CASE
        WHEN CAST(i.date AS DATE)
             BETWEEN p.start_date AND p.end_date
        THEN TRUE
        ELSE FALSE
    END AS is_in_campaign_window

FROM raw_ad_impressions i

LEFT JOIN dim_campaign p
    ON i.campaign_id = p.campaign_id

LEFT JOIN dim_restaurant r
    ON p.restaurant_id = r.restaurant_id;


-- =========================================
-- 7. FACT: SESSIONS
-- =========================================

CREATE OR REPLACE TABLE fact_sessions AS

SELECT

    city,
    CAST(date AS DATE) AS session_date,
    platform,
    app_version,
    sessions

FROM raw_sessions;


-- =========================================
-- 8. FACT: CALENDAR
-- =========================================

CREATE OR REPLACE TABLE fact_calendar AS

SELECT

    city,
    CAST(date AS DATE) AS calendar_date,
    rain_mm,
    is_festival,
    festival_name

FROM raw_calendar;
