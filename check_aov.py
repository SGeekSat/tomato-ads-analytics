import duckdb

con = duckdb.connect("tomato_ads.duckdb", read_only=True)

result = con.execute("""
    SELECT
        CASE
            WHEN order_date < DATE '2026-06-01' THEN 'Before launch'
            ELSE 'After launch'
        END AS period,
        COUNT(*) AS delivered_orders,
        AVG(items_value_inr) AS gross_aov,
        AVG(gmv_net_inr) AS net_aov
    FROM fact_orders
    WHERE status = 'delivered'
    GROUP BY 1
    ORDER BY 1;
""").fetchdf()

print(result)
con.close()