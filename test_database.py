# import duckdb

# con = duckdb.connect("tomato_ads.duckdb", read_only=True)

# # 1. Check all tables
# print(con.execute("SHOW TABLES").fetchdf())

# # 2. Check delivered orders
# print(con.execute("""
#     SELECT COUNT(*)
#     FROM fact_orders
#     WHERE status = 'delivered'
# """).fetchall())

# # 3. Calculate total GMV
# print(con.execute("""
#     SELECT
#         ROUND(SUM(gmv_net_inr), 2) AS total_gmv
#     FROM fact_orders
# """).fetchdf())

# # 4. Compare city-level GMV
# print(con.execute("""
#     SELECT
#         city,
#         ROUND(SUM(gmv_net_inr), 2) AS gmv,
#         COUNT(*) AS order_attempts
#     FROM fact_orders
#     WHERE status = 'delivered'
#     GROUP BY city
#     ORDER BY gmv DESC
# """).fetchdf())

# # 5. Check campaign spend
# print(con.execute("""
#     SELECT
#         SUM(cost_inr) AS recorded_spend,
#         SUM(
#             CASE WHEN is_in_campaign_window
#             THEN cost_inr ELSE 0 END
#         ) AS validated_spend
#     FROM fact_ad_clicks
# """).fetchdf())

# con.close()
import duckdb

con = duckdb.connect("tomato_ads.duckdb", read_only=True)

print(con.execute("DESCRIBE dim_restaurant").df().to_string(index=False))

con.close()