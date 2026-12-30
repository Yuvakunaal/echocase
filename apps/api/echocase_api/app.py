"""The web server. It runs on this computer only and works from saved records.

The two logins are for the demo, not real security: there are no passwords. The server still
checks the role on every request, and the browser never receives a key or database address.
"""

import hashlib
import json
import secrets
from pathlib import Path
from typing import Literal

from db.load_case import load_case
from echocase_agents.audit import short_answer
from echocase_agents.evidence import evidence
from echocase_agents.review import replay, work_list
from fastapi import Depends, FastAPI, Header, HTTPException, Response
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator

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


def rows(db, sql: str, *args) -> list[dict]:
    cursor = db.execute(sql, args)
    names = [c.name for c in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def find_decision(db, decision_id: str) -> dict:
    found = rows(db, "SELECT d.merchant_id, d.decision_id, d.order_id, d.line_id, d.reason_code, "
                     "d.outcome, o.status AS order_status FROM decisions d "
                     "JOIN orders o USING (merchant_id, order_id) "
                     "WHERE d.decision_id = %s AND d.merchant_id = ANY(%s)",
                 decision_id, list(SHOPS))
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


def create_app(get_db, static_dir: Path | None = None) -> FastAPI:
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
        return case_view(db, find_decision(db, decision_id))

    @app.post("/v1/reviews/{decision_id}/resolve", status_code=201)
    def resolve(decision_id: str, body: Resolve, response: Response,
                user: str = Depends(signed_in), db=Depends(get_db)):
        if USERS[user][0] != "reviewer":
            raise HTTPException(403, "Only a support reviewer can decide an appeal")
        with db.transaction():  # check again and record, or do neither
            decision = find_decision(db, decision_id)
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

    if static_dir and static_dir.is_dir():
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="web")
    return app
