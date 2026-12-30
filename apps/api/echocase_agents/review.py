"""Historical reviewer: fixed searches, rules only, no AI. It never moves money."""

from echocase_domain import p03
from psycopg import Connection
from psycopg.types.json import Jsonb

# NOT_RECORDED is kept in: the trace is incomplete, so the cause is labelled unverified.
REASONS = ["ORDER_STATUS_DELIVERED", "NOT_RECORDED"]

SEARCHED = "SELECT count(*) FROM decisions WHERE merchant_id = %(shop)s"

# Missing-item refusals on orders with several parcels, one row per claimed line.
CANDIDATES = """
SELECT DISTINCT ON (d.order_id, d.line_id) d.decision_id, d.order_id, d.line_id, d.reason_code
FROM decisions d JOIN orders o USING (merchant_id, order_id)
WHERE d.merchant_id = %(shop)s AND d.outcome = 'denied' AND d.reason_code = ANY(%(reasons)s)
  AND d.policy_id = 'P-03' AND o.status = 'delivered'
  AND (SELECT count(*) FROM shipments s
       WHERE (s.merchant_id, s.order_id) = (d.merchant_id, d.order_id)) >= 2
ORDER BY d.order_id, d.line_id, d.decided_at
"""

# Every refusal where some parcel of the order was reported lost before the decision.
REFUSALS_WITH_A_LOSS = """
SELECT DISTINCT ON (d.order_id, d.line_id) d.decision_id, d.order_id, d.line_id, d.reason_code,
       (SELECT count(*) FROM shipments s
        WHERE (s.merchant_id, s.order_id) = (d.merchant_id, d.order_id))
FROM decisions d
WHERE d.merchant_id = %(shop)s AND d.outcome = 'denied' AND EXISTS (
    SELECT 1 FROM shipments s JOIN carrier_events e USING (merchant_id, parcel_id)
    WHERE (s.merchant_id, s.order_id) = (d.merchant_id, d.order_id)
      AND e.status = 'lost' AND e.received_at < d.decided_at)
ORDER BY d.order_id, d.line_id, d.decided_at
"""


def lost_events(case: p03.Case) -> list[p03.CarrierEvent]:
    """Loss reports on a parcel that could hold the claimed item."""
    mine = {a.parcel_id for a in case.allocations if a.line_id == case.line_id}
    return [e for e in case.events if e.status == "lost" and (not mine or e.parcel_id in mine)]


def group_of(then: p03.Result, cause: str) -> str:
    """Decided by what could be known at the time."""
    if cause == "unverified":
        return "unclear"
    if then.action is p03.Action.RECOMMEND_REVIEW:
        return "mistake"
    if then.action in (p03.Action.UPHOLD_DENIAL, p03.Action.BLOCK_DUPLICATE):
        return "correct_refusal"
    return "unclear"


def check(result: p03.Result) -> dict:
    return {"action": str(result.action), "rule": result.rule, "reason": result.reason,
            "explanation": result.explanation, "amount_paise": result.amount_paise,
            "policy_version": result.policy_version, "evidence_ids": list(result.evidence_ids)}


def person_note(then: p03.Result, group: str | None, cause: str, why_outside: str | None) -> str:
    if why_outside:
        detail = f"this case is not counted in this review: {why_outside}"
    elif cause == "unverified":
        detail = "why the claim was refused was not recorded"
    elif then.action is p03.Action.HOLD_UNLINKED:
        detail = "the claimed item cannot be linked to a parcel"
    elif then.action is p03.Action.HOLD_RECONCILIATION:
        detail = f"a refund or replacement needs sorting out ({then.explanation})"
    elif then.action is p03.Action.REQUEST_EVIDENCE:
        detail = f"the carrier records conflict or are incomplete ({then.explanation})"
    else:
        detail = f"the refusal is {group} ({then.explanation})"
    return f"Needs a person to check: a parcel was reported lost, and {detail}."


def replay(db: Connection, shop: str, item: dict) -> dict:
    from db.load_case import load_case

    case = load_case(db, shop, item["decision_id"])
    then, now = p03.evaluate_at_decision(case), p03.evaluate_now(case)
    lost = lost_events(case)
    known_then = any(e.received_at < case.decided_at for e in lost)
    cause = "unverified" if item["reason_code"] == "NOT_RECORDED" else "verified"
    reviewed = item["why_outside"] is None
    group = group_of(then, cause) if reviewed else None
    needs = known_then and group not in ("mistake", "correct_refusal")
    late_loss = any(e.received_at >= case.decided_at for e in lost)
    return {
        "data": "MADE-UP", "original_case": item["decision_id"], "reviewed": reviewed,
        "group": group, "cause": cause,
        "original": {"outcome": "denied", "reason_code": item["reason_code"],
                     "decided_at": case.decided_at.isoformat()},
        "then": check(then), "now": check(now),
        "open_new_review": reviewed and (now.action is p03.Action.RECOMMEND_REVIEW or late_loss),
        "needs_person": person_note(then, group, cause, item["why_outside"]) if needs else None,
    }


def work_list(db: Connection, shop: str) -> list[dict]:
    args = {"shop": shop, "reasons": REASONS}
    work = [{"decision_id": d, "order_id": o, "line_id": line, "reason_code": r,
             "why_outside": None} for d, o, line, r in db.execute(CANDIDATES, args).fetchall()]
    counted = {(w["order_id"], w["line_id"]) for w in work}
    for decision, order, line, reason, parcels in db.execute(REFUSALS_WITH_A_LOSS,
                                                             args).fetchall():
        if (order, line) not in counted:
            why = ("refused for a different reason" if reason not in REASONS
                   else "the order had only one parcel" if parcels < 2
                   else "outside this search")
            work.append({"decision_id": decision, "order_id": order, "line_id": line,
                         "reason_code": reason, "why_outside": why})
    return sorted(work, key=lambda w: w["decision_id"])


def run_batch(db: Connection, batch_id: str, shop: str, stop_after: int | None = None) -> int:
    """Start or continue a batch. Returns how many decisions were replayed this time."""
    row = db.execute("SELECT work, merchant_id FROM review_batches WHERE batch_id = %s",
                     (batch_id,)).fetchone()
    if not row:
        work = work_list(db, shop)  # frozen, so a restart reviews the same list
        searched = db.execute(SEARCHED, {"shop": shop}).fetchone()[0]
        scope = {"shop": shop, "reasons": REASONS, "policy": "P-03", "parcels_at_least": 2}
        db.execute("INSERT INTO review_batches (batch_id, merchant_id, searched, scope, work) "
                   "VALUES (%s, %s, %s, %s, %s)",
                   (batch_id, shop, searched, Jsonb(scope), Jsonb(work)))
        db.commit()
        row = work, shop
    work, shop = row
    done = {r[0] for r in db.execute(
        "SELECT decision_id FROM review_results WHERE batch_id = %s", (batch_id,)).fetchall()}
    count = 0
    for item in (w for w in work if w["decision_id"] not in done):
        if count == stop_after:
            break
        run_id = f"{batch_id}-{item['decision_id']}"
        data = replay(db, shop, item) | {"run_id": run_id, "original_case": item["decision_id"]}
        # The result and its trace are saved together: both or neither.
        with db.transaction():
            db.execute(
                "INSERT INTO review_results (batch_id, decision_id, order_id, line_id, data) "
                "VALUES (%s, %s, %s, %s, %s)",
                (batch_id, item["decision_id"], item["order_id"], item["line_id"], Jsonb(data)))
            for kind, payload in (("input", item), ("output", data)):
                db.execute(
                    "INSERT INTO run_events (case_id, run_id, sequence, role, kind, payload) "
                    "SELECT %s, %s, coalesce(max(sequence), 0) + 1, %s, %s, %s "
                    "FROM run_events WHERE run_id = %s",
                    (item["decision_id"], run_id, "historical_reviewer", kind, Jsonb(payload),
                     run_id))
        db.commit()
        count += 1
    return count


def summary(db: Connection, batch_id: str) -> dict:
    """Measured counts only, with the denominator and whether the batch is finished."""
    shop, searched, work = db.execute(
        "SELECT merchant_id, searched, work FROM review_batches WHERE batch_id = %s",
        (batch_id,)).fetchone()
    rows = db.execute("SELECT decision_id, data FROM review_results WHERE batch_id = %s "
                      "ORDER BY decision_id", (batch_id,)).fetchall()
    reviewed = [d for _, d in rows if d["reviewed"]]
    groups = {g: sum(d["group"] == g for d in reviewed)
              for g in ("mistake", "correct_refusal", "unclear")}
    return {
        "data": "MADE-UP", "batch": batch_id, "shop": shop, "searched": searched,
        "to_do": len(work), "done": len(rows), "complete": len(rows) == len(work),
        "reviewed": len(reviewed), "groups": groups,
        "open_new_review": [i for i, d in rows if d["open_new_review"]],
        "needs_person": {i: d["needs_person"] for i, d in rows if d["needs_person"]},
        "outstanding_paise": sum(d["now"]["amount_paise"] for d in reviewed
                                 if d["now"]["action"] == "RECOMMEND_REVIEW"),
    }
