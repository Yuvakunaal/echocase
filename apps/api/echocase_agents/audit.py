"""Auditor: the program assembles the facts; the AI only writes a short explanation of them."""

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


def audit_case(db: Connection, batch_id: str, decision_id: str, model,
               meko_trace: str | None = None, lesson: str | None = None) -> str:
    from db.load_case import load_case

    data, shop = db.execute(
        "SELECT r.data, b.merchant_id FROM review_results r JOIN review_batches b "
        "USING (batch_id) WHERE r.batch_id = %s AND r.decision_id = %s",
        (batch_id, decision_id)).fetchone()
    case = load_case(db, shop, decision_id)
    records = evidence(case)
    records["CHECK-THEN"], records["CHECK-NOW"] = data["then"], data["now"]
    allowed = amounts_in(records)
    run_id, diary = data["run_id"], PostgresDiary(db)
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
    markdown = render(data, case, records, report, run_id, model.name, used_in, used_out,
                      meko_trace, lesson)
    diary.add(decision_id, run_id, "auditor", "output",
              {"statements": [s.model_dump() for s in report.statements]})
    return markdown


def render(data, case, records, report, run_id, model, used_in, used_out, meko_trace,
           lesson) -> str:
    original, then, now = data["original"], data["then"], data["now"]
    cited = sorted({i for s in report.statements for i in s.evidence_ids})
    note = data["needs_person"] or "None."
    lines = [
        f"# Audit report: {data['original_case']} (MADE-UP DATA)", "",
        "## In plain words", "",
        *[f"- {s.text} [{', '.join(s.evidence_ids)}]" for s in report.statements], "",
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
        f"- Model {model} (wording only); decisions by the P-03 rules in code",
        f"- Tokens in/out: {used_in}/{used_out}",
        f"- Meko trace: {meko_trace or 'not recorded'}",
    ]
    return "\n".join(lines) + "\n"
