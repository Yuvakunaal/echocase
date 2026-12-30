"""Refund policy P-03 (fictional). Plain Python: no database, network or AI.

Rules are applied in the order of docs/EchoCase.md section 05. All money is whole paise.
"""

from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum


class Action(StrEnum):
    HOLD_UNLINKED = "HOLD_UNLINKED"  # rule 1
    ROUTE_POLICY_OWNER = "ROUTE_POLICY_OWNER"  # rule 2
    HOLD_RECONCILIATION = "HOLD_RECONCILIATION"  # rule 3
    BLOCK_DUPLICATE = "BLOCK_DUPLICATE"  # rule 4
    REQUEST_EVIDENCE = "REQUEST_EVIDENCE"  # rule 5
    UPHOLD_DENIAL = "UPHOLD_DENIAL"  # rule 6
    RECOMMEND_REVIEW = "RECOMMEND_REVIEW"  # rule 7


@dataclass(frozen=True)
class Item:
    line_id: str
    quantity: int
    allocated_paid_paise: int


@dataclass(frozen=True)
class Allocation:
    parcel_id: str
    line_id: str
    quantity: int | None  # None: we do not know how many units are in this parcel


@dataclass(frozen=True)
class CarrierEvent:
    source_event_id: str
    parcel_id: str
    status: str  # in_transit, delivered or lost
    occurred_at: datetime
    received_at: datetime


@dataclass(frozen=True)
class Refund:
    idempotency_key: str
    line_id: str
    units: int
    status: str  # pending, settled or failed
    amount_paise: int
    recorded_at: datetime


@dataclass(frozen=True)
class Replacement:
    idempotency_key: str
    line_id: str
    status: str  # open, closed or cancelled
    recorded_at: datetime


@dataclass(frozen=True)
class Chargeback:
    idempotency_key: str
    line_id: str
    status: str  # open or closed
    recorded_at: datetime


@dataclass(frozen=True)
class Policy:
    policy_id: str
    version: int
    region: str
    effective_from: datetime
    effective_until: datetime | None  # exclusive
    approved: bool = True


@dataclass(frozen=True)
class Case:
    """One claimed line of one order, with every record we hold about it."""

    order_id: str
    line_id: str
    claimed_units: int
    region: str
    currency: str
    order_paid_paise: int
    decided_at: datetime  # when the original decision was made
    items: tuple[Item, ...]
    allocations: tuple[Allocation, ...]
    events: tuple[CarrierEvent, ...] = ()
    refunds: tuple[Refund, ...] = ()
    replacements: tuple[Replacement, ...] = ()
    chargebacks: tuple[Chargeback, ...] = ()
    policies: tuple[Policy, ...] = ()
    order_status: str = "unknown"
    denial_reason: str = "unknown"


@dataclass(frozen=True)
class Result:
    action: Action
    rule: int
    reason: str
    explanation: str
    amount_paise: int = 0
    conflict: bool = False
    policy_version: int | None = None
    evidence_ids: tuple[str, ...] = ()


def rupees(paise: int) -> str:
    whole, part = divmod(paise, 100)
    return f"₹{whole:,}" + (f".{part:02d}" if part else "")


def evaluate_now(case: Case) -> Result:
    """What should happen today, using everything we hold."""
    return _evaluate(case)


def evaluate_at_decision(case: Case) -> Result:
    """What the rules give using only what had reached us when the case was decided."""
    then = case.decided_at
    return _evaluate(replace(
        case,
        events=tuple(e for e in case.events if e.received_at <= then),
        refunds=tuple(r for r in case.refunds if r.recorded_at <= then),
        replacements=tuple(r for r in case.replacements if r.recorded_at <= then),
        chargebacks=tuple(c for c in case.chargebacks if c.recorded_at <= then),
    ))


def _check_money(case: Case) -> None:
    if case.currency != "INR":
        raise ValueError(f"Unsupported currency: {case.currency}")
    amounts = [case.order_paid_paise]
    amounts += [i.allocated_paid_paise for i in case.items]
    amounts += [r.amount_paise for r in case.refunds]
    if any(type(amount) is not int for amount in amounts):
        raise TypeError("Money must be whole paise (int).")


def _latest(records: tuple, same) -> tuple[list, bool]:
    """Keep one record per idempotency key. Flag keys whose copies disagree."""
    kept: dict = {}
    disagree = False
    for record in sorted(records, key=lambda r: r.recorded_at):
        earlier = kept.get(record.idempotency_key)
        if earlier and earlier != record:
            disagree |= not same(earlier, record) or earlier.recorded_at == record.recorded_at
        kept[record.idempotency_key] = record
    return list(kept.values()), disagree


def _events(events: tuple[CarrierEvent, ...]) -> tuple[list[CarrierEvent], set[str]]:
    """Keep one event per source ID (first received). Also return parcels whose copies disagree."""
    kept: dict[str, CarrierEvent] = {}
    disputed: set[str] = set()
    for event in sorted(events, key=lambda e: e.received_at):
        first = kept.setdefault(event.source_event_id, event)
        if (first.parcel_id, first.status) != (event.parcel_id, event.status):
            disputed |= {first.parcel_id, event.parcel_id}
    return list(kept.values()), disputed


def _evaluate(case: Case) -> Result:
    _check_money(case)

    # Rule 1: the order line and its parcels must be linked uniquely.
    lines = [i for i in case.items if i.line_id == case.line_id]
    parts = [a for a in case.allocations if a.line_id == case.line_id]
    unlinked = Action.HOLD_UNLINKED
    if len(lines) != 1 or not parts or len({a.parcel_id for a in parts}) != len(parts):
        return Result(unlinked, 1, "NOT_LINKED",
                      "The claimed item cannot be tied to exactly one order line and its parcels.")
    item = lines[0]
    if any(a.quantity is None for a in parts) or sum(a.quantity for a in parts) != item.quantity:
        return Result(unlinked, 1, "ALLOCATION_MISSING",
                      "We do not know which parcel holds how many units.")
    if not 1 <= case.claimed_units <= item.quantity:
        return Result(unlinked, 1, "CLAIM_QUANTITY", "The claimed quantity does not fit the line.")

    # Rule 2: exactly one approved policy for the original decision time and region.
    matching = [
        p for p in case.policies
        if p.approved and p.region == case.region and p.effective_from <= case.decided_at
        and (p.effective_until is None or case.decided_at < p.effective_until)
    ]
    if len(matching) != 1:
        return Result(Action.ROUTE_POLICY_OWNER, 2, "NO_SINGLE_POLICY",
                      f"{len(matching)} approved policies cover the original decision; need one.")
    version = matching[0].version

    events, disputed = _events(case.events)
    refunds, refunds_disagree = _latest(
        case.refunds, lambda a, b: (a.line_id, a.amount_paise) == (b.line_id, b.amount_paise))
    replacements, replacements_disagree = _latest(
        case.replacements, lambda a, b: a.line_id == b.line_id)
    chargebacks, chargebacks_disagree = _latest(
        case.chargebacks, lambda a, b: a.line_id == b.line_id)

    mine = [r for r in refunds if r.line_id == case.line_id and r.status != "failed"]
    settled = [r for r in refunds if r.status == "settled"]
    settled_line = sum(r.amount_paise for r in settled if r.line_id == case.line_id)
    settled_order = sum(r.amount_paise for r in settled)
    refund_ids = tuple(r.idempotency_key for r in mine)

    # What the carrier says about each parcel that holds the claimed line.
    units = {"lost": 0, "delivered": 0, "unknown": 0}
    used: list[str] = []
    conflict = False
    for part in parts:
        seen = [e for e in events if e.parcel_id == part.parcel_id]
        used += [e.source_event_id for e in seen]
        statuses = {e.status for e in seen}
        if part.parcel_id in disputed or {"lost", "delivered"} <= statuses:
            conflict = True
        key = next((s for s in ("lost", "delivered") if s in statuses), "unknown")
        units[key] += part.quantity

    def result(action: Action, rule: int, reason: str, explanation: str,
               amount: int = 0, ids: tuple[str, ...] = ()) -> Result:
        return Result(action, rule, reason, explanation, amount, conflict, version,
                      ids + (f"{matching[0].policy_id}@{version}",))

    def hold(reason: str, explanation: str, ids: tuple[str, ...] = ()) -> Result:
        return result(Action.HOLD_RECONCILIATION, 3, reason, explanation, ids=ids)

    # Rule 3: anything unsettled or inconsistent in the money records.
    over_line = any(
        sum(r.amount_paise for r in settled if r.line_id == i.line_id) > i.allocated_paid_paise
        for i in case.items)
    if over_line or settled_order > case.order_paid_paise:
        return hold("NEGATIVE_BALANCE", "More was refunded than was paid.", refund_ids)
    if refunds_disagree or replacements_disagree or chargebacks_disagree:
        return hold("RECORDS_DISAGREE", "Copies of the same record do not match.", refund_ids)
    pending = tuple(r.idempotency_key for r in mine if r.status == "pending")
    if pending:
        return hold("REFUND_PENDING", "A refund for this item is still processing.", pending)
    open_ids = tuple(
        r.idempotency_key for r in [*replacements, *chargebacks]
        if r.line_id == case.line_id and r.status == "open")
    if open_ids:
        return hold("REPLACEMENT_OR_CHARGEBACK_OPEN",
                    "A replacement or chargeback for this item is open.", open_ids)

    remaining = min(item.allocated_paid_paise - settled_line,
                    case.order_paid_paise - settled_order)
    whole_line_lost = units["lost"] == case.claimed_units == item.quantity
    if remaining > 0 and settled_line and item.quantity > 1 and not whole_line_lost:
        return hold("SPLIT_LINE_WITH_REFUND",
                    "An earlier refund does not say which unit it was for.", refund_ids)

    # Rule 4: nothing left to refund.
    if remaining <= 0:
        return result(Action.BLOCK_DUPLICATE, 4, "ALREADY_REFUNDED",
                      f"{rupees(settled_line)} was already refunded for this item.",
                      ids=refund_ids)

    # Rules 5 to 7: what happened to the claimed units.
    ids = tuple(used)
    if conflict:
        return result(Action.REQUEST_EVIDENCE, 5, "CARRIER_CONFLICT",
                      "Carrier records disagree. A person must look.", ids=ids)
    if units["lost"]:
        lost = min(units["lost"], case.claimed_units)
        share = item.allocated_paid_paise * lost // item.quantity
        amount = min(share - settled_line, remaining)
        if amount > 0:
            return result(Action.RECOMMEND_REVIEW, 7, "CARRIER_CONFIRMED_LOSS",
                          f"The carrier confirmed the claimed item lost. {rupees(amount)} is "
                          "outstanding, for a person to review.", amount, ids + refund_ids)
    if units["unknown"]:
        return result(Action.REQUEST_EVIDENCE, 5, "NO_FINAL_SCAN",
                      "The claimed parcel has no delivered or lost scan.", ids=ids)
    return result(Action.UPHOLD_DENIAL, 6, "CLAIMED_ITEM_DELIVERED",
                  "The claimed item's parcel was delivered and nothing contradicts it.", ids=ids)
