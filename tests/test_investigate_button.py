"""The "Run investigation" button, as agreed: asks first, shows each step, makes a new draft
only, never retries, never shows the key. Pretend AI, made-up data, no Gemini or Meko calls.

A run saves its steps for real, so this uses the release test database.
"""

import threading
import time
import uuid

import psycopg
from echocase_agents.model import FakeModel
from echocase_agents.workflow import postgres_saver
from echocase_api.app import create_app
from echocase_api.investigations import Investigator
from fastapi.testclient import TestClient

from tests.test_agents import INVESTIGATION, LESSON, POLICY
from tests.test_release import URL, copy_case, get_db, prepared  # noqa: F401

KEY = "made-up-secret-key"


def renamed(shop_reply: dict) -> dict:
    """The pretend replies, citing the record names of the seeded order O-104."""
    ids = {"E-S-1-delivered": "O-104-P1:delivered", "E-S-2-lost": "O-104-P2:lost"}
    return {**shop_reply, "evidence_ids": [ids.get(i, i) for i in shop_reply["evidence_ids"]]}


def replies(**changes) -> FakeModel:
    with psycopg.connect(URL) as db:
        found = db.execute("SELECT source_event_id FROM carrier_events WHERE merchant_id = "
                           "'m-demo' AND parcel_id LIKE 'O-104-%' ORDER BY 1").fetchall()
    scans = [r[0] for r in found]
    lost = [s for s in scans if "lost" in s.lower()] or scans
    cite = ["ORDER-STATUS", *lost]
    return FakeModel({
        "investigator": [{**INVESTIGATION, "evidence_ids": cite}],
        "policy_analyst": [POLICY],
        "learning_agent": [{**LESSON, "evidence_ids": cite}],
    } | changes)


def site(model, shop=None):
    """A server for one private copy of the case. model=None means no key is set up."""
    shop = shop or f"m-run-{uuid.uuid4().hex[:8]}"
    copy_case(shop)
    investigator = Investigator(
        connect=lambda: psycopg.connect(URL), saver=lambda: postgres_saver(URL),
        make_model=(lambda: model) if model else None, secrets=(KEY,))
    app = create_app(get_db, shops=(shop,), investigator=investigator)
    return TestClient(app, base_url="http://127.0.0.1")


def sign_in(client, user="reviewer"):
    token = client.post("/v1/login", json={"user": user}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def look(client, user="reviewer"):
    return client.get("/v1/appeals/D-104/investigation", headers=sign_in(client, user)).json()


def start(client, user="reviewer", body=None, case="D-104"):
    return client.post(f"/v1/appeals/{case}/investigation", headers=sign_in(client, user),
                       json={"confirm": True} if body is None else body)


def finish(client) -> dict:
    for _ in range(200):
        run = look(client)["run"]
        if run["state"] != "running":
            return run
        time.sleep(0.05)
    raise AssertionError("The run never finished")


def count(table: str) -> int:
    with psycopg.connect(URL) as db:
        return db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def test_it_asks_first_and_says_what_it_costs(prepared):  # noqa: F811
    model = replies()
    client = site(model)
    before = look(client)
    assert (before["requests_normal"], before["requests_max"]) == (3, 6)
    assert before["can_start"] and before["run"] is None
    assert start(client, body={}).status_code == 422
    assert start(client, body={"confirm": False}).status_code == 422
    assert model.calls == []


def test_a_run_shows_each_step_and_saves_a_draft_only(prepared):  # noqa: F811
    model = replies()
    client = site(model)
    lessons, decisions = count("lessons"), count("appeal_reviews")
    assert start(client).status_code == 202
    run = finish(client)
    assert run["state"] == "finished", run["error"]
    assert [s["role"] for s in run["steps"]] == [
        "investigator", "policy_analyst", "challenger", "learning_agent"]
    assert all(s["done"] for s in run["steps"])
    assert run["requests_used"] == 3
    assert run["result"]["status"] == "drafted"
    assert run["result"]["lesson"]["title"] == LESSON["title"]
    assert run["result"]["amount_paise"] == 799_900  # from the rules, not the AI
    assert (count("lessons"), count("appeal_reviews")) == (lessons, decisions)


def test_an_unsure_investigator_stops_after_one_request(prepared):  # noqa: F811
    unsure = {**INVESTIGATION, "mistake": "UNCERTAIN", "uncertain": True,
              "evidence_ids": ["ORDER-STATUS"]}
    model = replies(investigator=[unsure])
    client = site(model)
    start(client)
    run = finish(client)
    assert run["requests_used"] == 1 and run["result"]["status"] == "human_review"
    assert [s["done"] for s in run["steps"]] == [True, False, False, False]
    assert run["result"]["lesson"] is None


def test_a_failure_is_shown_without_the_key_and_is_not_retried(prepared):  # noqa: F811
    class Broken:
        name, calls = "broken", 0

        def generate(self, role, prompt, schema):
            self.calls += 1
            raise RuntimeError(f"503 busy, key {KEY}")

    model = Broken()
    client = site(model)
    start(client)
    run = finish(client)
    assert run["state"] == "failed" and "503 busy" in run["error"]
    assert KEY not in str(look(client))
    assert model.calls == 1 and run["requests_used"] == 1 and run["result"] is None


def test_only_one_run_at_a_time(prepared):  # noqa: F811
    release = threading.Event()

    class Slow:
        name = "slow"

        def __init__(self):
            self.inner = replies()

        def generate(self, *args):
            release.wait(10)
            return self.inner.generate(*args)

    client = site(Slow())
    assert start(client).status_code == 202
    assert start(client).status_code == 409
    assert not look(client)["can_start"]
    release.set()
    assert finish(client)["state"] == "finished"


def test_who_may_start_it_and_on_which_case(prepared):  # noqa: F811
    model = replies()
    client = site(model)
    assert client.post("/v1/appeals/D-104/investigation",
                       json={"confirm": True}).status_code == 401
    assert start(client, user="owner").status_code == 403
    assert start(client, case="D-105").status_code == 404
    assert model.calls == []


def test_without_a_key_it_says_so_and_does_not_pretend(prepared):  # noqa: F811
    client = site(None)
    state = look(client)
    assert not state["can_start"] and "GEMINI_API_KEY" in state["why_not"]
    assert start(client).status_code == 503
    assert look(client)["run"] is None
