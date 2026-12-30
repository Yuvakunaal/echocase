"""Meko sometimes refuses inside a normal-looking reply. That must never count as success."""

import json
from types import SimpleNamespace

import pytest
from echocase_agents.meko import MekoAccount

REFUSAL = {"error": "read_only_access", "detail": "you have viewer (read-only) access"}


class Portal:
    """Answers like Meko: is_error is False even when the call is refused."""

    def __init__(self, replies: dict):
        self.replies, self.sent = replies, []

    def call(self, _function, name, args):
        self.sent.append((name, args))
        text = json.dumps(self.replies.get(name, {}))
        return SimpleNamespace(is_error=False, content=[SimpleNamespace(text=text)])


def meko(replies):
    portal = Portal(replies)
    return MekoAccount(portal, SimpleNamespace(call_tool=None), "pack-1", "agent", []), portal


def test_a_refusal_inside_a_reply_is_an_error():
    account, _ = meko({"memory_get_all": REFUSAL})
    with pytest.raises(RuntimeError, match="read_only_access"):
        account.shared_texts()


def test_a_viewer_who_cannot_create_a_conversation_writes_nothing():
    account, portal = meko({"conversation_create": REFUSAL})
    account.open("test")
    assert [name for name, _ in portal.sent] == ["conversation_create"]  # no second attempt
    assert len(account.conversation) == 32  # an id used only to label the trace
