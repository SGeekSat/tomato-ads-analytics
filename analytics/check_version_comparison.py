import duckdb

con = duckdb.connect("tomato_ads.duckdb", read_only=True)

query = """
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

    SUM(CASE WHEN status = 'payment_failed'
        THEN 1 ELSE 0 END) AS failures,

    ROUND(
        100.0 * SUM(CASE WHEN status = 'payment_failed'
            THEN 1 ELSE 0 END) / COUNT(*), 2
    ) AS failure_rate_percent

FROM fact_orders
WHERE city = 'Kolkata'
  AND order_date BETWEEN DATE '2026-08-24'
                     AND DATE '2026-08-30'
GROUP BY version_group
ORDER BY failure_rate_percent DESC;
"""

print(con.execute(query).df().to_string(index=False))
con.close()