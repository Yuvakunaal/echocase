"""Read one original decision and all its records from the database."""

from echocase_domain.p03 import (
    Allocation,
    CarrierEvent,
    Case,
    Item,
    Policy,
    Refund,
    Replacement,
)
from psycopg import Connection
from psycopg.rows import dict_row


def load_case(connection: Connection, merchant_id: str, decision_id: str) -> Case:
    def rows(query: str, *args: str) -> list[dict]:
        with connection.cursor(row_factory=dict_row) as cursor:
            return cursor.execute(query, (merchant_id, *args)).fetchall()

    found = rows(
        "SELECT d.order_id, d.line_id, d.decided_at, d.reason_code, "
        "o.region, o.currency, o.paid_paise, o.status "
        "FROM decisions d JOIN orders o USING (merchant_id, order_id) "
        "WHERE d.merchant_id = %s AND d.decision_id = %s", decision_id)
    if len(found) != 1:
        raise LookupError(f"No decision {decision_id} for this merchant")
    decision = found[0]
    order = decision["order_id"]

    items = rows("SELECT line_id, quantity, allocated_paid_paise FROM order_items "
                 "WHERE merchant_id = %s AND order_id = %s ORDER BY line_id", order)
    claimed = next(i["quantity"] for i in items if i["line_id"] == decision["line_id"])
    return Case(
        order_id=order,
        line_id=decision["line_id"],
        claimed_units=claimed,  # the seed data has no separate claimed quantity
        region=decision["region"],
        currency=decision["currency"],
        order_paid_paise=decision["paid_paise"],
        decided_at=decision["decided_at"],
        order_status=decision["status"],
        denial_reason=decision["reason_code"],
        items=tuple(Item(**i) for i in items),
        allocations=tuple(Allocation(**a) for a in rows(
            "SELECT parcel_id, line_id, quantity FROM shipment_allocations "
            "WHERE merchant_id = %s AND order_id = %s ORDER BY parcel_id", order)),
        events=tuple(CarrierEvent(**e) for e in rows(
            "SELECT e.source_event_id, e.parcel_id, e.status, e.occurred_at, e.received_at "
            "FROM carrier_events e JOIN shipments s USING (merchant_id, parcel_id) "
            "WHERE e.merchant_id = %s AND s.order_id = %s ORDER BY e.source_event_id", order)),
        refunds=tuple(Refund(**r) for r in rows(
            "SELECT idempotency_key, line_id, units, status, amount_paise, recorded_at "
            "FROM refunds WHERE merchant_id = %s AND order_id = %s", order)),
        replacements=tuple(Replacement(**r) for r in rows(
            "SELECT idempotency_key, line_id, status, recorded_at "
            "FROM replacements WHERE merchant_id = %s AND order_id = %s", order)),
        # There is no chargeback table yet. Only approved policies are stored.
        policies=tuple(Policy(**p) for p in rows(
            "SELECT policy_id, version, region, effective_from, effective_until "
            "FROM policies WHERE merchant_id = %s")),
    )
