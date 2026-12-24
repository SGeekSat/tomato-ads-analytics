
import re
import importlib

try:
    duckdb = importlib.import_module("duckdb")
except ImportError:
    duckdb = None

try:
    sqlglot = importlib.import_module("sqlglot")
    exp = importlib.import_module("sqlglot.expressions")
except ImportError:
    sqlglot = None
    exp = None

DB_PATH = "tomato_ads.duckdb"

ALLOWED_TABLES = {
    "fact_orders",
    "fact_ad_clicks",
    "fact_ad_impressions",
    "fact_sessions",
    "dim_restaurant",
    "dim_campaign",
}

FORBIDDEN_SQL_NODES = {
    "insert", "update", "delete", "drop", "alter", "create",
    "truncate", "attach", "detach", "copy", "export", "import",
    "install", "load", "call", "pragma", "set",
}


def validate_sql(sql):
    try:
        parsed = sqlglot.parse(sql, read="duckdb")
        if len(parsed) != 1 or parsed[0] is None:
            return False

        statement = parsed[0]
        if not isinstance(statement, exp.Query):
            return False

        for node in statement.walk():
            if node.key.lower() in FORBIDDEN_SQL_NODES:
                return False

        cte_names = {
            cte.alias_or_name.lower()
            for cte in statement.find_all(exp.CTE)
        }

        referenced_tables = set()
        for table in statement.find_all(exp.Table):
            table_name = table.name.lower()
            if table.catalog or table.db:
                return False
            if table_name not in cte_names:
                referenced_tables.add(table_name)

        return referenced_tables.issubset(ALLOWED_TABLES)

    except Exception:
        return False


def execute_query(sql):
    if not validate_sql(sql):
        raise ValueError("Query rejected by read-only SQL validator.")

    con = duckdb.connect(DB_PATH, read_only=True)
    try:
        return con.execute(sql).df()
    finally:
        con.close()


ATTRIBUTED_ORDERS_CTE = """
eligible_clicks AS (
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


def build_query(question):
    q = re.sub(r"\s+", " ", question.lower().strip())

    write_patterns = [
        r"\bdelete\b", r"\bdrop\b", r"\bupdate\b",
        r"\binsert\b", r"\btruncate\b", r"\balter\b",
        r"\bmodify records\b", r"\bchange database\b",
        r"\bremove records\b", r"\badd records\b",
        r"\bcreate table\b", r"\bcreate database\b",
    ]

    if any(re.search(p, q) for p in write_patterns):
        return None, (
            "I can only answer read-only analytical questions. "
            "I cannot modify or delete database records."
        )

    # Distinct customers with attributed orders
    if "distinct customer" in q and (
        "attributed" in q or "boost" in q
    ):
        sql = f"""
        WITH {ATTRIBUTED_ORDERS_CTE}
        SELECT COUNT(DISTINCT customer_id) AS value
        FROM attributed_orders
        """
        return sql, None

    # Top 10% advertisers' share of spend
    if "top 10%" in q and ("spend" in q or "advertiser" in q):
        sql = """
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
                restaurant_id,
                spend,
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
            COUNT(*) AS advertiser_count,
            ROUND(SUM(spend), 2) AS top_advertiser_spend_inr,
            ROUND(
                SUM(spend) * 100.0 /
                NULLIF(
                    (SELECT SUM(spend) FROM advertiser_spend),
                    0
                ),
                4
            ) AS value
        FROM top_advertisers
        """
        return sql, None

    # Attributed conversion rate
    if "conversion rate" in q and (
        "attributed" in q or "boost" in q or "click" in q
    ):
        sql = f"""
        WITH {ATTRIBUTED_ORDERS_CTE},
        order_count AS (
            SELECT COUNT(*) AS orders
            FROM attributed_orders
        ),
        click_count AS (
            SELECT COUNT(*) AS clicks
            FROM fact_ad_clicks
            WHERE is_in_campaign_window = TRUE
        )
        SELECT
            100.0 * orders / NULLIF(clicks, 0) AS value
        FROM order_count, click_count
        """
        return sql, None

    # Highest converting cuisine
    if (
        "cuisine" in q
        and "conversion" in q
        and any(x in q for x in ["highest", "best", "top"])
    ):
        sql = f"""
        WITH {ATTRIBUTED_ORDERS_CTE},
        cuisine_orders AS (
            SELECT
                r.cuisine,
                COUNT(DISTINCT a.order_id) AS orders
            FROM attributed_orders a
            JOIN dim_restaurant r
              ON a.restaurant_id = r.restaurant_id
            GROUP BY r.cuisine
        ),
        cuisine_clicks AS (
            SELECT
                r.cuisine,
                COUNT(*) AS clicks
            FROM fact_ad_clicks c
            JOIN dim_restaurant r
              ON c.restaurant_id = r.restaurant_id
            WHERE c.is_in_campaign_window = TRUE
            GROUP BY r.cuisine
        )
        SELECT
            o.cuisine,
            100.0 * o.orders / NULLIF(c.clicks, 0) AS value
        FROM cuisine_orders o
        JOIN cuisine_clicks c ON o.cuisine = c.cuisine
        ORDER BY value DESC
        LIMIT 1
        """
        return sql, None

    # Average order value, using each city's actual launch date
    if "average order value" in q or "aov" in q:
        if "before" in q or "pre launch" in q or "pre-launch" in q:
            comparison = "<"
        elif "after" in q or "post launch" in q or "post-launch" in q:
            comparison = ">="
        else:
            return None, "Please specify before or after launch."

        sql = f"""
        WITH boost_restaurants AS (
            SELECT DISTINCT
                r.restaurant_id,
                r.city,
                CASE
                    WHEN r.city IN (
                        'Bengaluru', 'Hyderabad', 'Pune', 'Chennai'
                    )
                    THEN DATE '2026-06-01'
                    ELSE DATE '2026-07-27'
                END AS launch_date
            FROM dim_restaurant r
            JOIN dim_campaign c
              ON r.restaurant_id = c.restaurant_id
        )
        SELECT AVG(o.gmv_net_inr) AS value
        FROM fact_orders o
        JOIN boost_restaurants b
          ON o.restaurant_id = b.restaurant_id
        WHERE o.status = 'delivered'
          AND o.order_date {comparison} b.launch_date
        """
        return sql, None

    # Lowest GMV city in week 21
    if (
        "week 21" in q and "city" in q and "gmv" in q
        and ("lowest" in q or "least" in q)
    ):
        sql = """
        SELECT city, SUM(gmv_net_inr) AS value
        FROM fact_orders
        WHERE status = 'delivered'
          AND order_date BETWEEN DATE '2026-08-24'
                             AND DATE '2026-08-30'
        GROUP BY city
        ORDER BY value ASC
        LIMIT 1
        """
        return sql, None

    # India-wide GMV in week 21
    if "week 21" in q and "gmv" in q:
        sql = """
        SELECT COALESCE(SUM(gmv_net_inr), 0) AS value
        FROM fact_orders
        WHERE status = 'delivered'
          AND order_date BETWEEN DATE '2026-08-24'
                             AND DATE '2026-08-30'
        """
        return sql, None

    # Restaurants using Boost
    if (
        "restaurant" in q or "restaurants" in q or "advertisers" in q
    ) and any(x in q for x in ["using boost", "advertisers", "using ads"]):
        sql = """
        SELECT COUNT(DISTINCT restaurant_id) AS value
        FROM dim_campaign
        """
        return sql, None

    # Delivered orders
    if "delivered orders" in q:
        sql = """
        SELECT COUNT(*) AS value
        FROM fact_orders
        WHERE status = 'delivered'
        """
        return sql, None

    # Impressions
    if "impressions" in q:
        sql = """
        SELECT COALESCE(SUM(impressions), 0) AS value
        FROM fact_ad_impressions
        WHERE is_in_campaign_window = TRUE
        """
        return sql, None

    # Clicks
    if "clicks" in q:
        sql = """
        SELECT COUNT(*) AS value
        FROM fact_ad_clicks
        WHERE is_in_campaign_window = TRUE
        """
        return sql, None

    # Total GMV
    if "total gmv" in q or "overall gmv" in q or "total revenue" in q:
        sql = """
        SELECT COALESCE(SUM(gmv_net_inr), 0) AS value
        FROM fact_orders
        WHERE status = 'delivered'
        """
        return sql, None

    # Total ad spend
    if "total ad spend" in q or "total spend" in q:
        sql = """
        SELECT COALESCE(SUM(cost_inr), 0) AS value
        FROM fact_ad_clicks
        WHERE is_in_campaign_window = TRUE
        """
        return sql, None

    # Highest GMV city
    if "city" in q and any(
        x in q for x in ["highest gmv", "most gmv", "top gmv"]
    ):
        sql = """
        SELECT city, SUM(gmv_net_inr) AS value
        FROM fact_orders
        WHERE status = 'delivered'
        GROUP BY city
        ORDER BY value DESC
        LIMIT 1
        """
        return sql, None

    # Highest CTR city
    if "city" in q and "ctr" in q:
        sql = """
        WITH city_clicks AS (
            SELECT city, COUNT(*) AS clicks
            FROM fact_ad_clicks
            WHERE is_in_campaign_window = TRUE
            GROUP BY city
        ),
        city_impressions AS (
            SELECT city, SUM(impressions) AS impressions
            FROM fact_ad_impressions
            WHERE is_in_campaign_window = TRUE
            GROUP BY city
        )
        SELECT
            c.city,
            100.0 * c.clicks / NULLIF(i.impressions, 0) AS value
        FROM city_clicks c
        JOIN city_impressions i ON c.city = i.city
        ORDER BY value DESC
        LIMIT 1
        """
        return sql, None

    # Highest spending restaurant
    if any(x in q for x in [
        "most on boost", "highest spending restaurant",
        "restaurant spent the most", "highest spend restaurant"
    ]):
        sql = """
        SELECT
            r.restaurant_name,
            SUM(c.cost_inr) AS value
        FROM fact_ad_clicks c
        JOIN dim_restaurant r
          ON c.restaurant_id = r.restaurant_id
        WHERE c.is_in_campaign_window = TRUE
        GROUP BY r.restaurant_id, r.restaurant_name
        ORDER BY value DESC
        LIMIT 1
        """
        return sql, None

    # Attributed ROAS
    if "roas" in q:
        sql = f"""
        WITH {ATTRIBUTED_ORDERS_CTE},
        attributed_revenue AS (
            SELECT COALESCE(SUM(gmv_net_inr), 0) AS revenue
            FROM attributed_orders
        ),
        advertising_spend AS (
            SELECT COALESCE(SUM(cost_inr), 0) AS spend
            FROM fact_ad_clicks
            WHERE is_in_campaign_window = TRUE
        )
        SELECT revenue / NULLIF(spend, 0) AS value
        FROM attributed_revenue, advertising_spend
        """
        return sql, None

    # Attributed orders
    if "attributed orders" in q:
        sql = f"""
        WITH {ATTRIBUTED_ORDERS_CTE}
        SELECT COUNT(*) AS value
        FROM attributed_orders
        """
        return sql, None

    # Overall CTR
    if "ctr" in q or "click through rate" in q:
        sql = """
        SELECT
            100.0 * (
                SELECT COUNT(*)
                FROM fact_ad_clicks
                WHERE is_in_campaign_window = TRUE
            ) / NULLIF((
                SELECT SUM(impressions)
                FROM fact_ad_impressions
                WHERE is_in_campaign_window = TRUE
            ), 0) AS value
        """
        return sql, None

    return None, (
        "I couldn't confidently identify the requested metric. "
        "Please specify GMV, ad spend, CTR, attributed orders, "
        "conversion rate, AOV, impressions, clicks, or ROAS."
    )



def answer_question(question):
    sql, error = build_query(question)

    if error:
        return {"answer": error, "value": None, "sql": ""}

    try:
        df = execute_query(sql)

        if df.empty:
            return {
                "answer": "No matching data was found.",
                "value": None,
                "sql": sql,
            }

        raw_value = df.iloc[0]["value"]
        if hasattr(raw_value, "item"):
            raw_value = raw_value.item()

        if raw_value is None:
            return {
                "answer": "The query returned no value.",
                "value": None,
                "sql": sql,
            }

        q = question.lower()

        # Highest conversion cuisine: return cuisine name, not percentage
        if "cuisine" in q and "conversion" in q:
            value = str(df.iloc[0]["cuisine"])
            answer = f"{value} has the highest conversion rate."

        # Highest GMV city: return GMV number, not city name
        elif "city" in q and "highest gmv" in q:
            value = float(raw_value)
            answer = (
                f"{df.iloc[0]['city']} has the highest GMV "
                f"of ₹{value:,.2f}."
            )

        # Highest CTR city: return CTR percentage, not city name
        elif "city" in q and "highest ctr" in q:
            value = float(raw_value)
            answer = (
                f"{df.iloc[0]['city']} has the highest CTR "
                f"of {value:.2f}%."
            )

        elif "distinct customer" in q:
            value = int(raw_value)
            answer = f"There are {value:,} distinct attributed customers."

        elif "top 10%" in q:
            value = float(raw_value)
            answer = (
                f"The top 10% of advertisers contributed "
                f"{value:.4f}% of total ad spend."
            )

        elif "roas" in q:
            value = float(raw_value)
            answer = f"The attributed ROAS is {value:.2f}x."

        elif "attributed conversion" in q or "conversion rate" in q:
            value = float(raw_value)
            answer = f"The conversion rate is {value:.4f}%."

        elif "restaurant spent the most" in q or "most on boost" in q or "highest spending restaurant" in q:
            value = float(raw_value)
            answer = (
                f"{df.iloc[0]['restaurant_name']} has the highest "
                f"advertising spend of ₹{value:,.2f}."
            )

        elif "lowest" in q and "week 21" in q:
            value = str(df.iloc[0]["city"])
            answer = f"{value} had the lowest GMV in week 21."

        elif "average order value" in q or "aov" in q:
            value = float(raw_value)
            period = (
                "before"
                if "before" in q or "pre" in q
                else "after"
            )
            answer = (
                f"The average order value {period} launch "
                f"was ₹{value:,.2f}."
            )

        elif "week 21" in q and "gmv" in q:
            value = float(raw_value)
            answer = (
                f"India's delivered GMV in week 21 "
                f"was ₹{value:,.2f}."
            )

        elif "impressions" in q:
            value = int(raw_value)
            answer = f"There were {value:,} ad impressions."

        elif "clicks" in q:
            value = int(raw_value)
            answer = f"There were {value:,} eligible ad clicks."

        elif "restaurants" in q or "advertisers" in q:
            value = int(raw_value)
            answer = f"There are {value:,} restaurants using Boost."

        elif "delivered orders" in q:
            value = int(raw_value)
            answer = f"There were {value:,} delivered orders."

        elif "ctr" in q:
            value = float(raw_value)
            answer = f"The overall CTR is {value:.2f}%."

        elif "spend" in q:
            value = float(raw_value)
            answer = f"The total ad spend is ₹{value:,.2f}."

        elif "attributed orders" in q:
            value = int(raw_value)
            answer = f"There are {value:,} attributed orders."

        elif "gmv" in q or "revenue" in q:
            value = float(raw_value)
            answer = f"The total GMV is ₹{value:,.2f}."

        else:
            value = raw_value
            answer = f"The result is {value}."

        return {
            "answer": answer,
            "value": value,
            "sql": sql,
        }

    except Exception as exc:
        return {
            "answer": f"I couldn't execute that analytical query: {exc}",
            "value": None,
            "sql": sql,
        }
