"""Copy the last run's handoffs and draft lesson to the PRIVATE datapack. Nothing is published.

No searches. Calls: 1 conversation, 1 name check, 1 message per finished step, 1 private memory.
"""

import asyncio
import json
import os
import sys
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts" / "phase01"),
                str(ROOT / "apps" / "api"), str(ROOT / "packages" / "domain")]

import httpx2  # noqa: E402
from check_meko import URL, call, find_record  # noqa: E402
from common import env, redact, require  # noqa: E402
from echocase_agents.diary import PostgresDiary  # noqa: E402
from echocase_agents.meko import drafts_allowed  # noqa: E402
from mcp import ClientSession  # noqa: E402
from mcp.client.streamable_http import streamable_http_client  # noqa: E402
from transfer import save_draft_ids  # noqa: E402

AGENT = "echocase-phase04"


def outputs() -> tuple[str, list[dict]]:
    last = json.loads((ROOT / ".last_run.json").read_text())
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        events = PostgresDiary(connection).read(last["run_id"])
    return last["run_id"], [e for e in events if e["kind"] == "output"]


async def record(session: ClientSession) -> None:
    run_id, steps = outputs()
    practice = env("MEKO_PRIVATE_DATAPACK_ID")
    if practice == env("MEKO_DATAPACK_ID"):
        raise RuntimeError("Practice and real datapack ids are the same. Stopping.")
    drafts_allowed(practice, "")  # refuse the shared datapack before writing anything
    created = await call(session, "conversation_create", {
        "agent_id": AGENT, "datapack_id": practice, "title": f"Phase 04 investigation {run_id}"})
    conversation = created.get("conversation_id") or created.get("id")
    listed = await call(session, "datapack_list", {"conversation_id": conversation})
    name = str((find_record(listed, practice) or {}).get("datapack_name", ""))
    if "private" not in name:
        raise RuntimeError(f"Not the private datapack (found {name!r}). Stopping.")
    drafts_allowed(practice, name)
    for step in steps:
        reply = await call(session, "conversation_add_message", {
            "conversation_id": conversation, "datapack_id": practice, "agent_id": AGENT,
            "input": f"{run_id}: handoff from {step['role']}",
            "output": json.dumps(step["payload"], ensure_ascii=False),
        })
        print("  ", redact(json.dumps(reply))[:120])
    lesson = steps[-1]["payload"]["lesson"]
    reply = await call(session, "memory_add", {
        "conversation_id": conversation, "datapack_id": practice, "agent_id": AGENT,
        "text": f"DRAFT, NOT APPROVED (policy P-03): {lesson['title']}. {lesson['rule']} "
                f"Excluded: {', '.join(lesson['exclusions'])}. Review by {lesson['expires_on']}.",
    })
    print("memory:", redact(json.dumps(reply))[:300])
    save_draft_ids(reply, conversation, AGENT)
    print("conversation_id:", conversation)


async def main() -> None:
    require("MEKO_API_KEY", "MEKO_PRIVATE_DATAPACK_ID", "DATABASE_URL")
    headers = {"Authorization": f"Bearer {env('MEKO_API_KEY')}",
               "User-Agent": "meko-mcp-installer/1.0"}
    async with httpx2.AsyncClient(headers=headers, timeout=httpx2.Timeout(30, read=300)) as http:
        async with streamable_http_client(URL, http_client=http) as (incoming, outgoing):
            async with ClientSession(incoming, outgoing) as session:
                await session.initialize()
                await record(session)


if __name__ == "__main__":
    asyncio.run(main())
