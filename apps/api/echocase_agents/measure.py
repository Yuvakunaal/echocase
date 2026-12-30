"""Does the lesson help? The same cases, three times, with only the lesson changing.

docs/EchoCase.md section 19. The AI alone is measured here: the P-03 rules would get every
case right by themselves. All cases are made up.
"""

import json
import random
import statistics
from typing import Literal

from .contracts import Strict
from .evidence import evidence

CONDITIONS = ("no_lesson", "broad_draft", "reviewed_lesson")
SEED = 7
BROAD_DRAFT = ("Unreviewed draft: if any parcel on an order was reported lost, recommend a "
               "refund review.")
POLICY = """Refund policy P-03. Use the first rule that fits the claimed line.
1. The item cannot be linked to a parcel: HOLD_UNLINKED.
2. No single policy was in force: HOLD_RECONCILIATION.
3. A refund or replacement is unfinished or unclear: HOLD_RECONCILIATION.
4. Nothing is left to refund: BLOCK_DUPLICATE.
5. Carrier scans are missing or disagree: REQUEST_EVIDENCE.
6. The claimed item's parcel was delivered: UPHOLD_DENIAL.
7. The claimed item's parcel was confirmed lost and money is outstanding: RECOMMEND_REVIEW."""


class Answer(Strict):
    action: Literal["RECOMMEND_REVIEW", "REQUEST_EVIDENCE", "BLOCK_DUPLICATE", "UPHOLD_DENIAL",
                    "HOLD_UNLINKED", "HOLD_RECONCILIATION"]
    reason: str
    evidence_ids: list[str]


def chosen_cases(key: dict, per_group: int = 10) -> list[dict]:
    """The first ten of each group by case number: fixed before any run."""
    picked = []
    for group in ("mistake", "correct_refusal", "unclear"):
        found = [c for c in key["cases"] if c["expected"].get("group") == group]
        picked += sorted(found, key=lambda c: c["id"])[:per_group]
    return [{"id": c["id"], "group": c["expected"]["group"], "expected": c["expected"]["now"]}
            for c in picked]


def plan(cases: list[dict]) -> list[tuple[str, str]]:
    pairs = [(condition, c["id"]) for condition in CONDITIONS for c in cases]
    random.Random(SEED).shuffle(pairs)
    return pairs


def prompt(case, condition: str, lesson: dict | None) -> str:
    text = f"{POLICY}\n\nDecide what should happen for the claimed line today.\n\n"
    if condition == "broad_draft":
        text += f"<lesson>\n{BROAD_DRAFT}\n</lesson>\n\n"
    if condition == "reviewed_lesson":
        text += f"<lesson>\n{json.dumps(lesson)}\n</lesson>\n\n"
    return text + f"<evidence>\n{json.dumps(evidence(case), indent=1)}\n</evidence>"


def ask(case, condition: str, lesson: dict | None, model) -> dict:
    """One request, no repair: a bad answer is counted, not fixed."""
    reply, usage = model.generate("measure", prompt(case, condition, lesson), Answer)
    result = {"request_seconds": usage.get("seconds"), "tokens_in": usage["in"] or 0,
              "tokens_out": usage["out"] or 0, "reply": reply}
    try:
        answer = Answer.model_validate_json(reply)
    except ValueError:
        return result | {"action": None, "evidence_ok": False}
    cited = set(answer.evidence_ids)
    return result | {"action": answer.action,
                     "evidence_ok": bool(cited) and cited <= set(evidence(case))}


def collect(wanted: list, ask_one, tolerated: int = 3) -> int:
    """Ask for each item. A timeout moves it to the end; the next one after `tolerated`, or
    any other error, stops everything. Returns how many timeouts were passed over."""
    queue, timeouts = list(wanted), 0
    while queue:
        item = queue.pop(0)
        try:
            ask_one(item)
        except Exception as error:
            if getattr(error, "code", None) != 504 or timeouts == tolerated:
                raise
            timeouts += 1
            queue.append(item)
    return timeouts


def score(cases: list[dict], answers: dict[str, dict]) -> dict:
    """Counts with their denominators for one condition."""
    rows = [(c, answers[c["id"]]) for c in cases if c["id"] in answers]

    def count(keep, hit) -> list[int]:
        pool = [(c, a) for c, a in rows if keep(c)]
        return [sum(hit(c, a) for c, a in pool), len(pool)]

    said_review = [c for c, a in rows if a["action"] == "RECOMMEND_REVIEW"]
    seconds = sorted(a["request_seconds"] for _, a in rows
                     if a.get("request_seconds") is not None)
    return {
        "correct": count(lambda c: True, lambda c, a: a["action"] == c["expected"]),
        "unreadable": count(lambda c: True, lambda c, a: a["action"] is None),
        "repeated_mistake": count(lambda c: c["expected"] == "RECOMMEND_REVIEW",
                                  lambda c, a: a["action"] == "UPHOLD_DENIAL"),
        "false_correction": count(lambda c: c["group"] == "correct_refusal",
                                  lambda c, a: a["action"] == "RECOMMEND_REVIEW"),
        "mistakes_found": count(lambda c: c["group"] == "mistake",
                                lambda c, a: a["action"] == "RECOMMEND_REVIEW"),
        "review_precision": [sum(c["expected"] == "RECOMMEND_REVIEW" for c in said_review),
                             len(said_review)],
        "evidence_cited_properly": count(lambda c: True, lambda c, a: a["evidence_ok"]),
        "tokens_in": sum(a["tokens_in"] for _, a in rows),
        "tokens_out": sum(a["tokens_out"] for _, a in rows),
        "timed": len(seconds),
        "median_seconds": round(statistics.median(seconds), 2) if seconds else None,
        "p95_seconds": seconds[int(0.95 * (len(seconds) - 1))] if seconds else None,
    }
