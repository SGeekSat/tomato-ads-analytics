import duckdb

con = duckdb.connect("tomato_ads.duckdb", read_only=True)

tables = [
    "dim_restaurant",
    "dim_campaign",
    "fact_orders",
    "fact_ad_clicks",
    "fact_ad_impressions",
    "fact_sessions"
]

for table in tables:
    print(f"\n{'='*20} {table} {'='*20}")
    print(con.execute(f"DESCRIBE {table}").df().to_string(index=False))

con.close()