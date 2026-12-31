"""Write traces of the investigation and the second account's agent from saved records.

  uv run python scripts/export_traces.py [investigation run id]

Reads only this computer's database: no Gemini, no Meko. With no run id it takes the latest run
that drafted a lesson. Addresses, keys, Meko ids and file paths are removed.
"""

import json
import os
import re
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
TRACES = ROOT / "docs" / "traces"
PRIVATE_TEXT = re.compile(
    r"[\w.+-]+@[\w-]+\.[a-zA-Z]{2,}"  # email addresses
    r"|\b[0-9a-f]{32}\b|\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b"
    r"|AIza[\w-]{30,}|\bmk_[\w-]{10,}|postgres(?:ql)?://[^\s\"]+|/Users/[^\s\"]+")
USED = {"challenger": "rules only",
        "fresh_agent": "rules decide the action; Gemini gives an opinion on the lesson"}


def redact(value):
    if isinstance(value, dict):
        return {key: redact(item) for key, item in value.items()}
    if isinstance(value, list):
        return [redact(item) for item in value]
    return PRIVATE_TEXT.sub("<removed>", value) if isinstance(value, str) else value


def decided_by(role: str, kind: str, payload: dict) -> str:
    if kind == "model_call":
        return f"Gemini ({payload['model']})"
    if kind == "input":
        return "program: what this step was given"
    if kind in ("invalid", "failed"):
        return "rules: refused Gemini's answer"
    if role == "challenger":
        return "rules"
    if role == "fresh_agent":
        return "rules (action and amount), beside Gemini's opinion"
    return "Gemini's answer, accepted after checks by rules"


def build(db, run_id: str, what: str) -> dict:
    rows = db.execute(
        "SELECT sequence, role, kind, payload, created_at FROM run_events WHERE run_id = %s "
        "ORDER BY sequence", (run_id,)).fetchall()
    if not rows:
        sys.exit(f"No saved records for run {run_id}")
    roles = {role: {"used": USED.get(role, "Gemini, checked by rules"),
                    "gemini_requests_saved": sum(r == role and k == "model_call"
                                                 for _, r, k, _, _ in rows)}
             for _, role, _, _, _ in rows}
    return redact({
        "data": "MADE-UP", "what": what, "run_id": run_id, "roles": roles,
        "note": "Built from saved records. A request that failed at Gemini left no record.",
        "events": [{"sequence": s, "role": r, "kind": k, "at": at.isoformat(),
                    "by": decided_by(r, k, p), "payload": p} for s, r, k, p, at in rows],
    })


def write(name: str, trace: dict) -> None:
    TRACES.mkdir(parents=True, exist_ok=True)
    text = json.dumps(trace, indent=1, ensure_ascii=False)
    (TRACES / f"{name}.json").write_text(text + "\n")
    print("written", name, {role: d["gemini_requests_saved"] for role, d in trace["roles"].items()})


def main() -> None:
    load_dotenv(ROOT / ".env")
    if len(sys.argv) > 2 or not os.environ.get("DATABASE_URL"):
        sys.exit(__doc__)
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        run_id = sys.argv[1] if len(sys.argv) == 2 else None
        if not run_id:
            row = db.execute(
                "SELECT run_id FROM run_events WHERE role = 'learning_agent' AND kind = 'output' "
                "AND payload->>'status' = 'drafted' ORDER BY created_at DESC LIMIT 1").fetchone()
            run_id = row[0] if row else sys.exit("No run with a drafted lesson is saved here")
        write("investigation-D-104",
              build(db, run_id, "Investigation of the made-up case D-104"))
        latest = db.execute(
            "SELECT DISTINCT ON (substring(run_id from '^fresh-(O-[0-9]+)')) "
            "substring(run_id from '^fresh-(O-[0-9]+)'), run_id FROM run_events "
            "WHERE role = 'fresh_agent' AND run_id LIKE 'fresh-O-%' "
            "ORDER BY 1, created_at DESC").fetchall()
        for order, fresh_run in latest:
            write(f"second-account-{order}", build(
                db, fresh_run, f"The second account's agent using the lesson on order {order}"))


if __name__ == "__main__":
    main()
