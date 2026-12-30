"""A fresh agent: gets only the case records and the shared lesson text."""

import json
from types import SimpleNamespace

from echocase_domain import p03
from psycopg import Connection

from . import lessons
from .challenge import lesson_applies
from .contracts import Exclusion, Strict
from .diary import PostgresDiary
from .evidence import evidence

TASK = (
    "A reviewed lesson was retrieved from shared memory. Say whether it applies to the claimed "
    "line in this case, taking its exclusions into account, and cite evidence."
)


class Advice(Strict):
    lesson_applies: bool
    reason: str
    evidence_ids: list[str]


def trusted_lesson(db: Connection, texts: list[str]) -> tuple[dict | None, list[str]]:
    """Accept only text identical to an approved, current version."""
    ignored = []
    for text in texts:
        if not text.strip().startswith(lessons.HEADER):
            continue
        parsed = lessons.parse(text)
        if not parsed:
            ignored.append("unreadable lesson text")
            continue
        known = lessons.find(db, parsed["lesson_id"], parsed["version"])
        name = f"{parsed['lesson_id']} v{parsed['version']}"
        if not known or known.content_hash != lessons.digest(text):
            ignored.append(f"{name}: text is not what was approved")
        elif reason := lessons.why_unusable(db, parsed["lesson_id"], parsed["version"]):
            ignored.append(f"{name}: {reason}")
        else:
            return parsed, ignored
    return None, ignored


def apply_lessons(db: Connection, case: p03.Case, texts: list[str], model, *,
                  run_id: str) -> dict:
    """The rules decide. The AI's view of the lesson is recorded beside them."""
    truth = p03.evaluate_now(case)
    lesson, ignored = trusted_lesson(db, texts)
    result = {
        "action": str(truth.action), "amount_paise": truth.amount_paise, "rule": truth.rule,
        "lesson": None, "lesson_applies": False, "ai_agreed": None, "ai_reason": None,
        "ignored": ignored,
    }
    diary, case_id = PostgresDiary(db), f"case-{case.line_id}-{run_id}"
    if lesson and lesson["policy_version"] == truth.policy_version:
        limits = SimpleNamespace(
            requires_multiple_parcels=lesson["requires_multiple_parcels"],
            exclusions=[Exclusion(e) for e in lesson["exclusions"]])
        result["lesson"] = f"{lesson['lesson_id']} v{lesson['version']}"
        result["lesson_applies"] = lesson_applies(case, truth, limits)
        records = evidence(case)
        prompt = (f"{TASK}\n\n<lesson>\n{json.dumps(lesson)}\n</lesson>\n\n"
                  f"<evidence>\n{json.dumps(records, indent=1)}\n</evidence>")
        diary.add(case_id, run_id, "fresh_agent", "input", {"prompt": prompt})
        text, usage = model.generate("fresh_agent", prompt, Advice)
        diary.add(case_id, run_id, "fresh_agent", "model_call",
                  {"model": model.name, "usage": usage, "reply": text})
        try:
            advice = Advice.model_validate_json(text)
            if set(advice.evidence_ids) - set(records):
                raise ValueError("unknown evidence IDs")
            result["ai_agreed"] = advice.lesson_applies == result["lesson_applies"]
            result["ai_reason"] = advice.reason
        except ValueError as error:
            diary.add(case_id, run_id, "fresh_agent", "invalid", {"error": str(error)})
        db.execute(
            "INSERT INTO lesson_uses (lesson_id, version, run_id) VALUES (%s, %s, %s) "
            "ON CONFLICT DO NOTHING", (lesson["lesson_id"], lesson["version"], run_id))
        db.commit()
    diary.add(case_id, run_id, "fresh_agent", "output", result)
    return result
