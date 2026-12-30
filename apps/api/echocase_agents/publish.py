"""Publish an approved lesson, safely repeatable, and check who can see it."""

from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from psycopg import Connection

from . import lessons


class PublicationStopped(Exception):
    """Something is not as approved. Nothing further is published."""


def strings(value) -> list[str]:
    """Every piece of text anywhere inside a reply."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list | tuple):
        return [s for item in value for s in strings(item)]
    return []


def contains_lesson(reply, lesson: lessons.Lesson) -> bool:
    needles = (lesson.content["title"], lesson.content["rule"])
    return any(needle in text for text in strings(reply) for needle in needles)


def isolation_report(viewer, lesson: lessons.Lesson) -> dict:
    """Try every way the second account could read the lesson."""
    seen, errors, access, outcomes = [], {}, False, {}
    for name, probe in viewer.probes():
        try:
            reply = probe()
        except Exception as error:  # a refused call is recorded, never counted as a pass
            errors[name] = str(error)[:200]
            outcomes[name] = f"refused or failed: {errors[name]}"
            continue
        access = access or name == "shared list"
        outcomes[name] = "nothing found"
        if contains_lesson(reply, lesson):
            seen.append(name)
            outcomes[name] = "SEEN"
    return {"has_access": access, "seen_in": seen, "errors": errors, "outcomes": outcomes}


class State(TypedDict, total=False):
    lesson_id: str
    version: int
    result: str


def build_graph(db: Connection, owner, viewer, saver):
    def allowed(state: State) -> lessons.Lesson:
        if reason := lessons.why_unusable(db, state["lesson_id"], state["version"]):
            raise lessons.Refused(f"Cannot publish: {reason}")
        return lessons.find(db, state["lesson_id"], state["version"])

    def record(lesson: lessons.Lesson, status: str, memory_id: str) -> None:
        db.execute(
            "INSERT INTO lesson_outbox (lesson_id, version, state, memory_id) "
            "VALUES (%s, %s, %s, %s) ON CONFLICT (lesson_id, version) DO UPDATE "
            "SET state = excluded.state, memory_id = excluded.memory_id, updated_at = now()",
            (lesson.lesson_id, lesson.version, status, memory_id))
        db.commit()

    def publish(state: State) -> dict:
        lesson = allowed(state)
        found = owner.find(lesson.text)  # covers a restart: never add the same text twice
        if found and found[1]:
            record(lesson, "promoted", found[0])
            return {}
        if contains_lesson(viewer.shared_texts(), lesson):
            raise PublicationStopped("The second account can already see this lesson")
        if found:
            memory_id = found[0]
        else:
            memory_id, stored = owner.add_private(lesson.text)
            if stored.strip() != lesson.text.strip():
                raise PublicationStopped(
                    f"Meko stored different text (memory {memory_id}): {stored!r}")
        record(lesson, "added", memory_id)
        owner.promote(memory_id)
        record(lesson, "promoted", memory_id)
        return {}

    def confirm(state: State) -> dict:
        lesson = allowed(state)
        if lesson.text.strip() not in [t.strip() for t in viewer.shared_texts()]:
            return {"result": "pending"}  # "Approved, publication pending"
        db.execute(
            "UPDATE lesson_outbox SET state = 'verified', updated_at = now() "
            "WHERE lesson_id = %s AND version = %s", (lesson.lesson_id, lesson.version))
        db.commit()
        return {"result": "verified"}

    graph = StateGraph(State)
    graph.add_node("publish", publish)
    graph.add_node("confirm", confirm)
    graph.add_edge(START, "publish")
    graph.add_edge("publish", "confirm")
    graph.add_edge("confirm", END)
    return graph.compile(checkpointer=saver)


def publish_lesson(db: Connection, lesson_id: str, version: int, owner, viewer, saver) -> str:
    """Return "verified" or "pending". Safe to run again after a crash."""
    graph = build_graph(db, owner, viewer, saver)
    config = {"configurable": {"thread_id": f"publish-{lesson_id}-v{version}"}}
    saved = graph.get_state(config)
    if saved.values.get("result") == "verified":
        return "verified"
    start = None if saved.next else {"lesson_id": lesson_id, "version": version}
    return graph.invoke(start, config, durability="sync")["result"]
