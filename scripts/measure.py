"""Measure whether the approved lesson helps. Made-up cases only.

  uv run python scripts/measure.py plan   show the counts; calls nothing
  uv run python scripts/measure.py run    90 Gemini requests, about 3 Meko calls

Every answer is saved as it arrives. A timeout is asked again at the end; the fourth timeout in
one run, or any other error, stops it. Running it again asks only for the missing answers.
"""

import json
import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "packages" / "domain"), str(ROOT / "apps" / "api"),
                str(ROOT / "scripts")]

from db.load_case import load_case  # noqa: E402
from db.seed_history import load_history  # noqa: E402
from echocase_agents import measure  # noqa: E402
from echocase_agents.fresh import trusted_lesson  # noqa: E402
from echocase_agents.model import MODEL, GeminiModel  # noqa: E402

SAVED = ROOT / ".measurement_answers.json"
KEY = ROOT / "fixtures" / "history_answers.json"
TIMEOUTS_TOLERATED = 3  # in one run; a timed-out answer is asked for again at the end


def cases() -> list[dict]:
    return measure.chosen_cases(json.loads(KEY.read_text()))


def show() -> None:
    pairs = measure.plan(cases())
    print(f"Cases: {len(cases())} made-up (10 mistake, 10 correct refusal, 10 unclear)")
    print(f"Conditions: {', '.join(measure.CONDITIONS)}")
    print(f"Gemini requests: {len(pairs)}, model {MODEL}, at most one per case and condition")
    print("Meko calls: about 3, to read the approved lesson once as the second account")


def run(db) -> None:
    from transfer import SHARED, need, require_datapack, signed_in

    saved = json.loads(SAVED.read_text()) if SAVED.exists() else {"answers": {}, "meko_calls": 0}
    load_history(db)
    if "lesson" not in saved:
        log: list[str] = []
        with signed_in("MEKO_VIEWER_API_KEY", SHARED, log, db) as viewer:
            require_datapack(viewer, SHARED, "viewer")
            texts = viewer.shared_texts()
        lesson, ignored = trusted_lesson(db, texts)
        if not lesson:
            sys.exit(f"No approved lesson found in shared memory. Ignored: {ignored}")
        saved |= {"lesson": lesson, "meko_calls": len(log)}
        SAVED.write_text(json.dumps(saved))
    wanted = [p for p in measure.plan(cases()) if "|".join(p) not in saved["answers"]]
    model = GeminiModel(need("GEMINI_API_KEY"), limit=len(wanted) + TIMEOUTS_TOLERATED)

    def ask_one(pair) -> None:
        condition, case_id = pair
        case = load_case(db, "m-history", f"D-{case_id}")
        try:
            answer = measure.ask(case, condition, saved["lesson"], model)
        except Exception as error:
            if getattr(error, "code", None) == 504:
                saved["timeouts"] = saved.get("timeouts", 0) + 1
                SAVED.write_text(json.dumps(saved))
                print("timeout; this answer will be asked for again")
            raise
        saved["answers"][f"{condition}|{case_id}"] = answer
        SAVED.write_text(json.dumps(saved))

    try:
        measure.collect(wanted, ask_one, TIMEOUTS_TOLERATED)
    finally:
        print(f"Gemini requests used now: {model.requests}; saved: {len(saved['answers'])} of 90")
    report(saved)


def report(saved: dict) -> None:
    results = {condition: measure.score(cases(), {
        key.split("|")[1]: value for key, value in saved["answers"].items()
        if key.startswith(condition + "|")}) for condition in measure.CONDITIONS}
    data = {"data": "MADE-UP", "model": MODEL, "cases": cases(), "seed": measure.SEED,
            "meko_calls": saved["meko_calls"], "timeouts": saved.get("timeouts", 0),
            "results": results, "answers": saved["answers"]}
    (ROOT / "docs" / "measurement.json").write_text(json.dumps(data, indent=1) + "\n")

    def of(pair):
        return f"{pair[0]} of {pair[1]}"

    names = {"correct": "Correct decisions", "repeated_mistake": "Repeated the old mistake",
             "false_correction": "Right refusals wrongly reversed",
             "mistakes_found": "Mistakes found", "review_precision": "Reviews that were right",
             "evidence_cited_properly": "Cited real evidence", "unreadable": "Unreadable"}
    lines = ["# Did the lesson help? (MADE-UP DATA)", "",
             "| Measure | No lesson | Too-broad draft | Approved lesson |",
             "| --- | --- | --- | --- |"]
    lines += [f"| {label} | " + " | ".join(of(results[c][name]) for c in measure.CONDITIONS)
              + " |" for name, label in names.items()]
    for name, label in (("tokens_in", "Tokens in"), ("tokens_out", "Tokens out"),
                        ("timed", "Requests timed"),
                        ("median_seconds", "Median seconds"), ("p95_seconds", "95th percentile")):
        lines.append(f"| {label} | " + " | ".join(
            str(results[c][name]) for c in measure.CONDITIONS) + " |")
    lines += ["", f"Requests that timed out and were asked again: {saved.get('timeouts', 0)}. "
              "Only the requests timed without the pause between them count towards the seconds."]
    (ROOT / "docs" / "measurement.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main() -> None:
    load_dotenv(ROOT / ".env")
    if sys.argv[1:] == ["plan"]:
        return show()
    if sys.argv[1:] != ["run"]:
        sys.exit(__doc__)
    try:
        with psycopg.connect(os.environ["DATABASE_URL"]) as db:
            run(db)
    except Exception as error:
        message = str(error)
        for name in ("MEKO_API_KEY", "MEKO_VIEWER_API_KEY", "GEMINI_API_KEY"):
            if value := os.environ.get(name):
                message = message.replace(value, f"<{name}>")
        sys.exit(f"FAILED, not retrying: {type(error).__name__}: {message}")


if __name__ == "__main__":
    main()
