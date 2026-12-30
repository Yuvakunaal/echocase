"""Can the database save progress so work resumes after a crash?

Runs three separate processes against the schema echocase_resume_test:
  start    runs until it pauses for a human approval
  approve  approves, then the process is killed on purpose in the next step
  resume   a fresh process finishes the work
"""

import operator
import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Annotated, TypedDict

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from psycopg.rows import dict_row

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "phase01"))
from common import env, redact, require  # noqa: E402

SCHEMA = "echocase_resume_test"
CRASH = 42


class State(TypedDict):
    done: Annotated[list[str], operator.add]


def investigate(state: State) -> dict:
    return {"done": ["investigate"]}


def approve(state: State) -> dict:
    return {"done": [f"approve:{interrupt('Approve?')}"]}


def publish(state: State) -> dict:
    if os.environ.get("CRASH_NOW"):
        os._exit(CRASH)  # a real crash: no cleanup, nothing saved by this step
    return {"done": ["publish"]}


def build(saver: PostgresSaver):
    graph = StateGraph(State)
    for step in (investigate, approve, publish):
        graph.add_node(step.__name__, step)
    graph.add_edge(START, "investigate")
    graph.add_edge("investigate", "approve")
    graph.add_edge("approve", "publish")
    graph.add_edge("publish", END)
    return graph.compile(checkpointer=saver)


def phase(name: str, thread: str) -> None:
    with psycopg.connect(env("DATABASE_URL"), autocommit=True, row_factory=dict_row,
                         prepare_threshold=0, connect_timeout=15) as connection:
        connection.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
        connection.execute(f"SET search_path TO {SCHEMA}")
        saver = PostgresSaver(connection)
        saver.setup()
        graph = build(saver)
        config = {"configurable": {"thread_id": thread}}
        first = {"start": {"done": []}, "approve": Command(resume="yes"), "resume": None}[name]
        result = graph.invoke(first, config, durability="sync")
        if name == "start":
            assert graph.get_state(config).next == ("approve",), "did not pause for approval"
        if name == "resume":
            expected = ["investigate", "approve:yes", "publish"]
            assert result["done"] == expected, f"wrong steps: {result['done']}"
        print(f"{name}: ok")


def run() -> None:
    require("DATABASE_URL")
    thread = uuid.uuid4().hex
    for name, expected in (("start", 0), ("approve", CRASH), ("resume", 0)):
        extra = {"CRASH_NOW": "1"} if name == "approve" else {}
        code = subprocess.run([sys.executable, __file__, name, thread],
                              env={**os.environ, **extra}, check=False).returncode
        if code != expected:
            sys.exit(f"FAIL at '{name}' (exit code {code})")
        if code == CRASH:
            print("approve: process killed on purpose")
    print("PASS: work resumed after a crash, and no step ran twice")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        run()
    else:
        try:
            phase(sys.argv[1], sys.argv[2])
        except Exception as error:
            sys.exit("FAIL: " + redact(f"{type(error).__name__}: {error}"))
