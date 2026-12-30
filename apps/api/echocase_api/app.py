"""The web server. It runs on this computer only and works from saved records.

The two logins are for the demo, not real security: there are no passwords. The server still
checks the role on every request, and the browser never receives a key or database address.
"""

import hashlib
import json
import secrets
from pathlib import Path
from typing import Literal

from echocase_agents import lessons
from echocase_agents.audit import short_answer
from echocase_agents.challenge import run_challenges
from echocase_agents.contracts import LessonDraft
from echocase_agents.evidence import evidence
from echocase_agents.review import replay, summary, work_list
from fastapi import Depends, FastAPI, Header, HTTPException, Response
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator

from db.load_case import load_case

from .investigations import CASE, Investigator

REPORTS = Path(__file__).resolve().parents[3] / "docs" / "reports"
SHOPS = ("m-demo", "m-history")  # the made-up shops this demo may read
USERS = {"reviewer": ("reviewer", "Support reviewer"), "owner": ("policy_owner", "Lesson owner")}


class Login(BaseModel):
    user: Literal["reviewer", "owner"]


class Resolve(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["approve", "reject", "request_evidence"]
    reason: str = Field(max_length=500)
    expected_version: str
    key: str = Field(min_length=1, max_length=80)

    @field_validator("reason")
    @classmethod
    def needs_words(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Please write a reason")
        return value.strip()


class LessonDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int
    content_hash: str
    approve: bool


class Confirm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: Literal[True]  # the reader has seen what it costs


def rows(db, sql: str, *args) -> list[dict]:
    cursor = db.execute(sql, args)
    names = [c.name for c in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def find_decision(db, decision_id: str, shops: tuple[str, ...] = SHOPS) -> dict:
    found = rows(db, "SELECT d.merchant_id, d.decision_id, d.order_id, d.line_id, d.reason_code, "
                     "d.outcome, o.status AS order_status FROM decisions d "
                     "JOIN orders o USING (merchant_id, order_id) "
                     "WHERE d.decision_id = %s AND d.merchant_id = ANY(%s)",
                 decision_id, list(shops))
    if not found or found[0]["outcome"] != "denied":
        raise HTTPException(404, "No such case")
    return found[0]


def parcel_status(events: list) -> str:
    seen = {e.status for e in events}
    if {"lost", "delivered"} <= seen:
        return "conflict"
    return next((s for s in ("lost", "delivered", "in_transit") if s in seen), "no_scan")


def allowed(action: str, review) -> list[str]:
    if review:
        return []
    return {"RECOMMEND_REVIEW": ["approve", "reject"],
            "REQUEST_EVIDENCE": ["request_evidence"]}.get(action, [])


def case_view(db, decision: dict) -> dict:
    shop, decision_id = decision["merchant_id"], decision["decision_id"]
    case = load_case(db, shop, decision_id)
    items = {r["line_id"]: r for r in rows(
        db, "SELECT line_id, product, quantity, allocated_paid_paise FROM order_items "
            "WHERE merchant_id = %s AND order_id = %s ORDER BY line_id", shop,
        decision["order_id"])}
    item = next((w for w in work_list(db, shop) if w["decision_id"] == decision_id),
                {"decision_id": decision_id, "reason_code": decision["reason_code"],
                 "why_outside": None})
    result = replay(db, shop, item)
    product = items[case.line_id]["product"]
    story = [text for text, ids in short_answer(result, case, evidence(case), product)
             if ids != ["CHECK-NOW"]]

    parcels = []
    for number, parcel_id in enumerate(sorted({a.parcel_id for a in case.allocations}), 1):
        events = [e for e in case.events if e.parcel_id == parcel_id]
        inside = [a for a in case.allocations if a.parcel_id == parcel_id]
        parcels.append({
            "parcel_id": parcel_id, "number": number, "status": parcel_status(events),
            "claimed": any(a.line_id == case.line_id for a in inside),
            "items": [{"product": items[a.line_id]["product"], "units": a.quantity}
                      for a in inside],
            "events": [{"id": e.source_event_id, "status": e.status,
                        "at": e.received_at.isoformat(),
                        "after_refusal": e.received_at >= case.decided_at} for e in events],
        })
    review = rows(db, "SELECT action, reason, reviewer, amount_paise, decided_at "
                      "FROM appeal_reviews WHERE merchant_id = %s AND decision_id = %s",
                  shop, decision_id)
    review = review[0] | {"decided_at": review[0]["decided_at"].isoformat()} if review else None
    records = json.dumps(evidence(case), sort_keys=True, default=str)
    version = hashlib.sha256((records + json.dumps(result["now"])).encode()).hexdigest()[:16]
    return {
        "data": "MADE-UP", "decision_id": decision_id, "order_id": decision["order_id"],
        "order_status": decision["order_status"], "product": product,
        "paid_paise": items[case.line_id]["allocated_paid_paise"],
        "refused_at": case.decided_at.isoformat(), "reason_code": decision["reason_code"],
        "parcels": parcels, "story": story,
        "refunds": [{"id": r.idempotency_key, "status": r.status,
                     "amount_paise": r.amount_paise} for r in case.refunds],
        "then": result["then"], "now": result["now"], "group": result["group"],
        "needs_person": result["needs_person"], "version": version, "review": review,
        "allowed_actions": allowed(result["now"]["action"], review),
    }


def replay_view(db, batch: str) -> dict:
    """Saved results only. A batch that was never run is "not available", not zero."""
    if not db.execute("SELECT 1 FROM review_batches WHERE batch_id = %s", (batch,)).fetchone():
        return {"available": False}
    found = rows(db, "SELECT r.decision_id, r.data, i.product, a.action AS decided "
                     "FROM review_results r JOIN review_batches b USING (batch_id) "
                     "JOIN order_items i ON (i.merchant_id, i.order_id, i.line_id) = "
                     "(b.merchant_id, r.order_id, r.line_id) "
                     "LEFT JOIN appeal_reviews a ON (a.merchant_id, a.decision_id) = "
                     "(b.merchant_id, r.decision_id) "
                     "WHERE r.batch_id = %s ORDER BY r.decision_id", batch)
    listed = [{
        "decision_id": r["decision_id"], "product": r["product"], "group": r["data"]["group"],
        "then": r["data"]["then"]["action"], "now": r["data"]["now"]["action"],
        "amount_paise": r["data"]["now"]["amount_paise"],
        "needs_person": r["data"]["needs_person"],
        "open_new_review": r["data"]["open_new_review"], "decided": r["decided"],
    } for r in found]
    counts = summary(db, batch)
    keep = ("data", "batch", "searched", "to_do", "done", "complete", "reviewed", "groups",
            "outstanding_paise")
    return {k: counts[k] for k in keep} | {"available": True, "rows": listed}


def lesson_view(db, lesson_id: str, version: int, role: str) -> dict:
    lesson = lessons.find(db, lesson_id, version)
    approval = rows(db, "SELECT approver, approved, decided_at FROM lesson_approvals "
                        "WHERE lesson_id = %s AND version = %s", lesson_id, version)
    approval = approval[0] | {"decided_at": approval[0]["decided_at"].isoformat()} \
        if approval else None
    published = db.execute("SELECT 1 FROM lesson_outbox WHERE lesson_id = %s AND version = %s "
                           "AND state = 'verified'", (lesson_id, version)).fetchone()
    draft = LessonDraft.model_validate(
        {k: v for k, v in lesson.content.items() if k in LessonDraft.model_fields})
    source = load_case(db, "m-demo", "D-104")  # the case the lesson came from
    return {
        "data": "MADE-UP", "lesson_id": lesson_id, "version": version,
        "content_hash": lesson.content_hash, "title": draft.title, "rule": draft.rule,
        "policy": draft.applies_to_policy, "exclusions": list(draft.exclusions),
        "several_parcels_only": draft.requires_multiple_parcels,
        "expires_on": lesson.content["expires_on"], "approval": approval,
        "unusable": lessons.why_unusable(db, lesson_id, version), "published": bool(published),
        "can_decide": role == "policy_owner" and approval is None,
        "examples": run_challenges(source, draft),
    }


def create_app(get_db, static_dir: Path | None = None, batch: str = "history-1",
               shops: tuple[str, ...] = SHOPS,
               investigator: Investigator | None = None) -> FastAPI:
    investigator = investigator or Investigator(connect=None, saver=None, make_model=None)
    app = FastAPI(title="EchoCase", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    sessions: dict[str, str] = {}

    def signed_in(authorization: str = Header("")) -> str:
        user = sessions.get(authorization.removeprefix("Bearer "))
        if not user:
            raise HTTPException(401, "Please sign in")
        return user

    @app.post("/v1/login")
    def login(body: Login):
        token = secrets.token_urlsafe(24)
        sessions[token] = body.user
        role, name = USERS[body.user]
        return {"token": token, "role": role, "name": name}

    @app.get("/v1/appeals")
    def appeals(user: str = Depends(signed_in), db=Depends(get_db)):
        found = rows(db, "SELECT decision_id FROM decisions WHERE merchant_id = 'm-demo' "
                         "AND outcome = 'denied' ORDER BY decision_id")
        views = [case_view(db, find_decision(db, r["decision_id"])) for r in found]
        keep = ("decision_id", "order_id", "product", "refused_at", "now", "review",
                "allowed_actions")
        return [{k: v[k] for k in keep} for v in views]

    @app.get("/v1/appeals/{decision_id}")
    def appeal(decision_id: str, user: str = Depends(signed_in), db=Depends(get_db)):
        return case_view(db, find_decision(db, decision_id, shops))

    def investigable(db, decision_id: str) -> str:
        decision = find_decision(db, decision_id, shops)
        if decision_id != CASE:
            raise HTTPException(404, "An investigation can only be run for case D-104")
        return decision["merchant_id"]

    @app.get("/v1/appeals/{decision_id}/investigation")
    def investigation(decision_id: str, user: str = Depends(signed_in), db=Depends(get_db)):
        return investigator.view(db, investigable(db, decision_id))

    @app.post("/v1/appeals/{decision_id}/investigation", status_code=202)
    def investigate(decision_id: str, body: Confirm, user: str = Depends(signed_in),
                    db=Depends(get_db)):
        if USERS[user][0] != "reviewer":
            raise HTTPException(403, "Only a support reviewer can run an investigation")
        shop = investigable(db, decision_id)
        if not investigator.make_model:
            raise HTTPException(503, investigator.view(db, shop)["why_not"])
        if not investigator.start(shop):
            raise HTTPException(409, "An investigation is already running")
        return investigator.view(db, shop)

    @app.post("/v1/reviews/{decision_id}/resolve", status_code=201)
    def resolve(decision_id: str, body: Resolve, response: Response,
                user: str = Depends(signed_in), db=Depends(get_db)):
        if USERS[user][0] != "reviewer":
            raise HTTPException(403, "Only a support reviewer can decide an appeal")
        with db.transaction():  # check again and record, or do neither
            decision = find_decision(db, decision_id, shops)
            db.execute("SELECT 1 FROM decisions WHERE merchant_id = %s AND decision_id = %s "
                       "FOR UPDATE", (decision["merchant_id"], decision_id))
            done = rows(db, "SELECT request_key FROM appeal_reviews WHERE merchant_id = %s "
                            "AND decision_id = %s", decision["merchant_id"], decision_id)
            view = case_view(db, decision)
            if done:
                if done[0]["request_key"] != body.key:
                    raise HTTPException(409, "This case already has a decision")
                response.status_code = 200
                return view
            if view["version"] != body.expected_version:
                raise HTTPException(409, "The records have changed. Please look at the case again")
            if body.action not in view["allowed_actions"]:
                raise HTTPException(400, "The rules do not allow that action for this case")
            db.execute(
                "INSERT INTO appeal_reviews (merchant_id, decision_id, action, reason, reviewer, "
                "case_version, amount_paise, request_key) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (decision["merchant_id"], decision_id, body.action, body.reason,
                 USERS[user][1], view["version"], view["now"]["amount_paise"], body.key))
            return case_view(db, decision)

    @app.get("/v1/replay")
    def replayed(user: str = Depends(signed_in), db=Depends(get_db)):
        return replay_view(db, batch)

    @app.get("/v1/lessons")
    def lesson_list(user: str = Depends(signed_in), db=Depends(get_db)):
        latest = rows(db, "SELECT lesson_id, max(version) AS version FROM lessons "
                          "GROUP BY lesson_id ORDER BY lesson_id")
        return [lesson_view(db, r["lesson_id"], r["version"], USERS[user][0]) for r in latest]

    @app.post("/v1/lessons/{lesson_id}/decide", status_code=201)
    def decide_lesson(lesson_id: str, body: LessonDecision, user: str = Depends(signed_in),
                      db=Depends(get_db)):
        role, name = USERS[user]
        if role != "policy_owner":
            raise HTTPException(403, "Only the lesson owner can approve a lesson")
        try:
            lessons.decide(db, lesson_id, body.version, body.content_hash, name, role,
                           body.approve)
        except lessons.Refused as refused:
            raise HTTPException(409, str(refused)) from refused
        return lesson_view(db, lesson_id, body.version, role)

    def report_files() -> dict[str, Path]:
        return {path.stem: path for path in sorted(REPORTS.glob("*.md"))}

    @app.get("/v1/reports")
    def reports(user: str = Depends(signed_in)):
        return [{"case": case} for case in report_files()]

    @app.get("/v1/reports/{case}")
    def report(case: str, user: str = Depends(signed_in)):
        path = report_files().get(case)  # only names that are in the folder
        if not path:
            raise HTTPException(404, "No such report")
        return {"case": case, "markdown": path.read_text()}

    if static_dir and static_dir.is_dir():
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="web")
    return app
