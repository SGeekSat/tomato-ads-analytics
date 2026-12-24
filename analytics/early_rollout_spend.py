
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "tomato_ads.duckdb"

con = duckdb.connect(str(DB), read_only=True)

query = """
SELECT
    r.city,
    COUNT(c.click_id) AS clicks,
    ROUND(SUM(c.cost_inr), 2) AS ad_spend_inr
FROM fact_ad_clicks c
JOIN dim_restaurant r
    ON c.restaurant_id = r.restaurant_id
WHERE r.city IN (
    'Bengaluru',
    'Hyderabad',
    'Pune',
    'Chennai'
)
AND CAST(c.click_ts AS DATE) >= DATE '2026-06-01'
AND CAST(c.click_ts AS DATE) < DATE '2026-07-27'
AND c.is_in_campaign_window = TRUE
GROUP BY r.city
ORDER BY r.city;
"""

df = con.execute(query).fetchdf()

print(df.to_string(index=False))

total_spend = df["ad_spend_inr"].sum()

print("\nTotal early rollout spend:", round(total_spend, 2))

estimated_lift = 28628.75 * 4 * 8

if total_spend > 0:
    print(
        "Preliminary incremental ROAS:",
        round(estimated_lift / total_spend, 4)
    )

con.close()
