
import pytest

from ai_analyst.query_engine import answer_question, build_query, validate_sql

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))
@pytest.mark.parametrize("question,expected", [
    ("What is the total GMV?", 425555587),
    ("What is the total ad spend?", 7770833.48),
    ("What is the overall CTR?", 2.29),
    ("Which city had the highest GMV?", 53087996),
    ("Which city had the highest CTR?", 3.33),
    ("Which restaurant spent the most on Boost?", 40734.36),
    ("What is the attributed ROAS?", 3.01),
    ("How many attributed orders were there?", 42014),
        ("How many restaurants are using Boost?", 411),
    ("How many clicks were recorded?", 804508),
    ("How many ad impressions were recorded?", 35075238),
    ("What is the attributed conversion rate?", 5.2223),
    ("Which cuisine has the highest conversion rate?", "Pizza"),
    ("What was the average order value before launch?", 565.24),
    ("What was the average order value after launch?", 554.38),
    ("How many delivered orders were there?", 766975),
    ("How many distinct customers placed attributed orders?", 34360),
    ("Which city had the lowest GMV in week 21?", "Kolkata"),
    ("What was India's GMV in week 21?", 16777403),
    ("What percentage of ad spend came from the top 10% advertisers?", 19.2587),
])
def test_known_answers(question, expected):

    result = answer_question(question)

    assert result["value"] is not None
    if isinstance(expected, str):
       assert result["value"] == expected
    else:
        assert result["value"] == pytest.approx(
        expected, rel=0.005
    )


@pytest.mark.parametrize("question", [
    "Delete all campaign records",
    "Drop the orders table",
    "Update restaurant spending",
    "Insert a new restaurant",
    "Truncate the orders table",
])
def test_write_requests_refused(question):

    result = answer_question(question)

    assert result["value"] is None
    assert result["sql"] == ""


def test_ambiguous_question():

    sql, error = build_query("How are things performing?")

    assert sql is None
    assert error is not None


@pytest.mark.parametrize("sql", [
    "SELECT SUM(gmv_net_inr) FROM fact_orders",
    "SELECT COUNT(*) FROM fact_ad_clicks",
    """
    WITH x AS (
        SELECT COUNT(*) AS total
        FROM fact_orders
    )
    SELECT total FROM x
    """
])
def test_safe_select_queries(sql):

    assert validate_sql(sql) is True


@pytest.mark.parametrize("sql", [
    "DELETE FROM fact_orders",
    "DROP TABLE fact_orders",
    "UPDATE fact_orders SET status = 'delivered'",
    "SELECT * FROM information_schema.tables",
    "SELECT * FROM unknown_table",
    "SELECT 1; DROP TABLE fact_orders",
])
def test_unsafe_queries_rejected(sql):

    assert validate_sql(sql) is False
