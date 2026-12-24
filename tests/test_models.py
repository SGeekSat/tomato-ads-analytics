
from pathlib import Path
import duckdb
import pytest

DB_PATH = Path(__file__).resolve().parents[1] / "tomato_ads.duckdb"


@pytest.fixture(scope="module")
def con():

    if not DB_PATH.exists():
        pytest.skip("Run build_database.py first")

    connection = duckdb.connect(
        str(DB_PATH),
        read_only=True
    )

    yield connection
    connection.close()


def get_value(con, query):
    return con.execute(query).fetchone()[0]


# =========================================
# UNIQUE + NOT NULL TESTS
# =========================================

def test_primary_keys(con):

    tables = {
        "dim_restaurant": "restaurant_id",
        "dim_campaign": "campaign_id",
        "fact_orders": "order_id",
        "fact_ad_clicks": "click_id"
    }

    for table, column in tables.items():

        null_count = get_value(
            con,
            f"SELECT COUNT(*) FROM {table} WHERE {column} IS NULL"
        )

        duplicate_count = get_value(
            con,
            f"""
            SELECT COUNT(*) - COUNT(DISTINCT {column})
            FROM {table}
            """
        )

        assert null_count == 0
        assert duplicate_count == 0


# =========================================
# FOREIGN KEY RELATIONSHIPS
# =========================================

def test_order_restaurant_relationship(con):

    orphan_count = get_value(
        con,
        """
        SELECT COUNT(*)
        FROM fact_orders o

        LEFT JOIN dim_restaurant r
        ON o.restaurant_id = r.restaurant_id

        WHERE r.restaurant_id IS NULL
        """
    )

    assert orphan_count == 0


def test_click_campaign_relationship(con):

    orphan_count = get_value(
        con,
        """
        SELECT COUNT(*)
        FROM fact_ad_clicks c

        LEFT JOIN dim_campaign p
        ON c.campaign_id = p.campaign_id

        WHERE p.campaign_id IS NULL
        """
    )

    assert orphan_count == 0


# =========================================
# BUSINESS LOGIC TESTS
# =========================================

def test_order_status_values(con):

    invalid = get_value(
        con,
        """
        SELECT COUNT(*)
        FROM fact_orders

        WHERE status NOT IN (
            'delivered',
            'cancelled',
            'payment_failed'
        )
        """
    )

    assert invalid == 0


def test_gmv_logic(con):

    invalid = get_value(
        con,
        """
        SELECT COUNT(*)
        FROM fact_orders

        WHERE
            (status != 'delivered' AND gmv_net_inr != 0)
            OR
            (status = 'delivered'
             AND gmv_net_inr != items_value_inr - discount_inr)
        """
    )

    assert invalid == 0


def test_impressions(con):

    invalid = get_value(
        con,
        """
        SELECT COUNT(*)
        FROM fact_ad_impressions

        WHERE
            impressions < 0
            OR viewable_impressions < 0
            OR viewable_impressions > impressions
        """
    )

    assert invalid == 0


def test_duplicate_orders_removed(con):

    raw_count = get_value(
        con,
        "SELECT COUNT(*) FROM raw_orders"
    )

    fact_count = get_value(
        con,
        "SELECT COUNT(*) FROM fact_orders"
    )

    assert fact_count < raw_count

    unique_count = get_value(
        con,
        "SELECT COUNT(DISTINCT order_id) FROM fact_orders"
    )

    assert fact_count == unique_count
