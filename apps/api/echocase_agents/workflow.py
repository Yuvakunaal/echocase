"""Investigator -> policy analyst -> challenger -> learning agent, saved after each step.

The AI only proposes. The amount and action always come from the P-03 rules.
"""

import json
import operator
from contextlib import contextmanager
from datetime import date, timedelta
from typing import Annotated, TypedDict

import psycopg
from echocase_domain import p03
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from psycopg.rows import dict_row

from .challenge import check_draft, run_challenges
from .contracts import (
    Investigation,
    LessonDraft,
    Mistake,
    PolicyReading,
    validate_handoff,
)
from .evidence import evidence, freeze, thaw

GRAPH_SCHEMA = "echocase_graph"


class HandoffError(Exception):
    """A step could not produce a valid form, even after one repair."""


class State(TypedDict, total=False):
    case: dict
    ticket: str
    case_id: str
    run_id: str
    decision: dict
    handoffs: Annotated[list[dict], operator.add]
    investigation: dict
    policy: dict
    challenge: list[dict]
    lesson: dict | None
    problems: list[str]
    status: str
    drafted_on: str


TASKS = {
    "investigator": (
        "Compare the recorded refusal with the parcel records of the claimed line. Name the "
        "mistake the refusal made, list missing facts and cite the evidence. Mistake labels: "
        "ORDER_STATUS_USED_FOR_ITEM = the whole order's status was used instead of the claimed "
        "item's parcel; IN_TRANSIT_TREATED_AS_DELIVERED = the claimed parcel only has an "
        "in-transit scan; REFUND_IGNORED = an earlier refund was not considered; NONE = the "
        "refusal was sound; UNCERTAIN = you cannot tell."),
    "policy_analyst": (
        "Say which policy and version covers the original decision, and which rule numbers "
        "apply now: 1 not linked, 2 no single policy, 3 unsettled money records, 4 nothing "
        "left to refund, 5 carrier evidence missing or conflicting, 6 claimed item delivered, "
        "7 claimed item confirmed lost with money outstanding."),
    "learning_agent": (
        "Draft one narrow, reusable lesson that would prevent this mistake. It must not apply "
        "where the challenge results show that another rule blocks or holds the case. Never "
        "include names, order, parcel or record numbers, or amounts in the title or rule."),
}


def supported(mistake: Mistake, case: p03.Case) -> None:
    """Refuse a mistake label that the records do not back up."""
    mine = {a.parcel_id for a in case.allocations if a.line_id == case.line_id}
    scans = {e.status for e in case.events if e.parcel_id in mine}
    backed = {
        Mistake.ORDER_STATUS_USED_FOR_ITEM:
            case.denial_reason == "ORDER_STATUS_DELIVERED" and "delivered" not in scans,
        Mistake.IN_TRANSIT_TREATED_AS_DELIVERED: scans == {"in_transit"},
        Mistake.REFUND_IGNORED: any(r.line_id == case.line_id for r in case.refunds),
    }
    if not backed.get(mistake, True):
        raise ValueError(f"The records do not support the label {mistake}")


def build_graph(model, diary, saver):
    def note(state: State, role: str, kind: str, payload: dict) -> None:
        diary.add(state["case_id"], state["run_id"], role, kind, payload)

    def ask(state: State, role: str, schema, records: dict, extra: str = "", check=None):
        ticket = state["ticket"].replace("<", "‹")
        prompt = (
            f"{TASKS[role]}\n\n<evidence>\n{json.dumps(records, indent=1)}\n</evidence>\n"
            f"<untrusted_ticket>\n{ticket}\n</untrusted_ticket>\n{extra}"
        )
        note(state, role, "input", {"prompt": prompt})
        repair = ""
        for attempt in (1, 2):
            text, usage = model.generate(role, prompt + repair, schema)
            note(state, role, "model_call",
                 {"attempt": attempt, "model": model.name, "usage": usage, "reply": text})
            try:
                answer = schema.model_validate_json(text)
                if unknown := sorted(set(answer.evidence_ids) - set(records)):
                    raise ValueError(f"Unknown evidence IDs: {unknown}")
                if check:
                    check(answer)
                return answer
            except ValueError as error:
                note(state, role, "invalid", {"attempt": attempt, "error": str(error)})
                if attempt == 2:
                    note(state, role, "failed", {"error": str(error)})
                    raise HandoffError(f"{role}: {error}") from error
                repair = f"\nYour last reply was refused: {error}\nReturn a corrected form."

    def handoff(state: State, role: str, refs: list[str], records: dict,
                status: str = "ok", next_action: str = "CONTINUE") -> dict:
        data = {
            "schema_version": "1", "case_id": state["case_id"], "run_id": state["run_id"],
            "role": role, "evidence_refs": refs,
            "policy_version": p03.evaluate_now(thaw(state["case"])).policy_version or 0,
            "status": status, "next_action": next_action,
        }
        return validate_handoff(data, set(records)).model_dump()

    def investigator(state: State) -> dict:
        records = evidence(thaw(state["case"]))
        answer = ask(state, "investigator", Investigation, records,
                     check=lambda a: supported(a.mistake, thaw(state["case"])))
        unsure = answer.uncertain or answer.mistake in (Mistake.UNCERTAIN, Mistake.NONE)
        out = {
            "investigation": answer.model_dump(mode="json"),
            "handoffs": [handoff(state, "investigator", answer.evidence_ids, records,
                                 "uncertain" if unsure else "ok",
                                 "HUMAN_REVIEW" if unsure else "CONTINUE")],
            "status": "human_review" if unsure else "running",
        }
        note(state, "investigator", "output", out)
        return out

    def policy_analyst(state: State) -> dict:
        case = thaw(state["case"])
        records, truth = evidence(case), p03.evaluate_now(case)

        def agrees(answer: PolicyReading) -> None:
            if (answer.policy_id, answer.policy_version) != ("P-03", truth.policy_version):
                raise ValueError("The policy does not match the one in force at the decision")
            if truth.rule not in answer.clauses:
                raise ValueError("The rule numbers do not include the rule that applies")

        answer = ask(state, "policy_analyst", PolicyReading, records, check=agrees)
        out = {
            "policy": answer.model_dump(),
            "handoffs": [handoff(state, "policy_analyst", answer.evidence_ids, records)],
        }
        note(state, "policy_analyst", "output", out)
        return out

    def challenger(state: State) -> dict:
        case = thaw(state["case"])
        records = evidence(case)
        note(state, "challenger", "input", {"case": state["case"]})
        refs = [e.source_event_id for e in case.events]
        out = {
            "challenge": run_challenges(case),
            "handoffs": [handoff(state, "challenger", refs, records)],
        }
        note(state, "challenger", "output", out)
        return out

    def learning_agent(state: State) -> dict:
        case = thaw(state["case"])
        records = evidence(case)
        results = json.dumps(
            [{k: r[k] for k in ("variant", "observed")} for r in state["challenge"]])
        extra = (f"Investigation: {json.dumps(state['investigation'])}\n"
                 f"Challenge results from the rules: {results}\n")
        earlier = state.get("lesson")
        if earlier:
            extra += (f"Your earlier draft was refused: {json.dumps(state['problems'])}\n"
                      f"Earlier draft: {json.dumps(earlier)}\nWrite a corrected draft.\n")
        draft = ask(state, "learning_agent", LessonDraft, records, extra)
        rows = run_challenges(case, draft)
        problems = check_draft(draft, rows)
        mine = {a.parcel_id for a in case.allocations if a.line_id == case.line_id}
        lost = {e.source_event_id for e in case.events
                if e.parcel_id in mine and e.status == "lost"}
        if not lost & set(draft.evidence_ids):
            problems.append("Does not cite the carrier's loss record for the claimed item")
        lesson = draft.model_dump(mode="json")
        lesson.update(
            version=earlier["version"] + 1 if earlier else 1, state="DRAFT",
            expires_on=str(date.fromisoformat(state["drafted_on"])
                           + timedelta(days=draft.expires_after_days)),
        )
        out = {
            "lesson": lesson, "challenge": rows, "problems": problems,
            "status": "needs_revision" if problems else "drafted",
            "handoffs": [handoff(state, "learning_agent", draft.evidence_ids, records,
                                 next_action="HUMAN_REVIEW")],
        }
        note(state, "learning_agent", "output", out)
        return out

    graph = StateGraph(State)
    for step in (investigator, policy_analyst, challenger, learning_agent):
        graph.add_node(step.__name__, step)
    graph.add_edge(START, "investigator")
    graph.add_conditional_edges(
        "investigator",
        lambda s: END if s["status"] == "human_review" else "policy_analyst",
        ["policy_analyst", END])
    graph.add_edge("policy_analyst", "challenger")
    graph.add_edge("challenger", "learning_agent")
    graph.add_edge("learning_agent", END)
    return graph.compile(checkpointer=saver)


@contextmanager
def postgres_saver(url: str):
    with psycopg.connect(url, autocommit=True, row_factory=dict_row,
                         prepare_threshold=0) as connection:
        connection.execute(f"CREATE SCHEMA IF NOT EXISTS {GRAPH_SCHEMA}")
        connection.execute(f"SET search_path TO {GRAPH_SCHEMA}")
        saver = PostgresSaver(connection)
        saver.setup()
        yield saver


def revise_lesson(run_id: str, model, diary, saver) -> dict:
    """Ask the learning agent once more, for a draft that failed its checks."""
    graph = build_graph(model, diary, saver)
    config = {"configurable": {"thread_id": run_id}}
    saved = graph.get_state(config)
    waiting = saved.next == ("learning_agent",)  # a revision that stopped part way
    lesson = saved.values.get("lesson")
    if not waiting:
        if saved.values.get("status") != "needs_revision" or lesson["version"] >= 2:
            raise ValueError("Only a first draft that failed its checks can be revised")
        graph.update_state(config, {"status": "running"}, as_node="challenger")
    return graph.invoke(None, config, durability="sync")


def investigate_case(case: p03.Case, ticket: str, model, diary, saver,
                     *, case_id: str, run_id: str) -> dict:
    """Run, or continue, one investigation. Finished steps are never repeated."""
    graph = build_graph(model, diary, saver)
    config = {"configurable": {"thread_id": run_id}}
    saved = graph.get_state(config)
    if saved.values and not saved.next:
        return saved.values
    start = None
    if not saved.values:
        truth = p03.evaluate_now(case)
        start = {
            "case": freeze(case), "ticket": ticket, "case_id": case_id, "run_id": run_id,
            "decision": {"action": str(truth.action), "amount_paise": truth.amount_paise},
            "drafted_on": str(date.today()), "handoffs": [], "lesson": None,
            "problems": [], "status": "running",
        }
    return graph.invoke(start, config, durability="sync")
