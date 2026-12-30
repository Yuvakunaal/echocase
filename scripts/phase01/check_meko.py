"""Meko access checks. Writes only to the practice datapack.

tools  list Meko's commands (no data is read or written)
write  save one test note
read   read the note back in a fresh run
promote <memory id>  publish one practice note to shared knowledge (cannot be undone)
"""

import asyncio
import json
import sys
import uuid

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from common import ROOT, env, redact, require

URL = "https://mcp.mekodata.ai/mcp"
AGENT_ID = "echocase-phase01"
STATE = ROOT / ".phase01_state.json"
SHOW = ("datapack_list", "conversation_create", "memory_add", "memory_get_all", "memory_promote")


async def call(session: ClientSession, name: str, args: dict) -> object:
    print("Meko call:", name)
    result = await session.call_tool(name, args)
    text = "".join(getattr(part, "text", "") for part in result.content)
    if result.is_error:
        raise RuntimeError(f"{name} failed: {text}")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def find_record(data: object, record_id: str) -> dict | None:
    """Find the object with this id anywhere inside a reply."""
    if isinstance(data, dict):
        if record_id in (data.get("id"), data.get("datapack_id")):
            return data
        data = list(data.values())
    if isinstance(data, list):
        for item in data:
            if found := find_record(item, record_id):
                return found
    return None


async def open_practice(session: ClientSession, conversation_id: str = "") -> tuple[str, str]:
    """Return (practice datapack id, conversation id), or stop if it could be the real one.

    Meko wants a conversation id on its calls, so one is opened inside the practice datapack.
    """
    practice = env("MEKO_PRACTICE_DATAPACK_ID")
    if practice == env("MEKO_DATAPACK_ID"):
        raise RuntimeError("Practice and real datapack ids are the same. Stopping.")
    if practice == env("MEKO_SHARED_DATAPACK_ID"):
        raise RuntimeError("Test notes must never go in the shared datapack. Stopping.")
    if not conversation_id:
        conversation = await call(session, "conversation_create", {
            "agent_id": AGENT_ID, "datapack_id": practice, "title": "Phase 01 access check",
        })
        conversation_id = conversation.get("conversation_id") or conversation.get("id")
        if not conversation_id:
            raise RuntimeError("No conversation id: " + json.dumps(conversation)[:600])
    listed = await call(session, "datapack_list", {"conversation_id": conversation_id})
    record = find_record(listed, practice) or {}
    name = str(record.get("datapack_name", ""))
    if "practice" not in name.lower() or "shared" in name.lower():
        raise RuntimeError(
            f"The practice datapack must have 'practice' in its name (found: {name!r}). "
            + json.dumps(listed)[:600]
        )
    real = find_record(listed, env("MEKO_DATAPACK_ID")) or {}
    print("Name of the datapack in MEKO_DATAPACK_ID:", real.get("datapack_name", "not found"))
    return practice, conversation_id


async def tools(session: ClientSession) -> None:
    listed = (await session.list_tools()).tools
    print(f"{len(listed)} tools:", ", ".join(tool.name for tool in listed))
    for tool in listed:
        if tool.name in SHOW:
            schema = tool.input_schema
            print(f"- {tool.name}: needs {schema.get('required', [])}, "
                  f"accepts {list(schema.get('properties', {}))}")


async def write(session: ClientSession) -> None:
    datapack, conversation_id = await open_practice(session)
    note = f"EchoCase made-up test note {uuid.uuid4().hex[:8]}: check the claimed parcel."
    reply = await call(session, "memory_add", {
        "text": note, "agent_id": AGENT_ID, "datapack_id": datapack,
        "conversation_id": conversation_id,
    })
    STATE.write_text(json.dumps({"note": note, "conversation_id": conversation_id}))
    print("saved:", note)
    print("reply:", redact(json.dumps(reply))[:600])


async def read(session: ClientSession) -> None:
    if not STATE.exists():
        raise RuntimeError("Nothing saved yet. Run 'write' first.")
    state = json.loads(STATE.read_text())
    datapack, _ = await open_practice(session, state["conversation_id"])
    reply = await call(session, "memory_get_all", {
        "agent_id": AGENT_ID, "datapack_id": datapack,
        "conversation_id": state["conversation_id"],
    })
    if state["note"] not in json.dumps(reply, ensure_ascii=False):
        raise RuntimeError("The saved note did not come back: " + json.dumps(reply)[:600])
    print("PASS: the same text came back")


async def promote(session: ClientSession) -> None:
    state = json.loads(STATE.read_text())
    datapack, conversation_id = await open_practice(session, state["conversation_id"])
    reply = await call(session, "memory_promote", {
        "memory_ids": [sys.argv[2]], "datapack_id": datapack,
        "conversation_id": conversation_id, "agent_id": AGENT_ID,
    })
    print("reply:", redact(json.dumps(reply))[:800])


async def main(command: str) -> None:
    require("MEKO_API_KEY", *(() if command == "tools" else ("MEKO_PRACTICE_DATAPACK_ID",)))
    headers = {
        "Authorization": f"Bearer {env('MEKO_API_KEY')}",
        "User-Agent": "meko-mcp-installer/1.0",  # Meko's docs say this is required
    }
    async with httpx2.AsyncClient(headers=headers, timeout=httpx2.Timeout(30, read=300)) as http:
        async with streamable_http_client(URL, http_client=http) as (incoming, outgoing):
            async with ClientSession(incoming, outgoing) as session:
                await session.initialize()
                commands = {"tools": tools, "write": write, "read": read, "promote": promote}
                await commands[command](session)


def leaves(error: BaseException) -> list[BaseException]:
    if isinstance(error, BaseExceptionGroup):
        return [leaf for child in error.exceptions for leaf in leaves(child)]
    return [error]


if __name__ == "__main__":
    expected = {"tools": 2, "write": 2, "read": 2, "promote": 3}
    if len(sys.argv) < 2 or expected.get(sys.argv[1]) != len(sys.argv):
        sys.exit(__doc__)
    try:
        asyncio.run(main(sys.argv[1]))
    except Exception as error:
        sys.exit("FAIL: " + redact("; ".join(f"{type(e).__name__}: {e}" for e in leaves(error))))
