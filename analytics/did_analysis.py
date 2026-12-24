
from pathlib import Path

import duckdb
import pandas as pd
import statsmodels.formula.api as smf
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "tomato_ads.duckdb"
REPORTS = ROOT / "reports"
REPORTS.mkdir(exist_ok=True)

EARLY_CITIES = [
    "Bengaluru",
    "Hyderabad",
    "Pune",
    "Chennai"
]

LATE_CITIES = [
    "Ahmedabad",
    "Delhi",
    "Jaipur",
    "Kolkata",
    "Mumbai"
]

# Early cities launch on 1 June.
# Late cities launch on 27 July.
# Week 1 begins on Monday, 6 April 2026.

con = duckdb.connect(str(DB), read_only=True)

# 1. Aggregate delivered GMV by city and reporting week.
weekly_gmv = con.execute("""
    SELECT
        city,
        1 + CAST(
            FLOOR(
                DATE_DIFF(
                    'day',
                    DATE '2026-04-06',
                    order_date
                ) / 7
            ) AS INTEGER
        ) AS reporting_week,
        SUM(gmv_net_inr) AS gmv
    FROM fact_orders
    WHERE status = 'delivered'
      AND order_date >= DATE '2026-04-06'
      AND order_date < DATE '2026-10-05'
    GROUP BY city, reporting_week
""").fetchdf()

# 2. Create a complete city-week panel.
cities = EARLY_CITIES + LATE_CITIES

full_index = pd.MultiIndex.from_product(
    [cities, range(1, 17)],
    names=["city", "reporting_week"]
)

panel = (
    weekly_gmv
    .set_index(["city", "reporting_week"])
    .reindex(full_index, fill_value=0)
    .reset_index()
)

# 3. Add treatment indicators.
panel["early_treated"] = panel["city"].isin(
    EARLY_CITIES
).astype(int)

panel["post"] = (
    panel["reporting_week"] >= 9
).astype(int)

panel["treated_post"] = (
    panel["early_treated"] * panel["post"]
)

# Keep only weeks 1–16.
# The later rollout starts in week 17.
panel = panel[panel["reporting_week"] <= 16].copy()

# Save the analytical panel.
panel.to_csv(
    REPORTS / "did_city_week_panel.csv",
    index=False
)

# 4. Difference-in-Differences regression.
# City fixed effects control for persistent city differences.
# Week fixed effects control for common weekly shocks.

did_model = smf.ols(
    "gmv ~ treated_post + C(city) + C(reporting_week)",
    data=panel
).fit(
    cov_type="cluster",
    cov_kwds={"groups": panel["city"]}
)

effect = did_model.params["treated_post"]
ci_low, ci_high = did_model.conf_int().loc["treated_post"]

print("\n========== DIFFERENCE-IN-DIFFERENCES ==========")
print(f"Estimated incremental GMV per city-week: ₹{effect:,.2f}")
print(f"95% confidence interval: ₹{ci_low:,.2f} to ₹{ci_high:,.2f}")
print(f"P-value: {did_model.pvalues['treated_post']:.4f}")
print(f"R-squared: {did_model.rsquared:.4f}")

with open(REPORTS / "did_regression_summary.txt", "w") as f:
    f.write(did_model.summary().as_text())

# 5. Parallel-trends diagnostic.
# Use only the pre-treatment weeks (1–8).
# Test whether early and late cities had different linear
# GMV trends before the early rollout.

pre = panel[panel["reporting_week"] <= 8].copy()

trend_model = smf.ols(
    "gmv ~ early_treated * reporting_week + C(city)",
    data=pre
).fit(
    cov_type="cluster",
    cov_kwds={"groups": pre["city"]}
)

trend_term = "early_treated:reporting_week"

print("\n========== PRE-TREATMENT TREND TEST ==========")
print(
    "Difference in pre-treatment weekly trend: "
    f"₹{trend_model.params[trend_term]:,.2f}"
)
print(
    "Pre-trend interaction p-value: "
    f"{trend_model.pvalues[trend_term]:.4f}"
)

with open(REPORTS / "parallel_trends_summary.txt", "w") as f:
    f.write(trend_model.summary().as_text())

# 6. Plot average weekly GMV for both groups.

group_trends = (
    panel.groupby(
        ["reporting_week", "early_treated"]
    )["gmv"]
    .mean()
    .reset_index()
)

plt.figure(figsize=(11, 6))

for group, label in [
    (1, "Early rollout cities"),
    (0, "Later rollout cities")
]:
    subset = group_trends[
        group_trends["early_treated"] == group
    ]

    plt.plot(
        subset["reporting_week"],
        subset["gmv"],
        marker="o",
        label=label
    )

plt.axvline(
    x=8.5,
    linestyle="--",
    label="Early rollout begins (Week 9)"
)

plt.axvline(
    x=16.5,
    linestyle=":",
    label="Later rollout begins (Week 17)"
)

plt.title("Weekly GMV: Early vs Later Rollout Cities")
plt.xlabel("Reporting Week")
plt.ylabel("Average GMV per City (INR)")
plt.xticks(range(1, 17))
plt.legend()
plt.grid(alpha=0.25)
plt.tight_layout()

plt.savefig(
    REPORTS / "did_parallel_trends.png",
    dpi=150
)

plt.show()

con.close()

print("\nFiles saved in reports/:")
print("- did_city_week_panel.csv")
print("- did_regression_summary.txt")
print("- parallel_trends_summary.txt")
print("- did_parallel_trends.png")
