"""Auditor: the program writes the report. The AI's draft is kept in the trace only.

The first real run showed why: the AI's sentences passed the citation and figure checks and
still called unclear refusals wrong.
"""

import json
import re

from echocase_domain import p03
from psycopg import Connection
from pydantic import Field

from .contracts import Strict
from .diary import PostgresDiary
from .evidence import evidence
from .workflow import HandoffError

TASK = (
    "Explain this refund refusal and its re-check to a reader who has two minutes, in at most six "
    "short, plain sentences: which item was claimed, what happened to its parcel, why the "
    "original refusal was or was not right, and what a person still has to approve. Every "
    "sentence must cite the evidence IDs that support it. Use CHECK-THEN and CHECK-NOW for what "
    "the rules concluded. State only what the evidence shows, and say when something is unknown."
)


class Statement(Strict):
    text: str
    evidence_ids: list[str] = Field(min_length=1)


class Report(Strict):
    statements: list[Statement] = Field(min_length=1, max_length=6)


def amounts_in(records: dict) -> set[float]:
    """Every money figure the records contain, in paise and in rupees."""
    found = set()

    def walk(value, key=""):
        if isinstance(value, dict):
            for k, v in value.items():
                walk(v, k)
        elif isinstance(value, list):
            for v in value:
                walk(v, key)
        elif key.endswith("_paise") and value is not None:
            found.update({float(value), value / 100})

    walk(records)
    return found


def unsupported_numbers(text: str, allowed: set[float]) -> list[str]:
    plain = re.sub(r"\b\d{4}-\d{2}-\d{2}\S*|\b20\d\d\b|\b[A-Z]+(?:-[A-Za-z0-9]+)+", "", text)
    return [n for n in re.findall(r"\d[\d,]*\d(?:\.\d+)?", plain)
            if len(n) >= 3 and float(n.replace(",", "")) not in allowed]


def gaps(data: dict, case: p03.Case, records: dict) -> list[str]:
    found = []
    if data["cause"] == "unverified":
        found.append("Why the claim was refused was not recorded (cause unverified).")
    mine = {a.parcel_id for a in case.allocations if a.line_id == case.line_id}
    if not mine:
        found.append("The records do not say which parcel held the claimed item.")
    elif any(not [e for e in case.events if e.parcel_id == p] for p in mine):
        found.append("A parcel holding the claimed item has no tracking scan.")
    found.append("The record does not show which evidence the original reviewer looked at.")
    return found


REASON_WORDS = {
    "ORDER_STATUS_DELIVERED": "the order was marked delivered",
    "NOT_RECORDED": "of a reason nobody recorded",
    "OUTSIDE_CLAIM_WINDOW": "the claim was made too late",
}


def short_answer(data: dict, case: p03.Case, records: dict, product: str) -> list[tuple]:
    """The plain words, written by the program from the rule results: (sentence, evidence)."""
    then, now, when = data["then"], data["now"], case.decided_at
    mine = {a.parcel_id for a in case.allocations if a.line_id == case.line_id}
    reason = data["original"]["reason_code"]
    lines = [(f"The claim was for the {product}. It was refused on {when:%d %B %Y} because "
              f"{REASON_WORDS.get(reason, reason)}.", ["ORDER-STATUS"])]

    early = [e for e in case.events if e.received_at < when and e.parcel_id in mine]
    statuses = {e.status for e in early}
    if not mine:
        early = [e for e in case.events if e.status == "lost" and e.received_at < when]
        state = (f"The records do not say which parcel held the {product}."
                 + (" A parcel on this order was reported lost." if early else ""))
    elif {"lost", "delivered"} <= statuses:
        state = f"At the time, carrier records disagreed about the {product}'s parcel."
    elif "lost" in statuses:
        state = f"At the time, the {product}'s parcel had been reported lost."
    elif "delivered" in statuses:
        state = f"At the time, the {product}'s parcel showed as delivered."
    elif statuses:
        state = f"At the time, the {product}'s parcel only showed as in transit."
    else:
        state = f"At the time, the {product}'s parcel had no tracking scan."
    lines.append((state, [e.source_event_id for e in early] or ["PARCELS"]))

    later = [e for e in case.events
             if e.status == "lost" and e.parcel_id in mine and e.received_at >= when]
    if later:
        lines.append((f"The {product}'s parcel was reported lost after the refusal.",
                      [e.source_event_id for e in later]))
    refunded = [r for r in case.refunds
                if r.line_id == case.line_id and r.status == "settled" and r.recorded_at < when]
    if refunded:
        total = sum(r.amount_paise for r in refunded)
        lines.append((f"{p03.rupees(total)} had already been refunded for it.",
                      [r.idempotency_key for r in refunded]))

    if data["group"] is None:
        verdict = f"This review does not judge the refusal. {data['needs_person']}"
    elif data["cause"] == "unverified":
        verdict = ("It is not proven that the refusal repeated this mistake, because nobody "
                   "recorded why it was made.")
    elif data["group"] == "mistake":
        verdict = ("The refusal was a mistake: with what was known then, the claim should have "
                   "gone to a person for a refund review.")
    elif then["action"] == p03.Action.BLOCK_DUPLICATE:
        verdict = "The refusal was right: the item had already been refunded in full."
    elif data["group"] == "correct_refusal":
        verdict = "The refusal was right: the item showed as delivered, with nothing against it."
    else:
        verdict = f"It is not proven that the refusal was wrong. {then['explanation']}"
    lines.append((verdict, ["CHECK-THEN"]))

    if now["action"] == p03.Action.RECOMMEND_REVIEW:
        todo = (f"A person still has to approve or reject a refund of "
                f"{p03.rupees(now['amount_paise'])}. No money has moved.")
    elif data["needs_person"] or data["open_new_review"]:
        todo = "A person still has to check this case. Nothing is paid automatically."
    else:
        todo = "Nothing is waiting for approval."
    lines.append((todo, ["CHECK-NOW"]))
    return lines


def audit_case(db: Connection, batch_id: str, decision_id: str, model,
               meko_trace: str | None = None, lesson: str | None = None,
               diary=None) -> str:
    from db.load_case import load_case

    data, shop = db.execute(
        "SELECT r.data, b.merchant_id FROM review_results r JOIN review_batches b "
        "USING (batch_id) WHERE r.batch_id = %s AND r.decision_id = %s",
        (batch_id, decision_id)).fetchone()
    case = load_case(db, shop, decision_id)
    product = db.execute(
        "SELECT i.product FROM decisions d JOIN order_items i USING (merchant_id, order_id, "
        "line_id) WHERE d.merchant_id = %s AND d.decision_id = %s",
        (shop, decision_id)).fetchone()[0]
    records = evidence(case)
    records["CHECK-THEN"], records["CHECK-NOW"] = data["then"], data["now"]
    allowed = amounts_in(records)
    run_id, diary = data["run_id"], diary or PostgresDiary(db)
    prompt = (f"{TASK}\n\nGroup: {data['group']}. Note: {data['needs_person']}\n"
              f"<evidence>\n{json.dumps(records, indent=1)}\n</evidence>")
    diary.add(decision_id, run_id, "auditor", "input", {"prompt": prompt})
    repair, used_in, used_out = "", 0, 0
    for attempt in (1, 2):
        text, usage = model.generate("auditor", prompt + repair, Report)
        used_in += usage["in"] or 0
        used_out += usage["out"] or 0
        diary.add(decision_id, run_id, "auditor", "model_call",
                  {"attempt": attempt, "model": model.name, "usage": usage, "reply": text})
        try:
            report = Report.model_validate_json(text)
            for statement in report.statements:
                if unknown := sorted(set(statement.evidence_ids) - set(records)):
                    raise ValueError(f"Unknown evidence IDs: {unknown}")
                if numbers := unsupported_numbers(statement.text, allowed):
                    raise ValueError(f"Figures that are not in the evidence: {numbers}")
            break
        except ValueError as error:
            diary.add(decision_id, run_id, "auditor", "invalid", {"error": str(error)})
            if attempt == 2:
                raise HandoffError(f"auditor: {error}") from error
            repair = f"\nYour last reply was refused: {error}\nReturn a corrected report."
    markdown = render(data, case, records, short_answer(data, case, records, product), run_id,
                      model.name, used_in, used_out, meko_trace, lesson)
    diary.add(decision_id, run_id, "auditor", "output",
              {"statements": [s.model_dump() for s in report.statements]})
    return markdown


def render(data, case, records, words, run_id, model, used_in, used_out, meko_trace,
           lesson) -> str:
    original, then, now = data["original"], data["then"], data["now"]
    cited = sorted({i for _, ids in words for i in ids if i in records})
    note = data["needs_person"] or "None."
    lines = [
        f"# Audit report: {data['original_case']} (MADE-UP DATA)", "",
        "## In plain words", "",
        *[f"- {text} [{', '.join(ids)}]" for text, ids in words], "",
        "## Result", "",
        f"- Original: {original['outcome']}, reason {original['reason_code']}, "
        f"{original['decided_at']}",
        f"- Re-check with what was known then: {then['action']} (rule {then['rule']})",
        f"- Re-check with today's records: {now['action']} (rule {now['rule']}), "
        f"{p03.rupees(now['amount_paise'])}",
        f"- Group: {data['group'] or 'not counted'}; cause {data['cause']}",
        f"- Open a new review: {'yes' if data['open_new_review'] else 'no'}",
        f"- Note: {note}",
        "- Reviewer action: Not yet. No money has moved and none moves automatically.", "",
        "## Gaps", "", *[f"- {g}" for g in gaps(data, case, records)], "",
        "## Evidence cited", "",
        *[f"- `{i}`: `{json.dumps(records[i], ensure_ascii=False)}`" for i in cited], "",
        "## How this was produced", "",
        f"- Case {data['original_case']}, run {run_id}",
        f"- Policy P-03 version {then['policy_version']}; lesson: {lesson or 'none used'}",
        "- Words and decisions written by the program from the P-03 rule results",
        f"- Model {model} drafted an explanation; it is in the trace and is not used here",
        f"- Tokens in/out: {used_in}/{used_out}",
        f"- Meko trace: {meko_trace or 'not recorded'}",
    ]
    return "\n".join(lines) + "\n"
