"""Checks on the seeded test database. Every test undoes its own changes."""

import json
from pathlib import Path

import psycopg
import pytest

URL = "postgresql://echocase@127.0.0.1:55432/echocase_test?sslmode=disable"
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.fixture
def db():
    connection = psycopg.connect(URL)
    yield connection
    connection.rollback()
    connection.close()


def test_order_total_equals_its_items(db):
    rows = db.execute(
        "SELECT o.paid_paise, sum(i.allocated_paid_paise) FROM orders o "
        "JOIN order_items i USING (merchant_id, order_id) GROUP BY o.merchant_id, o.order_id"
    ).fetchall()
    assert len(rows) == 3 and all(paid == items == 1_299_800 for paid, items in rows)


def test_every_item_is_fully_in_parcels(db):
    wrong = db.execute(
        "SELECT i.order_id, i.line_id FROM order_items i "
        "LEFT JOIN shipment_allocations a USING (merchant_id, order_id, line_id) "
        "GROUP BY i.merchant_id, i.order_id, i.line_id "
        "HAVING coalesce(sum(a.quantity), 0) <> i.quantity"
    ).fetchall()
    assert wrong == []


def test_every_expected_case_has_a_decision(db):
    cases = json.loads((FIXTURES / "expected.json").read_text())["cases"]
    found = {row[0] for row in db.execute("SELECT decision_id FROM decisions")}
    assert found == {case["decision_id"] for case in cases}


@pytest.mark.parametrize(
    ("statement", "error"),
    [
        ("UPDATE decisions SET outcome = 'approved'", psycopg.errors.RaiseException),
        ("DELETE FROM decisions", psycopg.errors.RaiseException),
        (
            "INSERT INTO policies SELECT merchant_id, policy_id, 2, region, effective_from, "
            "effective_until, rules FROM policies",
            psycopg.errors.ExclusionViolation,
        ),
        ("INSERT INTO carrier_events SELECT * FROM carrier_events",
         psycopg.errors.UniqueViolation),
        ("INSERT INTO refunds SELECT * FROM refunds", psycopg.errors.UniqueViolation),
        ("UPDATE orders SET paid_paise = -1", psycopg.errors.CheckViolation),
    ],
)
def test_database_refuses_bad_changes(db, statement, error):
    with pytest.raises(error):
        db.execute(statement)
