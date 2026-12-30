"""Replay the MADE-UP past refusals, then write audit reports and traces.

review [stop-after]   start or continue the batch        (no Gemini, no Meko)
privacy               is the second account kept out?    (2 Meko calls)
traces                10 audit reports with traces       (10 Gemini, 15 at most; 31 Meko)
rewrite               rebuild the reports from saved runs (no Gemini, no Meko)
"""

import json
import os
import sys
import uuid
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "packages" / "domain"), str(ROOT / "apps" / "api")]

from db.seed_history import load_history  # noqa: E402
from echocase_agents import lessons  # noqa: E402
from echocase_agents.audit import audit_case  # noqa: E402
from echocase_agents.diary import MemoryDiary, PostgresDiary  # noqa: E402
from echocase_agents.meko import account, drafts_allowed  # noqa: E402
from echocase_agents.model import GeminiModel  # noqa: E402
from echocase_agents.review import run_batch, summary  # noqa: E402

BATCH, SHOP, AGENT = "history-1", "m-history", "echocase-replay"
PRIVATE = "echocase-private-practice"
TEN = ["H01", "H02", "H03", "H14", "H16", "H25", "H28", "H32", "H34", "H37"]
REPORTS, TRACES = ROOT / "docs" / "reports", ROOT / "docs" / "traces"
SECRETS = ("MEKO_API_KEY", "MEKO_VIEWER_API_KEY", "GEMINI_API_KEY")


def need(name: str) -> str:
    return os.environ.get(name) or sys.exit(f"Missing in .env: {name}")


def private_id() -> str:
    value = need("MEKO_PRIVATE_DATAPACK_ID")
    if value in (os.environ.get("MEKO_DATAPACK_ID"), os.environ.get("MEKO_SHARED_DATAPACK_ID"),
                 os.environ.get("MEKO_PRACTICE_DATAPACK_ID")):
        sys.exit("The private datapack id is the same as another one. Stopping.")
    return value


def review(db, log, stop_after=None) -> None:
    load_history(db)
    done = run_batch(db, BATCH, SHOP, int(stop_after) if stop_after else None)
    print(f"replayed this time: {done}")
    print(json.dumps(summary(db, BATCH), indent=1))


def privacy(db, log) -> None:
    """The second account must be refused, not merely find nothing."""
    with account(need("MEKO_VIEWER_API_KEY"), private_id(), AGENT, log) as viewer:
        viewer.conversation = uuid.uuid4().hex
        listed = viewer.datapack()
        try:
            viewer.shared_texts()
            answer = "IT COULD READ THE DATAPACK"
        except RuntimeError as error:
            answer = str(error)
    print("second account's datapack list has it:", bool(listed))
    print("second account trying to read it:", answer)
    if listed or "access_denied" not in answer:
        sys.exit("NOT PRIVATE. Stopping.")
    print("PRIVATE: the second account is refused")


def save_trace(db, case: str, run_id: str, conversation: str) -> None:
    rows = db.execute(
        "SELECT sequence, role, kind, payload, created_at FROM run_events WHERE run_id = %s "
        "ORDER BY sequence", (run_id,)).fetchall()
    TRACES.mkdir(parents=True, exist_ok=True)
    (TRACES / f"{case}.json").write_text(json.dumps({
        "data": "MADE-UP", "case": f"D-{case}", "run_id": run_id,
        "meko_conversation_id": conversation,
        "events": [{"sequence": s, "role": r, "kind": k, "at": at.isoformat(), "payload": p}
                   for s, r, k, p, at in rows],
    }, indent=1, ensure_ascii=False) + "\n")


def traces(db, log) -> None:
    """Cases that already have a report are skipped, so a stopped run can be continued."""
    if not summary(db, BATCH)["complete"]:
        sys.exit("Finish the review first")
    lesson = lesson_used(db)
    model = GeminiModel(need("GEMINI_API_KEY"), limit=15)
    REPORTS.mkdir(parents=True, exist_ok=True)
    pack = private_id()
    try:
        with account(need("MEKO_API_KEY"), pack, AGENT, log) as owner:
            owner.conversation = uuid.uuid4().hex
            record = owner.datapack()
            if record.get("datapack_name") != PRIVATE or record.get("grant") != "owner":
                sys.exit(f"Not the private datapack: {record.get('datapack_name')!r}")
            for case in TEN:
                if (REPORTS / f"{case}.md").exists():
                    continue
                drafts_allowed(pack, record["datapack_name"])
                made = owner.call("conversation_create", datapack_id=pack, agent_id=AGENT,
                                  title=f"MADE-UP audit {case} {BATCH}")
                conversation = made.get("conversation_id") or made["id"]
                report = audit_case(db, BATCH, f"D-{case}", model,
                                    meko_trace=f"conversation {conversation}", lesson=lesson)
                run_id = f"{BATCH}-D-{case}"
                outputs = [e for e in PostgresDiary(db).read(run_id) if e["kind"] == "output"]
                for step in outputs[-2:]:  # the re-check, then the audit
                    owner.call("conversation_add_message", conversation_id=conversation,
                               datapack_id=pack, agent_id=AGENT,
                               input=f"{run_id}: handoff from {step['role']}",
                               output=json.dumps(step["payload"], ensure_ascii=False))
                (REPORTS / f"{case}.md").write_text(report)
                save_trace(db, case, run_id, conversation)
                print("done:", case, "conversation", conversation)
    finally:
        print("Gemini requests used:", model.requests)


def rewrite(db, log) -> None:
    """Rebuild the ten reports from the saved runs. No Gemini, no Meko."""
    for case in TEN:
        trace = json.loads((TRACES / f"{case}.json").read_text())
        drafts = [e["payload"] for e in trace["events"]
                  if e["role"] == "auditor" and e["kind"] == "model_call"]
        replay = SavedDraft(drafts[-1])
        conversation = trace["meko_conversation_id"]
        report = audit_case(db, BATCH, f"D-{case}", replay,
                            meko_trace=f"conversation {conversation}", lesson=lesson_used(db),
                            diary=MemoryDiary())  # rewriting is not a new run
        (REPORTS / f"{case}.md").write_text(report)
        print("rewritten:", case)


class SavedDraft:
    def __init__(self, call: dict):
        self.name, self.call = call["model"], call

    def generate(self, role, prompt, schema):
        return self.call["reply"], self.call["usage"]


def lesson_used(db) -> str | None:
    row = db.execute("SELECT max(version) FROM lessons WHERE lesson_id = 'L-07'").fetchone()
    if row[0] and lessons.why_unusable(db, "L-07", row[0]) is None:
        return f"L-07 v{row[0]} (approved; it did not decide this result)"
    return None


def leaves(error: BaseException) -> list[BaseException]:
    if isinstance(error, BaseExceptionGroup):
        return [leaf for child in error.exceptions for leaf in leaves(child)]
    return [error]


def main() -> None:
    load_dotenv(ROOT / ".env")
    commands = {"review": review, "privacy": privacy, "traces": traces, "rewrite": rewrite}
    args = sys.argv[1:]
    if not args or args[0] not in commands or len(args) > (2 if args[0] == "review" else 1):
        sys.exit(__doc__)
    log: list[str] = []
    try:
        with psycopg.connect(need("DATABASE_URL")) as db:
            commands[args[0]](db, log, *args[1:])
    except Exception as error:
        message = "; ".join(f"{type(e).__name__}: {e}" for e in leaves(error))
        for name in SECRETS:
            if value := os.environ.get(name):
                message = message.replace(value, f"<{name}>")
        sys.exit("FAILED, not retrying: " + message)
    finally:
        print(f"Meko calls: {len(log)}")


if __name__ == "__main__":
    main()
