"""Freeze a case and give every record an ID that agents can cite."""

from dataclasses import asdict
from datetime import datetime

from echocase_domain import p03

GROUPS = {
    "items": p03.Item, "allocations": p03.Allocation, "events": p03.CarrierEvent,
    "refunds": p03.Refund, "replacements": p03.Replacement, "chargebacks": p03.Chargeback,
    "policies": p03.Policy,
}
TIMES = ("decided_at", "occurred_at", "received_at", "recorded_at", "effective_from",
         "effective_until")


def _convert(record: dict, change) -> dict:
    return {k: change(v) if k in TIMES and v is not None else v for k, v in record.items()}


def freeze(case: p03.Case) -> dict:
    data = _convert(asdict(case), datetime.isoformat)
    for name in GROUPS:
        data[name] = [_convert(r, datetime.isoformat) for r in data[name]]
    return data


def thaw(data: dict) -> p03.Case:
    values = _convert(data, datetime.fromisoformat)
    for name, kind in GROUPS.items():
        values[name] = tuple(kind(**_convert(r, datetime.fromisoformat)) for r in data[name])
    return p03.Case(**values)


def evidence(case: p03.Case) -> dict[str, dict]:
    frozen = freeze(case)
    records: dict[str, dict] = {
        "ORDER-STATUS": {
            "order_status": case.order_status, "denial_reason": case.denial_reason,
            "decided_at": frozen["decided_at"], "claimed_line": case.line_id,
        },
        "PARCELS": {"items": frozen["items"], "parcels": frozen["allocations"]},
    }
    for event in frozen["events"]:
        records[event["source_event_id"]] = event
    for group in ("refunds", "replacements", "chargebacks"):
        for record in frozen[group]:
            records[record["idempotency_key"]] = record
    for policy in frozen["policies"]:
        records[f"{policy['policy_id']}@{policy['version']}"] = policy
    return records
