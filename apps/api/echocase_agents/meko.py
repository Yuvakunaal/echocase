"""One Meko account, for one datapack, over MCP."""

import json
import os
import uuid
from contextlib import contextmanager

import httpx2
from anyio.from_thread import start_blocking_portal
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from .publish import strings

URL = "https://mcp.mekodata.ai/mcp"
# The only calls ever made against the shared datapack. The last two also need approval.
SHARED_READS = {"datapack_list", "memory_get_all", "memory_get_by_id", "context_search",
                "conversation_get", "conversation_list"}


class SharedDatapackRefused(Exception):
    """Something other than an approved lesson was about to enter the shared datapack."""


def drafts_allowed(datapack_id: str, name: str) -> None:
    """Call before writing drafts, conversations or traces anywhere."""
    if datapack_id == os.environ.get("MEKO_SHARED_DATAPACK_ID") or "shared" in name.lower():
        raise SharedDatapackRefused(f"Drafts must never be written to {name or datapack_id}")


def dicts(value) -> list[dict]:
    """Every object anywhere inside a reply."""
    found = []
    if isinstance(value, dict):
        found.append(value)
        value = list(value.values())
    if isinstance(value, list):
        for item in value:
            found += dicts(item)
    return found


def records(value) -> list[dict]:
    """Every object inside a reply that has an id."""
    return [d for d in dicts(value) if "id" in d]


class MekoAccount:
    def __init__(self, portal, session, datapack_id: str, agent: str, log: list[str],
                 may_publish=None):
        """Give may_publish for the shared datapack: it says which texts are approved."""
        self.may_publish, self.approved_notes = may_publish, set()
        self.portal, self.session = portal, session
        self.datapack_id, self.agent, self.log = datapack_id, agent, log
        self.conversation = ""

    def guard(self, name: str, args: dict) -> None:
        if not self.may_publish or name in SHARED_READS:
            return
        if name == "memory_add" and self.may_publish(args["text"]):
            return
        if name == "memory_promote" and set(args["memory_ids"]) <= self.approved_notes:
            return
        raise SharedDatapackRefused(f"{name} is not allowed in the shared datapack")

    def call(self, name: str, **args):
        self.guard(name, args)
        self.log.append(name)
        result = self.portal.call(self.session.call_tool, name, args)
        text = "".join(getattr(part, "text", "") for part in result.content)
        if result.is_error:
            raise RuntimeError(f"{name} failed: {text}")
        try:
            reply = json.loads(text)
        except json.JSONDecodeError:
            return text
        if isinstance(reply, dict) and reply.get("error"):
            raise RuntimeError(f"{name} refused: {reply['error']}: {reply.get('detail', '')}")
        return reply

    def use(self, name: str, **args):
        """A call inside this account's conversation and the datapack."""
        return self.call(name, datapack_id=self.datapack_id,
                         conversation_id=self.conversation, **args)

    def open(self, title: str) -> None:
        if self.may_publish:
            self.conversation = uuid.uuid4().hex  # never a conversation in the shared datapack
            return
        try:
            made = self.call("conversation_create", datapack_id=self.datapack_id,
                             agent_id=self.agent, title=title)
        except RuntimeError as error:
            if "read_only_access" not in str(error):
                raise
            # A viewer cannot write. Meko uses this id only to group the trace.
            self.conversation = uuid.uuid4().hex
            return
        self.conversation = made.get("conversation_id") or made["id"]

    def datapack(self) -> dict:
        """This account's own view of the datapack; empty if it cannot see it."""
        listed = self.call("datapack_list", conversation_id=self.conversation)
        return next((d for d in dicts(listed) if self.datapack_id in d.values()), {})

    def _list(self, promoted: bool):
        return self.use("memory_get_all", agent_id=self.agent, promoted=promoted, page_size=100)

    def shared_texts(self) -> list[str]:
        return strings(self._list(True))

    def find(self, text: str) -> tuple[str, bool] | None:
        for promoted in (True, False):
            for record in records(self._list(promoted)):
                if any(s.strip() == text.strip() for s in strings(record)):
                    if self.may_publish and self.may_publish(text):
                        self.approved_notes.add(record["id"])
                    return record["id"], promoted
        return None

    def add_private(self, text: str) -> tuple[str, str]:
        reply = self.use("memory_add", agent_id=self.agent, text=text)
        made = records(reply)
        if not made:
            raise RuntimeError(f"Meko did not save a new memory: {json.dumps(reply)[:300]}")
        memory_id = made[0]["id"]
        self.approved_notes.add(memory_id)  # the guard has already checked this text
        stored = self.use("memory_get_by_id", agent_id=self.agent, memory_id=memory_id)
        all_text = strings(stored)
        exact = next((s for s in all_text if s.strip() == text.strip()), None)
        return memory_id, exact or max(all_text, key=len, default="")

    def promote(self, memory_id: str) -> None:
        self.use("memory_promote", agent_id=self.agent, memory_ids=[memory_id])

    def probes_for(self, draft_memory: str, draft_conversation: str, draft_agent: str):
        """Every way to read the draft or the lesson: by list, by search and by ID."""
        def get_conversation(**where):
            return self.call("conversation_get", conversation_id=draft_conversation,
                             agent_id=draft_agent, include_messages=True, **where)

        yield "shared list", self.shared_texts
        yield "own notes list", lambda: self._list(False)
        yield "conversation list", lambda: self.call(
            "conversation_list", datapack_id=self.datapack_id, agent_id=draft_agent,
            conversation_id=self.conversation)
        yield "search", lambda: self.use(
            "context_search", query="refund lesson for orders with several parcels",
            agent_id=draft_agent)
        yield "draft note by ID", lambda: self.use(
            "memory_get_by_id", memory_id=draft_memory, agent_id=draft_agent)
        yield "draft conversation by ID", lambda: get_conversation(datapack_id=self.datapack_id)


@contextmanager
def account(key: str, datapack_id: str, agent: str, log: list[str], may_publish=None):
    headers = {"Authorization": f"Bearer {key}", "User-Agent": "meko-mcp-installer/1.0"}
    with start_blocking_portal() as portal:
        http = httpx2.AsyncClient(headers=headers, timeout=httpx2.Timeout(30, read=120))
        with portal.wrap_async_context_manager(http):
            with portal.wrap_async_context_manager(
                    streamable_http_client(URL, http_client=http)) as (incoming, outgoing):
                with portal.wrap_async_context_manager(
                        ClientSession(incoming, outgoing)) as session:
                    portal.call(session.initialize)
                    yield MekoAccount(portal, session, datapack_id, agent, log, may_publish)
