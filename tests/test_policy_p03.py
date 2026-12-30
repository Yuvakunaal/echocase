"""Policy P-03, tested from docs/EchoCase.md (sections 05, 09, 20 and 24).

Expected values come from the document, plus three answers the owner gave on
30 December 2026 where it was unclear (marked OWNER). No database, no AI.
"""

from dataclasses import replace
from datetime import datetime

import pytest
from echocase_domain.p03 import (
    Action,
    Allocation,
    CarrierEvent,
    Case,
    Chargeback,
    Item,
    Policy,
    Refund,
    Replacement,
    evaluate_at_decision,
    evaluate_now,
)
from hypothesis import given
from hypothesis import strategies as st


def at(day: int, hour: int = 0) -> datetime:
    return datetime.fromisoformat(f"2026-11-{day:02d}T{hour:02d}:00:00+00:00")


P03_V1 = Policy("P-03", 1, "IN", datetime.fromisoformat("2026-01-01T00:00:00+05:30"), None)


def event(parcel: str, status: str, day: int = 6, received: int | None = None) -> CarrierEvent:
    return CarrierEvent(f"E-{parcel}-{status}", parcel, status, at(day), at(received or day, 1))


def refund(amount: int, status: str = "settled", key: str = "R-1", line: str = "L2") -> Refund:
    return Refund(key, line, 1, status, amount, at(7))


def priya(**changes) -> Case:
    """Headphones S-1 delivered, keyboard S-2 confirmed lost, denied on 8 November."""
    case = Case(
        order_id="O-104",
        line_id="L2",
        claimed_units=1,
        region="IN",
        currency="INR",
        order_paid_paise=1_299_800,
        decided_at=at(8),
        items=(Item("L1", 1, 499_900), Item("L2", 1, 799_900)),
        allocations=(Allocation("S-1", "L1", 1), Allocation("S-2", "L2", 1)),
        events=(event("S-1", "delivered", 5), event("S-2", "lost")),
        policies=(P03_V1,),
        order_status="delivered",
        denial_reason="ORDER_STATUS_DELIVERED",
    )
    return replace(case, **changes)


def check(result, action: Action, amount: int, rule: int):
    assert (result.action, result.amount_paise, result.rule) == (action, amount, rule)


# --- The minimum decision suite, section 20 ---


def test_t01_lost_keyboard_is_recommended_for_review():
    result = evaluate_now(priya())
    check(result, Action.RECOMMEND_REVIEW, 799_900, 7)
    assert "E-S-2-lost" in result.evidence_ids
    assert "E-S-1-delivered" not in result.evidence_ids  # a sibling parcel proves nothing


def test_t02_part_already_refunded():
    check(evaluate_now(priya(refunds=(refund(200_000),))), Action.RECOMMEND_REVIEW, 599_900, 7)


def test_t03_full_refund_blocks_duplicate():
    result = evaluate_now(priya(refunds=(refund(799_900),)))
    check(result, Action.BLOCK_DUPLICATE, 0, 4)
    assert "R-1" in result.evidence_ids  # the previous settlement is shown


def test_t04_processing_refund_holds():
    case = priya(refunds=(refund(799_900, "pending"),))
    check(evaluate_now(case), Action.HOLD_RECONCILIATION, 0, 3)


def test_t05_in_transit_only_requests_evidence():
    case = priya(events=(event("S-1", "delivered", 5), event("S-2", "in_transit")))
    check(evaluate_now(case), Action.REQUEST_EVIDENCE, 0, 5)


def test_t06_delivered_claimed_parcel_upholds_even_if_sibling_lost():
    case = priya(events=(event("S-1", "lost"), event("S-2", "delivered")))
    result = evaluate_now(case)
    check(result, Action.UPHOLD_DENIAL, 0, 6)
    assert result.evidence_ids.count("E-S-2-delivered") == 1
    assert "E-S-1-lost" not in result.evidence_ids


def test_t07_two_sources_disagree():
    # OWNER: "request evidence" and also flag it as a conflict.
    case = priya(events=(event("S-2", "delivered"), event("S-2", "lost")))
    result = evaluate_now(case)
    check(result, Action.REQUEST_EVIDENCE, 0, 5)
    assert result.conflict
    assert {"E-S-2-delivered", "E-S-2-lost"} <= set(result.evidence_ids)


def test_t08_loss_confirmed_after_the_denial():
    late = event("S-2", "lost", 10)
    case = priya(events=(event("S-2", "in_transit"), late))
    before = evaluate_at_decision(case)
    check(before, Action.REQUEST_EVIDENCE, 0, 5)
    assert late.source_event_id not in before.evidence_ids
    check(evaluate_now(case), Action.RECOMMEND_REVIEW, 799_900, 7)


def test_t08_event_that_happened_before_but_arrived_after_was_not_known():
    case = priya(events=(event("S-2", "lost", day=6, received=10),))
    check(evaluate_at_decision(case), Action.REQUEST_EVIDENCE, 0, 5)


def test_t09_open_replacement_holds():
    case = priya(replacements=(Replacement("P-1", "L2", "open", at(7)),))
    check(evaluate_now(case), Action.HOLD_RECONCILIATION, 0, 3)


def test_t10_two_parcels_without_unit_allocation():
    case = priya(
        allocations=(Allocation("S-2", "L2", None), Allocation("S-3", "L2", None)),
    )
    result = evaluate_now(case)
    check(result, Action.HOLD_UNLINKED, 0, 1)
    assert result.reason == "ALLOCATION_MISSING"


def test_t11_replay_uses_the_policy_in_force_at_the_original_decision():
    old = replace(P03_V1, effective_until=at(20))
    new = Policy("P-03", 2, "IN", at(20), None)
    result = evaluate_now(priya(policies=(old, new)))
    assert result.policy_version == 1
    check(result, Action.RECOMMEND_REVIEW, 799_900, 7)


# --- Rules 1 and 2, amounts and edge cases, sections 05 and 24 ---


@pytest.mark.parametrize("changes", [
    {"line_id": "L9"},
    {"allocations": (Allocation("S-1", "L1", 1),)},
    {"items": (Item("L2", 1, 799_900), Item("L2", 1, 799_900))},
])
def test_rule1_unlinked_item_holds(changes):
    check(evaluate_now(priya(**changes)), Action.HOLD_UNLINKED, 0, 1)


@pytest.mark.parametrize("policies", [
    (),
    (P03_V1, Policy("P-03", 2, "IN", at(1), None)),
    (replace(P03_V1, approved=False),),
    (replace(P03_V1, region="EU"),),
    (replace(P03_V1, effective_until=at(8)),),  # the end is exclusive
])
def test_rule2_no_single_approved_policy(policies):
    check(evaluate_now(priya(policies=policies)), Action.ROUTE_POLICY_OWNER, 0, 2)


def test_earlier_rules_win():
    # A pending refund holds even when the parcel is only in transit.
    case = priya(events=(event("S-2", "in_transit"),), refunds=(refund(1, "pending"),))
    check(evaluate_now(case), Action.HOLD_RECONCILIATION, 0, 3)


@pytest.mark.parametrize("refunds", [
    (refund(900_000),),  # more than the item cost
    (refund(1_300_000, line="L1"),),  # more than the whole order cost
])
def test_negative_balance_goes_to_reconciliation(refunds):
    check(evaluate_now(priya(refunds=refunds)), Action.HOLD_RECONCILIATION, 0, 3)


def test_recommendation_is_capped_at_the_remaining_order_payment():
    case = priya(order_paid_paise=1_000_000, refunds=(refund(499_900, line="L1"),))
    check(evaluate_now(case), Action.RECOMMEND_REVIEW, 500_100, 7)


def test_failed_refund_and_other_items_refund_are_not_subtracted():
    case = priya(refunds=(refund(799_900, "failed"), refund(100_000, key="R-2", line="L1")))
    check(evaluate_now(case), Action.RECOMMEND_REVIEW, 799_900, 7)


def test_retried_records_count_once():
    once = refund(200_000)
    case = priya(refunds=(once, once), events=(event("S-2", "lost"), event("S-2", "lost")))
    check(evaluate_now(case), Action.RECOMMEND_REVIEW, 599_900, 7)


def test_other_currency_is_rejected():
    with pytest.raises(ValueError):
        evaluate_now(priya(currency="USD"))


def test_money_must_be_whole_paise():
    with pytest.raises(TypeError):
        evaluate_now(priya(order_paid_paise=1299800.0))


# --- Split units ---


def two_keyboards(**changes) -> Case:
    base = dict(
        items=(Item("L2", 2, 200_000),),
        order_paid_paise=200_000,
        allocations=(Allocation("S-2", "L2", 1), Allocation("S-3", "L2", 1)),
        events=(event("S-2", "lost"), event("S-3", "delivered")),
    )
    return priya(**{**base, **changes})


def test_owner_one_of_two_lost_recommends_one():
    # OWNER: recommend the lost one, never more than the number lost or claimed.
    check(evaluate_now(two_keyboards()), Action.RECOMMEND_REVIEW, 100_000, 7)
    check(evaluate_now(two_keyboards(claimed_units=2)), Action.RECOMMEND_REVIEW, 100_000, 7)


def test_owner_old_refund_on_a_split_line_is_held():
    # OWNER: a person checks which unit the earlier refund was for.
    case = two_keyboards(refunds=(refund(100_000),))
    check(evaluate_now(case), Action.HOLD_RECONCILIATION, 0, 3)


# --- Release gates, section 20: bounded amounts and no duplicates ---


@given(
    paid=st.integers(0, 10**8),
    settled=st.integers(1, 10**8),
    status=st.sampled_from(["settled", "pending", "failed"]),
)
def test_amount_is_bounded_and_retries_change_nothing(paid, settled, status):
    record = refund(settled, status)
    case = priya(items=(Item("L2", 1, paid),), order_paid_paise=paid, refunds=(record,),
                 allocations=(Allocation("S-2", "L2", 1),))
    result = evaluate_now(case)
    subtracted = settled if status == "settled" else 0
    assert 0 <= result.amount_paise <= max(paid - subtracted, 0)
    assert evaluate_now(replace(case, refunds=(record,) * 3)) == result


def test_rule3_overlapping_chargeback_holds():
    case = priya(chargebacks=(Chargeback("CB-1", "L2", "open", at(7)),))
    check(evaluate_now(case), Action.HOLD_RECONCILIATION, 0, 3)


def test_owner_old_refund_is_held_when_only_part_of_the_line_is_claimed():
    # Both units lost, one refunded, one claimed: we cannot tell if it is the refunded one.
    case = two_keyboards(
        events=(event("S-2", "lost"), event("S-3", "lost")), refunds=(refund(100_000),)
    )
    check(evaluate_now(case), Action.HOLD_RECONCILIATION, 0, 3)
    # Claiming both is clear: one unit is still owed.
    check(evaluate_now(replace(case, claimed_units=2)), Action.RECOMMEND_REVIEW, 100_000, 7)
