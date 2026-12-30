"""Owner decision, 31 December 2026: only an approved lesson may enter the shared datapack."""

import json
from types import SimpleNamespace

import psycopg
import pytest
from echocase_agents import lessons
from echocase_agents.meko import MekoAccount, SharedDatapackRefused, drafts_allowed
from echocase_agents.publish import isolation_report

from tests.test_agents import URL
from tests.test_transfer import OWNER, approved, draft


class Portal:
    def __init__(self, replies=None):
        self.replies, self.sent = replies or {}, []

    def call(self, _function, name, args):
        self.sent.append((name, args))
        text = json.dumps(self.replies.get(name, {}))
        return SimpleNamespace(is_error=False, content=[SimpleNamespace(text=text)])


@pytest.fixture
def db():
    with psycopg.connect(URL) as connection:
        yield connection


def shared(db, replies=None):
    portal = Portal(replies)
    account = MekoAccount(portal, SimpleNamespace(call_tool=None), "shared-pack", "agent", [],
                          may_publish=lambda text: lessons.is_publishable(db, text))
    account.open("test")
    return account, portal


@pytest.mark.parametrize("tool", [
    "conversation_create", "conversation_add_message", "conversation_update", "artifact_put",
    "knowledgebase_upload_document", "memory_update"])
def test_no_conversation_or_file_can_be_written_to_the_shared_datapack(db, tool):
    account, portal = shared(db)
    with pytest.raises(SharedDatapackRefused):
        account.use(tool)
    assert portal.sent == []  # opening it created no conversation either


def test_a_draft_cannot_be_added_to_the_shared_datapack(db):
    lesson = draft(db)
    account, portal = shared(db)
    for text in (lesson.text, "DRAFT: check the parcel", lesson.text + " edited"):
        with pytest.raises(SharedDatapackRefused):
            account.add_private(text)
    with pytest.raises(SharedDatapackRefused):
        account.promote("some-other-note")
    assert portal.sent == []


def test_rejected_and_withdrawn_lessons_cannot_be_added(db):
    rejected = draft(db)
    lessons.decide(db, rejected.lesson_id, 1, rejected.content_hash, "o", OWNER, False)
    withdrawn = approved(db)
    lessons.revoke(db, withdrawn.lesson_id, 1, "o", OWNER, "made up")
    for lesson in (rejected, withdrawn):
        with pytest.raises(SharedDatapackRefused):
            shared(db)[0].add_private(lesson.text)


def test_an_approved_lesson_can_be_added_and_promoted(db):
    lesson = approved(db)
    account, portal = shared(db, {
        "memory_add": {"results": [{"id": "m1"}]},
        "memory_get_by_id": {"id": "m1", "memory": lesson.text}})
    assert account.add_private(lesson.text) == ("m1", lesson.text)
    account.promote("m1")
    assert [name for name, _ in portal.sent] == ["memory_add", "memory_get_by_id",
                                                 "memory_promote"]


def test_draft_writers_refuse_the_shared_datapack(monkeypatch):
    monkeypatch.setenv("MEKO_SHARED_DATAPACK_ID", "shared-pack")
    drafts_allowed("private-pack", "echocase-practice")
    for datapack_id, name in (("shared-pack", "anything"),
                              ("other-pack", "echocase-shared-practice")):
        with pytest.raises(SharedDatapackRefused):
            drafts_allowed(datapack_id, name)


def test_a_refusal_is_reported_apart_from_nothing_found(db):
    lesson = draft(db)

    def refuse():
        raise RuntimeError("memory_get_all refused: datapack_access_denied")

    viewer = SimpleNamespace(probes=lambda: [
        ("shared list", lambda: []), ("own list", refuse),
        ("search", lambda: [lesson.content["rule"]])])
    outcomes = isolation_report(viewer, lesson)["outcomes"]
    assert outcomes["shared list"] == "nothing found"
    assert outcomes["own list"].startswith("refused or failed: memory_get_all refused")
    assert outcomes["search"] == "SEEN"
