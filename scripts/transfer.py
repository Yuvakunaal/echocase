"""Approve a lesson and pass it to the second account.

echocase-private-practice holds drafts and traces. Only an approved lesson goes into
echocase-shared-practice. echocase-practice is the old area the second account can still read.

prepare [run id]       put a drafted lesson in the register     (no Gemini, no Meko)
                       with no run id: keep the one already there, else use your latest
                       drafted run, else the saved example lesson
show                   print the exact text and its check code  (no Gemini, no Meko)
check                  what can the second account see?         (about 28 Meko calls)
                       needs the draft that scripts/record_to_meko.py saved to Meko
approve <check code>   record the policy owner's yes            (no Gemini, no Meko)
publish                publish the approved text                (about 9 Meko calls)
fresh                  second account uses it on two cases      (2 Meko calls, 2 Gemini)
"""

import json
import os
import subprocess
import sys
import uuid
from contextlib import contextmanager
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "packages" / "domain"), str(ROOT / "apps" / "api")]

from db.load_case import load_case  # noqa: E402
from echocase_agents import lessons  # noqa: E402
from echocase_agents.diary import PostgresDiary  # noqa: E402
from echocase_agents.fresh import apply_lessons  # noqa: E402
from echocase_agents.meko import account, records  # noqa: E402
from echocase_agents.model import GeminiModel  # noqa: E402
from echocase_agents.publish import isolation_report, publish_lesson  # noqa: E402
from echocase_agents.workflow import postgres_saver  # noqa: E402

LESSON_ID = "L-07"
EXAMPLE = ROOT / "fixtures" / "saved_lesson.json"
# Where record_to_meko.py notes which private draft the second account must not see.
DRAFT_FILE = ROOT / ".meko_draft.json"
SECRETS = ("MEKO_API_KEY", "MEKO_VIEWER_API_KEY", "GEMINI_API_KEY")


def need(name: str) -> str:
    return os.environ.get(name) or sys.exit(f"Missing in .env: {name}")


PRIVATE, OLD, SHARED = ("echocase-private-practice", "echocase-practice",
                        "echocase-shared-practice")
VARIABLES = {PRIVATE: "MEKO_PRIVATE_DATAPACK_ID", OLD: "MEKO_PRACTICE_DATAPACK_ID",
             SHARED: "MEKO_SHARED_DATAPACK_ID"}


def datapack_id(name: str) -> str:
    value = need(VARIABLES[name])
    others = [os.environ.get(v) for n, v in VARIABLES.items() if n != name]
    if value in [*others, os.environ.get("MEKO_DATAPACK_ID")]:
        sys.exit(f"{VARIABLES[name]} is the same as another datapack id. Stopping.")
    return value


@contextmanager
def signed_in(key_name: str, name: str, log: list[str], db=None):
    """Open one account on one datapack. No conversation is created."""
    guard = (lambda text: lessons.is_publishable(db, text)) if name == SHARED else None
    with account(need(key_name), datapack_id(name), "echocase-transfer", log, guard) as meko:
        meko.conversation = uuid.uuid4().hex
        yield meko


def require_datapack(meko, name: str, grant: str) -> dict:
    record = meko.datapack()
    if record.get("datapack_name") != name or record.get("grant") != grant:
        sys.exit(f"Expected {grant} access to {name}, but Meko shows: {record or 'no access'}")
    return record


def latest(db) -> lessons.Lesson:
    version = registered(db)
    return lessons.find(db, LESSON_ID, version) if version else sys.exit("Run 'prepare' first")


def from_run(db, run_id: str) -> tuple[dict, int, str]:
    out = {e["role"]: e["payload"] for e in PostgresDiary(db).read(run_id) if e["kind"] == "output"}
    step = out.get("learning_agent")  # the last one wins
    if not step or step["status"] != "drafted":
        sys.exit(f"Run {run_id} has no drafted lesson on this computer")
    return step["lesson"], out["policy_analyst"]["policy"]["policy_version"], run_id


def own_latest_run(db) -> str | None:
    row = db.execute(
        "SELECT run_id FROM run_events WHERE role = 'learning_agent' AND kind = 'output' "
        "AND payload->>'status' = 'drafted' ORDER BY created_at DESC, sequence DESC LIMIT 1"
    ).fetchone()
    return row[0] if row else None


def registered(db) -> int:
    row = db.execute("SELECT max(version) FROM lessons WHERE lesson_id = %s",
                     (LESSON_ID,)).fetchone()
    return row[0] or 0


def prepare(db, log, run_id: str | None = None) -> None:
    """A lesson already in the register is only replaced when you name a run."""
    newest = registered(db)
    if run_id or not newest:
        if run_id := run_id or own_latest_run(db):
            content, policy_version, source = from_run(db, run_id)
        else:
            saved = json.loads(EXAMPLE.read_text())
            content, policy_version = saved["content"], saved["policy_version"]
            source = saved["run_id"]
        existing = lessons.find(db, LESSON_ID, content["version"])
        text = lessons.render(LESSON_ID, content, policy_version, source)
        if existing and existing.content_hash != lessons.digest(text):
            content = {**content, "version": newest + 1}  # a saved version never changes
        lessons.save_draft(db, LESSON_ID, content, run_id=source, status="drafted",
                           policy_version=policy_version)
    show(db, log)


def save_draft_ids(reply, conversation: str, agent: str) -> None:
    made = records(reply)
    if not made:
        raise RuntimeError("Meko did not return an id for the draft note")
    DRAFT_FILE.write_text(json.dumps(
        {"memory_id": made[0]["id"], "conversation_id": conversation, "agent_id": agent}))


def saved_draft() -> tuple[str, str, str]:
    if not DRAFT_FILE.exists():
        sys.exit("There is no saved draft to look for. Run scripts/record_to_meko.py first: it "
                 "saves a draft to the private datapack and notes its ids for this check.")
    saved = json.loads(DRAFT_FILE.read_text())
    return saved["memory_id"], saved["conversation_id"], saved["agent_id"]


def show(db, log) -> None:
    lesson = latest(db)
    print(f"----- exact text -----\n{lesson.text}\n----- end -----")
    print("check code:", lesson.content_hash[:12])
    print("state:", lessons.why_unusable(db, lesson.lesson_id, lesson.version) or "approved")


def check(db, log) -> None:
    draft = saved_draft()  # before any Meko call
    _, draft_conversation, draft_agent = draft
    lesson = latest(db)
    for name in (PRIVATE, OLD, SHARED):
        with signed_in("MEKO_VIEWER_API_KEY", name, log, db) as viewer:
            record = viewer.datapack()
            print(f"\n== second account, {name}: "
                  f"{'grant ' + record['grant'] if record else 'not in its datapack list'}")
            viewer.probes = lambda: viewer.probes_for(*draft)
            for probe, outcome in isolation_report(viewer, lesson)["outcomes"].items():
                print(f"  {probe}: {outcome}")
            if name == SHARED:
                try:
                    viewer.call("conversation_get", conversation_id=draft_conversation,
                                agent_id=draft_agent, include_messages=True)
                    print("  draft conversation by ID, no datapack named: SEEN")
                except RuntimeError as error:
                    print(f"  draft conversation by ID, no datapack named: refused: {error}")
    # The same tests from the first account must find the draft, or they prove nothing.
    with signed_in("MEKO_API_KEY", OLD, log) as owner:
        print("\n== control: first account, echocase-practice")
        owner.probes = lambda: (p for p in owner.probes_for(*draft) if p[0] != "shared list")
        for probe, outcome in isolation_report(owner, lesson)["outcomes"].items():
            print(f"  {probe}: {outcome}")
    with signed_in("MEKO_API_KEY", SHARED, log, db) as owner:
        record = require_datapack(owner, SHARED, "owner")
        print(f"\nshared datapack: {record['datapack_name']}, owner "
              f"{record.get('datapack_owner_email_id')}")


def approve(db, log, code: str) -> None:
    lesson = latest(db)
    if code != lesson.content_hash[:12]:
        sys.exit("That check code does not match the current text")
    lessons.decide(db, lesson.lesson_id, lesson.version, lesson.content_hash,
                   "project owner", "policy_owner", True)
    print("approved", lesson.lesson_id, "v", lesson.version)


def publish(db, log) -> None:
    lesson = latest(db)
    if reason := lessons.why_unusable(db, lesson.lesson_id, lesson.version):
        sys.exit(f"Cannot publish: {reason}")
    with signed_in("MEKO_API_KEY", SHARED, log, db) as owner, \
            signed_in("MEKO_VIEWER_API_KEY", SHARED, log, db) as viewer, \
            postgres_saver(need("DATABASE_URL")) as saver:
        require_datapack(owner, SHARED, "owner")
        require_datapack(viewer, SHARED, "viewer")
        result = publish_lesson(db, lesson.lesson_id, lesson.version, owner, viewer, saver)
    print("PUBLISHED AND VERIFIED" if result == "verified"
          else "Approved, publication pending (run 'publish' again later)")


def fresh(db, log) -> None:
    model = GeminiModel(need("GEMINI_API_KEY"), limit=2)
    with signed_in("MEKO_VIEWER_API_KEY", SHARED, log, db) as viewer:
        require_datapack(viewer, SHARED, "viewer")
        texts = viewer.shared_texts()
    for decision, order in (("D-104", "O-104"), ("D-105", "O-105")):
        result = apply_lessons(db, load_case(db, "m-demo", decision), texts, model,
                               run_id=f"fresh-{order}-{os.urandom(3).hex()}")
        print(order, result)
    print("Gemini requests used:", model.requests)


def leaves(error: BaseException) -> list[BaseException]:
    if isinstance(error, BaseExceptionGroup):
        return [leaf for child in error.exceptions for leaf in leaves(child)]
    return [error]


def create_tables() -> None:
    folders = (ROOT, ROOT / "packages" / "domain", ROOT / "apps" / "api")
    env = os.environ | {"PYTHONPATH": os.pathsep.join(str(f) for f in folders)}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env,
                   check=True, capture_output=True)


def main() -> None:
    load_dotenv(ROOT / ".env")
    commands = {"prepare": prepare, "show": show, "check": check, "approve": approve,
                "publish": publish, "fresh": fresh}
    args = sys.argv[1:]
    allowed = {"approve": (2,), "prepare": (1, 2)}
    if not args or args[0] not in commands or len(args) not in allowed.get(args[0], (1,)):
        sys.exit(__doc__)
    log: list[str] = []
    try:
        need("DATABASE_URL")
        if args[0] == "prepare":
            create_tables()  # so a fresh clone works
        with psycopg.connect(need("DATABASE_URL")) as db:
            commands[args[0]](db, log, *args[1:])
    except Exception as error:
        message = "; ".join(f"{type(e).__name__}: {e}" for e in leaves(error))
        for name in SECRETS:
            if value := os.environ.get(name):
                message = message.replace(value, f"<{name}>")
        sys.exit("FAILED, not retrying: " + message)
    finally:
        print(f"Meko calls: {len(log)} {log}" if log else "Meko calls: 0")


if __name__ == "__main__":
    main()
