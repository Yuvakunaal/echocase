"""Load the 40 MADE-UP past refusals. Reads only the facts, never the expected answers."""

import json
from datetime import datetime
from pathlib import Path

from psycopg import Connection
from psycopg.types.json import Jsonb

KEY = Path(__file__).resolve().parents[1] / "fixtures" / "history_answers.json"
SHOPS = {"main": "m-history", "other": "m-history-other"}
EVENT_AT = {("in_transit", "before"): "2026-11-03T09:00:00Z",
            ("delivered", "before"): "2026-11-05T09:00:00Z",
            ("lost", "before"): "2026-11-06T09:00:00Z"}
LATE = "2026-11-10T09:00:00Z"
RECORDED = {"before": "2026-11-07T12:00:00Z", "after": "2026-11-12T12:00:00Z"}


def insert(db: Connection, table: str, **values) -> None:
    columns = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    db.execute(f"INSERT INTO {table} ({columns}) VALUES ({marks}) ON CONFLICT DO NOTHING",
               list(values.values()))


def load_history(db: Connection) -> None:
    key = json.loads(KEY.read_text())
    decided = datetime.fromisoformat(key["decided_at"])
    for merchant in SHOPS.values():
        insert(db, "merchants", merchant_id=merchant, name="Made-up history shop",
               business_time_zone="Asia/Kolkata")
        if not db.execute("SELECT 1 FROM policies WHERE merchant_id = %s", (merchant,)).fetchone():
            insert(db, "policies", merchant_id=merchant, policy_id="P-03", version=1, region="IN",
                   effective_from="2025-12-31T18:30:00Z", effective_until=None, rules=Jsonb({}))
    for case in key["cases"]:
        load_case_facts(db, case["id"], case["facts"], decided)
    db.commit()


def load_case_facts(db: Connection, case_id: str, facts: dict, decided: datetime) -> None:
    merchant = SHOPS[facts["shop"]]
    original = facts.get("same_claim_as")  # a second record of an already loaded claim
    order = f"O-{original or case_id}"
    ids = {"merchant_id": merchant, "order_id": order}
    if not original:
        total = sum(i["paid_paise"] for i in facts["items"].values())
        insert(db, "orders", **ids, customer_ref=f"C-{case_id}", region="IN", currency="INR",
               status="delivered", paid_paise=total, placed_at="2026-11-01T08:00:00Z")
        for line, item in facts["items"].items():
            insert(db, "order_items", **ids, line_id=line,
                   product="headphones" if line == "L1" else "keyboard",
                   quantity=item["quantity"], allocated_paid_paise=item["paid_paise"])
        for parcel, lines in facts["parcels"].items():
            insert(db, "shipments", **ids, parcel_id=f"{order}-{parcel}")
            for line, quantity in lines.items():
                insert(db, "shipment_allocations", **ids, parcel_id=f"{order}-{parcel}",
                       line_id=line, quantity=quantity)
        for parcel, status, when in facts["scans"]:
            at = LATE if when == "after" else EVENT_AT[status, when]
            insert(db, "carrier_events", merchant_id=merchant,
                   source_event_id=f"E-{case_id}-{parcel}-{status}",
                   parcel_id=f"{order}-{parcel}", status=status, occurred_at=at, received_at=at)
        for number, (line, paise, status, when) in enumerate(facts["refunds"], 1):
            insert(db, "refunds", **ids, idempotency_key=f"R-{case_id}-{number}", line_id=line,
                   units=1, status=status, amount_paise=paise,
                   provider_reference=f"FAKE-REF-{case_id}", recorded_at=RECORDED[when])
        for number, (line, status, when) in enumerate(facts["replacements"], 1):
            insert(db, "replacements", **ids, idempotency_key=f"X-{case_id}-{number}",
                   line_id=line, units=1, status=status,
                   provider_reference=f"FAKE-REP-{case_id}", recorded_at=RECORDED[when])
    # A later duplicate record is half an hour newer than the first one.
    at = decided.replace(hour=7, minute=0) if original else decided
    insert(db, "decisions", **ids, decision_id=f"D-{case_id}", line_id=facts["claimed"],
           decided_at=at, outcome=facts["outcome"], reason_code=facts["refusal_reason"],
           policy_id="P-03", policy_version=1, evidence_snapshot=Jsonb({"made_up": True}))
