"""Challenger: change one fact at a time. No AI; expected answers come from the document."""

import re
from dataclasses import replace
from datetime import timedelta

from echocase_domain import p03

from .contracts import Exclusion, LessonDraft

REQUIRED = {  # section 08, lesson L-07
    Exclusion.OPEN_REPLACEMENT, Exclusion.CONFLICTING_EVIDENCE, Exclusion.PREVIOUS_SETTLEMENT,
}
PERSONAL = re.compile(r"\b(?:[OCDERS]|FAKE-REF)-\d+|₹|\bpriya\b|\d{3,}", re.IGNORECASE)


def variants(case: p03.Case) -> list[tuple[str, p03.Case, p03.Action]]:
    mine = {a.parcel_id for a in case.allocations if a.line_id == case.line_id}
    price = next(i.allocated_paid_paise for i in case.items if i.line_id == case.line_id)
    before = case.decided_at - timedelta(days=1)
    others = tuple(e for e in case.events if e.parcel_id not in mine)

    def scans(*statuses: str) -> tuple[p03.CarrierEvent, ...]:
        return tuple(p03.CarrierEvent(f"V-{p}-{s}", p, s, before, before)
                     for p in sorted(mine) for s in statuses)

    def refund(status: str) -> p03.Refund:
        return p03.Refund("V-REFUND", case.line_id, 1, status, price, before)

    sibling_lost = tuple(
        replace(e, status="lost", source_event_id=f"V-{e.parcel_id}-lost") for e in others)
    open_replacement = p03.Replacement("V-REPLACEMENT", case.line_id, "open", before)
    action = p03.Action
    return [
        ("original", case, action.RECOMMEND_REVIEW),
        ("already_refunded", replace(case, refunds=(refund("settled"),)), action.BLOCK_DUPLICATE),
        ("refund_pending", replace(case, refunds=(refund("pending"),)),
         action.HOLD_RECONCILIATION),
        ("replacement_open", replace(case, replacements=(open_replacement,)),
         action.HOLD_RECONCILIATION),
        ("in_transit_only", replace(case, events=others + scans("in_transit")),
         action.REQUEST_EVIDENCE),
        ("delivered_sibling_lost", replace(case, events=sibling_lost + scans("delivered")),
         action.UPHOLD_DENIAL),
        ("carrier_conflict", replace(case, events=others + scans("delivered", "lost")),
         action.REQUEST_EVIDENCE),
    ]


def lesson_applies(case: p03.Case, result: p03.Result, draft: LessonDraft) -> bool:
    statuses = {r.status for r in case.refunds if r.line_id == case.line_id}
    present = {
        Exclusion.PREVIOUS_SETTLEMENT: "settled" in statuses,
        Exclusion.PENDING_REFUND: "pending" in statuses,
        Exclusion.OPEN_REPLACEMENT: any(
            r.line_id == case.line_id and r.status == "open" for r in case.replacements),
        Exclusion.CONFLICTING_EVIDENCE: result.conflict,
    }
    if draft.requires_multiple_parcels and len({a.parcel_id for a in case.allocations}) < 2:
        return False
    return not any(present[e] for e in draft.exclusions)


def run_challenges(case: p03.Case, draft: LessonDraft | None = None) -> list[dict]:
    rows = []
    for name, changed, expected in variants(case):
        result = p03.evaluate_now(changed)
        rows.append({
            "variant": name, "expected": str(expected), "observed": str(result.action),
            "lesson_applies": lesson_applies(changed, result, draft) if draft else None,
        })
    return rows


def check_draft(draft: LessonDraft, rows: list[dict]) -> list[str]:
    """Reasons the draft must be revised. An empty list means it passed."""
    problems = [f"Missing exclusion: {e}" for e in sorted(REQUIRED - set(draft.exclusions))]
    if draft.applies_to_policy != "P-03":
        problems.append("Must apply to policy P-03 only")
    if not draft.requires_multiple_parcels:
        problems.append("Must be limited to orders with several parcels")
    if PERSONAL.search(f"{draft.title} {draft.rule}"):
        problems.append("Contains a name, record number or amount")
    for row in rows:
        if row["observed"] != row["expected"]:
            problems.append(f"Rules gave an unexpected answer for {row['variant']}")
    applies = {row["variant"]: row["lesson_applies"] for row in rows}
    if not applies["original"]:
        problems.append("Does not apply to the case it came from")
    for name in ("already_refunded", "replacement_open", "carrier_conflict"):
        if applies[name]:
            problems.append(f"Too broad: also applies to {name}")
    return problems
