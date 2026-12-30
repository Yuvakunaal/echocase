"""Release checks from docs/EchoCase.md sections 11, 16 and 20. Made-up data.

Uses its own database, because a real concurrent approval must actually be saved.
"""

import subprocess
import sys
import threading
import uuid
from datetime import date, timedelta
from pathlib import Path

import psycopg
import pytest
from db.seed import main as seed
from echocase_agents import lessons
from echocase_api.app import create_app
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

from tests.test_api_screens import CONTENT

ROOT = Path(__file__).resolve().parents[1]
URL = "postgresql://echocase@127.0.0.1:55432/echocase_release_test?sslmode=disable"
TABLES = ("merchants", "policies", "orders", "order_items", "shipments", "shipment_allocations",
          "carrier_events", "refunds", "replacements", "decisions")
# Which rows of each table belong to order O-104.
ONLY = {name: " AND order_id = 'O-104'"
        for name in ("orders", "order_items", "shipments", "shipment_allocations", "refunds",
                     "replacements", "decisions")}
ONLY["carrier_events"] = " AND parcel_id LIKE 'O-104-%'"


@pytest.fixture(scope="module")
def prepared():
    env = {"DATABASE_URL": URL, "PATH": "/usr/bin:/bin"}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env,
                   check=True, capture_output=True)
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", URL)
        seed()


def copy_case(shop: str) -> None:
    """A private copy of order O-104 and its decision, under a new made-up shop."""
    with psycopg.connect(URL) as db:
        for table in TABLES:
            where = "merchant_id = 'm-demo'" + ONLY.get(table, "")
            cursor = db.execute(f"SELECT * FROM {table} WHERE {where}")
            names = [c.name for c in cursor.description]
            for row in cursor.fetchall():
                values = [shop if n == "merchant_id" else Jsonb(v) if isinstance(v, dict) else v
                          for n, v in zip(names, row, strict=True)]
                db.execute(f"INSERT INTO {table} ({', '.join(names)}) VALUES "
                           f"({', '.join(['%s'] * len(names))})", values)


def get_db():
    with psycopg.connect(URL) as connection:
        yield connection


def together(*actions):
    """Run the actions at the same moment and return their results."""
    gate, results = threading.Barrier(len(actions)), [None] * len(actions)

    def run(i):
        gate.wait()
        results[i] = actions[i]()

    threads = [threading.Thread(target=run, args=(i,)) for i in range(len(actions))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    return results


def test_two_reviewers_approving_at_once_leave_one_decision(prepared):
    shop = f"m-race-{uuid.uuid4().hex[:8]}"
    copy_case(shop)
    client = TestClient(create_app(get_db, shops=(shop,)), base_url="http://127.0.0.1")
    token = client.post("/v1/login", json={"user": "reviewer"}).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    version = client.get("/v1/appeals/D-104", headers=headers).json()["version"]

    def approve(key):
        body = {"action": "approve", "reason": "Lost parcel.", "expected_version": version,
                "key": key}
        return lambda: client.post("/v1/reviews/D-104/resolve", json=body,
                                   headers=headers).status_code

    assert sorted(together(approve("one"), approve("two"))) == [201, 409]
    with psycopg.connect(URL) as db:
        found = db.execute("SELECT count(*) FROM appeal_reviews WHERE merchant_id = %s", (shop,))
        assert found.fetchone()[0] == 1


def test_two_lesson_approvals_at_once_leave_one(prepared):
    content = {**CONTENT, "version": 1, "expires_on": str(date.today() + timedelta(days=90))}
    with psycopg.connect(URL) as db:
        lesson = lessons.save_draft(db, f"T-{uuid.uuid4().hex[:8]}", content, policy_version=1,
                                    run_id="run-x", status="drafted")

    def approve():
        with psycopg.connect(URL) as db:
            try:
                lessons.decide(db, lesson.lesson_id, 1, lesson.content_hash, "owner",
                               "policy_owner", True)
                return "approved"
            except lessons.Refused:
                return "refused"

    assert sorted(together(approve, approve)) == ["approved", "refused"]


def test_other_websites_cannot_use_the_server(prepared):
    app = create_app(get_db)
    outside = TestClient(app, base_url="http://evil.example")
    assert outside.post("/v1/login", json={"user": "reviewer"}).status_code == 400
    client = TestClient(app, base_url="http://127.0.0.1")
    preflight = client.options("/v1/login", headers={
        "Origin": "http://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in preflight.headers
    for path in ("/v1/reviews/D-104/resolve", "/v1/lessons/L-07/decide"):
        assert client.post(path, json={}).status_code in (401, 422)
    for path in ("/v1/appeals", "/v1/replay", "/v1/lessons", "/v1/reports"):
        assert client.get(path).status_code == 401
    for path in ("/docs", "/openapi.json", "/.env"):
        assert client.get(path).status_code == 404
