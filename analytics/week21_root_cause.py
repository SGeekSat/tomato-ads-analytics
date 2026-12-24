
from pathlib import Path
import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "tomato_ads.duckdb"
REPORTS = ROOT / "reports"

REPORTS.mkdir(exist_ok=True)

con = duckdb.connect(str(DB), read_only=True)

# Week 20: 17–23 August 2026
# Week 21: 24–30 August 2026

# --------------------------------------------------
# 1. KOLKATA GMV DECOMPOSITION
# --------------------------------------------------

print("\n========== 1. KOLKATA GMV DECOMPOSITION ==========")

decomposition_sql = """
WITH weekly_sessions AS (
    SELECT
        CASE
            WHEN session_date BETWEEN DATE '2026-08-17'
                          AND DATE '2026-08-23'
                THEN 20
            WHEN session_date BETWEEN DATE '2026-08-24'
                          AND DATE '2026-08-30'
                THEN 21
        END AS week,
        SUM(sessions) AS sessions
    FROM fact_sessions
    WHERE city = 'Kolkata'
       AND session_date BETWEEN DATE '2026-08-17'
                            AND DATE '2026-08-30'
    GROUP BY week
),
weekly_orders AS (
    SELECT
        CASE
            WHEN order_date BETWEEN DATE '2026-08-17'
                                AND DATE '2026-08-23'
                THEN 20
            WHEN order_date BETWEEN DATE '2026-08-24'
                                AND DATE '2026-08-30'
                THEN 21
        END AS week,

        COUNT(*) AS order_attempts,

        COUNT(*) FILTER (
            WHERE status = 'delivered'
        ) AS delivered_orders,

        COUNT(*) FILTER (
            WHERE status = 'cancelled'
        ) AS cancelled_orders,

        COUNT(*) FILTER (
            WHERE status = 'payment_failed'
        ) AS payment_failed_orders,

        SUM(
            CASE
                WHEN status = 'delivered'
                THEN gmv_net_inr
                ELSE 0
            END
        ) AS gmv

    FROM fact_orders
    WHERE city = 'Kolkata'
      AND order_date BETWEEN DATE '2026-08-17'
                         AND DATE '2026-08-30'
    GROUP BY week
)
SELECT
    o.week,
    s.sessions,
    o.order_attempts,
    o.delivered_orders,
    o.cancelled_orders,
    o.payment_failed_orders,
    ROUND(o.gmv, 2) AS gmv,

    ROUND(
        o.delivered_orders * 100.0 /
        NULLIF(s.sessions, 0), 4
    ) AS session_to_delivery_percent,

    ROUND(
        o.gmv / NULLIF(o.delivered_orders, 0), 2
    ) AS aov

FROM weekly_orders o
JOIN weekly_sessions s USING (week)
ORDER BY o.week;
"""

decomposition = con.execute(decomposition_sql).fetchdf()
print(decomposition.to_string(index=False))

decomposition.to_csv(
    REPORTS / "kolkata_gmv_decomposition.csv",
    index=False
)

# Calculate percentage changes between weeks.
if len(decomposition) == 2:
    w20 = decomposition.iloc[0]
    w21 = decomposition.iloc[1]

    print("\nWEEK 20 TO WEEK 21 CHANGES")

    for column, label in [
        ("sessions", "Sessions"),
        ("delivered_orders", "Delivered orders"),
        ("session_to_delivery_percent", "Session-to-delivery rate"),
        ("aov", "Average order value"),
        ("gmv", "GMV")
    ]:
        old = w20[column]
        new = w21[column]

        change = (
            (new - old) * 100 / old
            if old != 0 else None
        )

        print(
            f"{label}: {change:.2f}%"
            if change is not None
            else f"{label}: unavailable"
        )


# --------------------------------------------------
# 2. PAYMENT FAILURE BY APP VERSION AND PLATFORM
# --------------------------------------------------

print("\n========== 2. APP VERSION FAILURE ANALYSIS ==========")

app_version_sql = """
SELECT
    CASE
        WHEN platform = 'android' AND app_version = '7.4.0'
            THEN 'Android 7.4.0'
        WHEN platform = 'android'
            THEN 'Other Android versions'
        WHEN platform = 'ios'
            THEN 'iOS'
        ELSE 'Web'
    END AS version_group,

    COUNT(*) AS attempts,

    SUM(CASE
        WHEN status = 'payment_failed' THEN 1
        ELSE 0
    END) AS failures,

    ROUND(
        100.0 * SUM(CASE
            WHEN status = 'payment_failed' THEN 1
            ELSE 0
        END) / COUNT(*),
        2
    ) AS failure_rate_percent,

    SUM(CASE
        WHEN status = 'payment_failed'
        THEN items_value_inr - discount_inr
        ELSE 0
    END) AS failed_basket_value_inr

FROM fact_orders
WHERE city = 'Kolkata'
  AND order_date BETWEEN DATE '2026-08-24'
                     AND DATE '2026-08-30'

GROUP BY version_group
ORDER BY failure_rate_percent DESC;
"""

app_version = con.execute(app_version_sql).fetchdf()
print(app_version.to_string(index=False))

app_version.to_csv(
    REPORTS / "kolkata_app_version_failures.csv",
    index=False
)


# --------------------------------------------------
# 3. PAYMENT METHOD FAILURE ANALYSIS
# --------------------------------------------------

print("\n========== 3. PAYMENT METHOD ANALYSIS ==========")

payment_sql = """
SELECT
    platform,
    app_version,
    payment_method,

    COUNT(*) AS order_attempts,

    COUNT(*) FILTER (
        WHERE status = 'payment_failed'
    ) AS failed_attempts,

    ROUND(
        COUNT(*) FILTER (
            WHERE status = 'payment_failed'
        ) * 100.0 / NULLIF(COUNT(*), 0),
        2
    ) AS failure_rate_percent,

    ROUND(
        SUM(
            CASE
                WHEN status = 'payment_failed'
                THEN items_value_inr - discount_inr
                ELSE 0
            END
        ), 2
    ) AS failed_basket_value_inr

FROM fact_orders
WHERE city = 'Kolkata'
  AND order_date BETWEEN DATE '2026-08-24'
                     AND DATE '2026-08-30'
GROUP BY platform, app_version, payment_method
ORDER BY failed_attempts DESC;
"""

payment = con.execute(payment_sql).fetchdf()
print(payment.to_string(index=False))

payment.to_csv(
    REPORTS / "kolkata_payment_method_failures.csv",
    index=False
)


# --------------------------------------------------
# 4. COMPARE APP VERSION 7.4.0 AGAINST OTHER VERSIONS
# --------------------------------------------------

print("\n========== 4. VERSION 7.4.0 COMPARISON ==========")

comparison_sql = """
SELECT
    CASE
        WHEN app_version = '7.4.0'
            THEN 'Version 7.4.0'
        ELSE 'Other versions'
    END AS version_group,

    COUNT(*) AS attempts,

    COUNT(*) FILTER (
        WHERE status = 'payment_failed'
    ) AS failures,

    ROUND(
        COUNT(*) FILTER (
            WHERE status = 'payment_failed'
        ) * 100.0 / NULLIF(COUNT(*), 0),
        2
    ) AS failure_rate_percent,

    ROUND(
        SUM(
            CASE
                WHEN status = 'payment_failed'
                THEN items_value_inr - discount_inr
                ELSE 0
            END
        ), 2
    ) AS failed_basket_value_inr

FROM fact_orders
WHERE city = 'Kolkata'
  AND platform = 'Android'
  AND order_date BETWEEN DATE '2026-08-24'
                     AND DATE '2026-08-30'
GROUP BY version_group
ORDER BY version_group;
"""

comparison = con.execute(comparison_sql).fetchdf()
print(comparison.to_string(index=False))

comparison.to_csv(
    REPORTS / "kolkata_version_740_comparison.csv",
    index=False
)


# --------------------------------------------------
# 5. WEEK 20 VS WEEK 21 PAYMENT FAILURES
# --------------------------------------------------

print("\n========== 5. WEEKLY PAYMENT FAILURE COMPARISON ==========")

weekly_failure_sql = """
SELECT
    CASE
        WHEN order_date BETWEEN DATE '2026-08-17'
                            AND DATE '2026-08-23'
            THEN 20
        ELSE 21
    END AS week,

    platform,
    app_version,

    COUNT(*) AS attempts,

    COUNT(*) FILTER (
        WHERE status = 'payment_failed'
    ) AS failures,

    ROUND(
        COUNT(*) FILTER (
            WHERE status = 'payment_failed'
        ) * 100.0 / NULLIF(COUNT(*), 0),
        2
    ) AS failure_rate_percent

FROM fact_orders
WHERE city = 'Kolkata'
  AND order_date BETWEEN DATE '2026-08-17'
                     AND DATE '2026-08-30'
GROUP BY week, platform, app_version
ORDER BY week, failures DESC;
"""

weekly_failures = con.execute(weekly_failure_sql).fetchdf()
print(weekly_failures.to_string(index=False))

weekly_failures.to_csv(
    REPORTS / "kolkata_weekly_app_failures.csv",
    index=False
)


# --------------------------------------------------
# 6. KOLKATA SESSION TREND BY PLATFORM AND APP VERSION
# --------------------------------------------------

print("\n========== 6. SESSION TREND ==========")

session_sql = """
SELECT
    CASE
        WHEN session_date BETWEEN DATE '2026-08-17'
                              AND DATE '2026-08-23'
            THEN 20
        ELSE 21
    END AS week,

    platform,
    app_version,

    SUM(sessions) AS sessions

FROM fact_sessions
WHERE city = 'Kolkata'
  AND session_date BETWEEN DATE '2026-08-17'
                       AND DATE '2026-08-30'
GROUP BY week, platform, app_version
ORDER BY week, sessions DESC;
"""

sessions = con.execute(session_sql).fetchdf()
print(sessions.to_string(index=False))

sessions.to_csv(
    REPORTS / "kolkata_session_trends.csv",
    index=False
)


# --------------------------------------------------
# 7. FINISH
# --------------------------------------------------

con.close()

print("\n========== ANALYSIS COMPLETE ==========")
print("Reports saved in:", REPORTS)
