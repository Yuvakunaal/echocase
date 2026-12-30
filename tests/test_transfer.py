"""Approval and transfer, from docs/EchoCase.md sections 05, 08, 16, 24. Pretend Meko and AI."""

import uuid
from dataclasses import replace
from datetime import date, timedelta

import psycopg
import pytest
from echocase_agents import lessons
from echocase_agents.fresh import apply_lessons
from echocase_agents.model import FakeModel
from echocase_agents.publish import PublicationStopped, isolation_report, publish_lesson
from echocase_domain import p03
from langgraph.checkpoint.memory import InMemorySaver

from tests.test_agents import LESSON, URL
from tests.test_policy_p03 import priya

OWNER = "policy_owner"


class Store:
    """What a pretend Meko datapack holds."""

    def __init__(self):
        self.private: dict[str, str] = {}
        self.shared: dict[str, str] = {}
        self.promotions = 0


class Owner:
    def __init__(self, store: Store, rewrite=None, fail_on_promote=False):
        self.store, self.rewrite, self.fail = store, rewrite, fail_on_promote

    def find(self, text):
        for where in (self.store.shared, self.store.private):
            for memory_id, stored in where.items():
                if stored == text:
                    return memory_id, where is self.store.shared
        return None

    def add_private(self, text):
        memory_id = str(uuid.uuid4())
        self.store.private[memory_id] = self.rewrite(text) if self.rewrite else text
        return memory_id, self.store.private[memory_id]

    def promote(self, memory_id):
        if self.fail:
            raise ConnectionError("network dropped")
        self.store.shared[memory_id] = self.store.private.pop(memory_id)
        self.store.promotions += 1


class Viewer:
    """A second account: sees only shared notes, unless the datapack leaks."""

    def __init__(self, store: Store, leaks=False, broken=False):
        self.store, self.leaks, self.broken = store, leaks, broken

    def shared_texts(self):
        if self.broken:
            raise PermissionError("no access")
        return list(self.store.shared.values())

    def probes(self):
        yield "shared list", lambda: self.shared_texts()
        yield "search", lambda: list(self.store.private.values()) if self.leaks else []


@pytest.fixture
def db():
    with psycopg.connect(URL) as connection:
        yield connection


def draft(db, status="drafted", **changes) -> lessons.Lesson:
    content = {**LESSON, "version": 1, "state": "DRAFT",
               "expires_on": str(date.today() + timedelta(days=90)), **changes}
    return lessons.save_draft(db, f"L-{uuid.uuid4().hex[:8]}", content, policy_version=1,
                              run_id="run-x", status=status)


def approved(db, **changes):
    lesson = draft(db, **changes)
    lessons.decide(db, lesson.lesson_id, lesson.version, lesson.content_hash, "owner", OWNER, True)
    return lesson


def publish(db, lesson, store, saver=None, owner=None, viewer=None):
    return publish_lesson(db, lesson.lesson_id, lesson.version, owner or Owner(store),
                          viewer or Viewer(store), saver or InMemorySaver())


def test_only_a_lesson_that_passed_its_checks_can_be_saved(db):
    with pytest.raises(lessons.Refused):
        draft(db, status="needs_revision")


def test_shared_text_has_scope_but_no_personal_identifiers(db):
    text = draft(db, evidence_ids=["ORDER-STATUS", "E-O-104-2-lost"]).text
    for part in ("P-03", "several parcels", "PREVIOUS_SETTLEMENT", "Review by", "EV-"):
        assert part in text
    for private in ("O-104", "E-O-104", "₹", "7999", "799900", "Priya"):
        assert private not in text
    assert lessons.parse(text)["exclusions"] == LESSON["exclusions"]


def test_nothing_is_published_without_approval(db):
    lesson, store = draft(db), Store()
    with pytest.raises(lessons.Refused):
        publish(db, lesson, store)
    assert not store.private and not store.shared


def test_only_a_policy_owner_can_approve_and_a_no_blocks_publishing(db):
    lesson, store = draft(db), Store()
    with pytest.raises(lessons.Refused):
        lessons.decide(db, lesson.lesson_id, 1, lesson.content_hash, "agent",
                       "learning_agent", True)
    lessons.decide(db, lesson.lesson_id, 1, lesson.content_hash, "owner", OWNER, False)
    with pytest.raises(lessons.Refused):
        publish(db, lesson, store)


def test_editing_a_lesson_cancels_the_earlier_approval(db):
    lesson, store = approved(db), Store()
    edited = lessons.save_draft(
        db, lesson.lesson_id, {**lesson.content, "version": 2, "rule": "A different rule."},
        policy_version=1, run_id="run-x", status="drafted")
    with pytest.raises(lessons.Refused):
        publish(db, edited, store)
    with pytest.raises(lessons.Refused):  # the old version is superseded
        publish(db, lesson, store)
    with pytest.raises(lessons.Refused):  # approving text you did not see is refused
        lessons.decide(db, lesson.lesson_id, 2, lesson.content_hash, "owner", OWNER, True)


def test_a_second_decision_on_the_same_version_is_refused(db):
    lesson = approved(db)
    with psycopg.connect(URL) as other, pytest.raises(lessons.Refused):
        lessons.decide(other, lesson.lesson_id, 1, lesson.content_hash, "second", OWNER, True)


def test_hidden_before_approval_and_retrievable_after(db):
    lesson, store = draft(db), Store()
    before = isolation_report(Viewer(store), lesson)
    assert before["has_access"] and not before["seen_in"]
    lessons.decide(db, lesson.lesson_id, 1, lesson.content_hash, "owner", OWNER, True)
    assert publish(db, lesson, store) == "verified"
    assert lesson.text in Viewer(store).shared_texts()


def test_a_leak_or_no_access_is_never_reported_as_isolation(db):
    lesson, store = draft(db), Store()
    store.private["draft"] = f"DRAFT: {lesson.content['title']}. {lesson.content['rule']}"
    assert isolation_report(Viewer(store, leaks=True), lesson)["seen_in"] == ["search"]
    assert not isolation_report(Viewer(store, broken=True), lesson)["has_access"]


def test_publication_stays_pending_until_the_second_account_can_read_it(db):
    class Slow(Viewer):
        def shared_texts(self):
            return []

    lesson, store = approved(db), Store()
    assert publish(db, lesson, store, viewer=Slow(store)) == "pending"
    assert publish(db, lesson, store) == "verified"
    assert store.promotions == 1


def test_publishes_nothing_if_the_stored_text_was_changed(db):
    lesson, store = approved(db), Store()
    with pytest.raises(PublicationStopped):
        publish(db, lesson, store, owner=Owner(store, rewrite=lambda t: t + " (summarised)"))
    assert store.promotions == 0


def test_publishes_nothing_if_the_second_account_already_sees_it(db):
    lesson, store = approved(db), Store()
    store.shared["x"] = lesson.text + " "
    with pytest.raises(PublicationStopped):
        publish(db, lesson, store, viewer=Viewer(store),
                owner=Owner(store, rewrite=lambda t: t))


def test_restart_after_approval_gives_one_approval_and_one_lesson(db):
    lesson, store, saver = approved(db), Store(), InMemorySaver()
    with pytest.raises(ConnectionError):
        publish(db, lesson, store, saver=saver, owner=Owner(store, fail_on_promote=True))
    assert publish(db, lesson, store, saver=saver) == "verified"
    assert publish(db, lesson, store, saver=saver) == "verified"  # running again is harmless
    assert (len(store.shared), len(store.private), store.promotions) == (1, 0, 1)
    count = db.execute("SELECT count(*) FROM lesson_approvals WHERE lesson_id = %s",
                       (lesson.lesson_id,)).fetchone()[0]
    assert count == 1


def refunded():
    return replace(priya(), refunds=(
        p03.Refund("R-1", "L2", 1, "settled", 799_900, priya().decided_at),))


def advice(applies: bool):
    return {"lesson_applies": applies, "reason": "made up", "evidence_ids": ["PARCELS"]}


def test_fresh_agent_separates_a_lost_keyboard_from_a_refunded_one(db):
    lesson, store = approved(db), Store()
    publish(db, lesson, store)
    lost = apply_lessons(db, priya(), Viewer(store).shared_texts(),
                         FakeModel({"fresh_agent": [advice(True)]}), run_id="fresh-1")
    paid = apply_lessons(db, refunded(), Viewer(store).shared_texts(),
                         FakeModel({"fresh_agent": [advice(True)]}), run_id="fresh-2")
    assert (lost["action"], lost["lesson_applies"]) == ("RECOMMEND_REVIEW", True)
    assert (paid["action"], paid["lesson_applies"]) == ("BLOCK_DUPLICATE", False)
    assert paid["amount_paise"] == 0 and paid["ai_agreed"] is False  # the AI cannot override


@pytest.mark.parametrize("case", ["unapproved", "rejected", "revoked", "expired", "tampered"])
def test_fresh_agent_ignores_lessons_it_should_not_trust(db, case):
    if case == "unapproved":
        lesson = draft(db)
    elif case == "rejected":
        lesson = draft(db)
        lessons.decide(db, lesson.lesson_id, 1, lesson.content_hash, "o", OWNER, False)
    elif case == "expired":
        lesson = approved(db, expires_on=str(date.today() - timedelta(days=1)))
    else:
        lesson = approved(db)
    if case == "revoked":
        lessons.revoke(db, lesson.lesson_id, 1, "owner", OWNER, "made-up reason")
    text = lesson.text.replace("several parcels", "all orders") if case == "tampered" \
        else lesson.text
    model = FakeModel({"fresh_agent": [advice(True)]})
    result = apply_lessons(db, priya(), [text], model, run_id=f"fresh-{case}")
    assert result["lesson"] is None and result["ignored"]
    assert model.roles_called() == []  # untrusted text never reaches the AI


def test_withdrawing_a_lesson_lists_the_runs_that_used_it(db):
    lesson = approved(db)
    run_id = f"fresh-{uuid.uuid4().hex[:8]}"
    apply_lessons(db, priya(), [lesson.text], FakeModel({"fresh_agent": [advice(True)]}),
                  run_id=run_id)
    assert lessons.revoke(db, lesson.lesson_id, 1, "o", OWNER, "made up") == [run_id]
