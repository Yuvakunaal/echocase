"""The web server, from docs/EchoCase.md sections 11, 12, 14 and 16. Made-up data.

Every test runs inside a transaction that is undone, so nothing is kept.
"""

import json

import psycopg
import pytest
from echocase_api.app import create_app
from fastapi.testclient import TestClient

from tests.test_agents import URL
from tests.test_history import URL as HISTORY_URL


def client_on(url):
    connection = psycopg.connect(url)

    def get_db():
        yield connection

    return TestClient(create_app(get_db), base_url="http://127.0.0.1"), connection


@pytest.fixture
def api():
    client, connection = client_on(URL)
    yield client, connection
    connection.rollback()
    connection.close()


def sign_in(client, user):
    token = client.post("/v1/login", json={"user": user}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def view(client, decision="D-104", user="reviewer"):
    return client.get(f"/v1/appeals/{decision}", headers=sign_in(client, user)).json()


def resolve(client, body, user="reviewer", decision="D-104"):
    return client.post(f"/v1/reviews/{decision}/resolve", json=body,
                       headers=sign_in(client, user))


def approve(version, key="key-1", reason="Carrier says the keyboard parcel was lost."):
    return {"action": "approve", "reason": reason, "expected_version": version, "key": key}


def test_nothing_is_shown_without_signing_in(api):
    client, _ = api
    assert client.get("/v1/appeals").status_code == 401
    assert client.get("/v1/appeals/D-104").status_code == 401
    assert client.post("/v1/login", json={"user": "admin"}).status_code == 422


def test_appeal_screen_data_separates_the_two_parcels(api):
    client, _ = api
    case = view(client)
    parcels = {p["items"][0]["product"]: p for p in case["parcels"]}
    assert parcels["headphones"]["status"] == "delivered"
    assert parcels["keyboard"]["status"] == "lost" and parcels["keyboard"]["claimed"]
    assert case["order_status"] == "delivered"
    assert case["now"]["action"] == "RECOMMEND_REVIEW"
    assert case["now"]["amount_paise"] == 799_900
    assert case["allowed_actions"] == ["approve", "reject"] and case["data"] == "MADE-UP"
    assert any("keyboard's parcel had been reported lost" in s for s in case["story"])


def test_an_approval_records_a_decision_and_moves_no_money(api):
    client, db = api
    before = db.execute("SELECT count(*) FROM refunds").fetchone()
    version = view(client)["version"]
    done = resolve(client, approve(version))
    assert done.status_code == 201 and done.json()["review"]["action"] == "approve"
    assert db.execute("SELECT count(*) FROM refunds").fetchone() == before
    assert view(client)["allowed_actions"] == []


def test_double_click_gives_one_decision_and_a_second_one_is_refused(api):
    client, db = api
    version = view(client)["version"]
    assert resolve(client, approve(version)).status_code == 201
    assert resolve(client, approve(version)).status_code == 200  # same request again
    assert resolve(client, approve(version, key="key-2")).status_code == 409
    count = db.execute("SELECT count(*) FROM appeal_reviews WHERE decision_id = 'D-104'")
    assert count.fetchone()[0] == 1


@pytest.mark.parametrize("change, status", [
    ({"reason": "  "}, 422),
    ({"expected_version": "old-version"}, 409),
    ({"action": "pay"}, 422),
    ({"action": "request_evidence"}, 400),  # the rules do not allow it for this case
])
def test_bad_requests_are_refused(api, change, status):
    client, _ = api
    body = approve(view(client)["version"]) | change
    assert resolve(client, body).status_code == status


def test_the_lesson_owner_cannot_decide_an_appeal(api):
    client, _ = api
    version = view(client)["version"]
    assert resolve(client, approve(version), user="owner").status_code == 403


def test_evidence_changed_after_opening_the_case_is_refused(api):
    client, db = api
    version = view(client)["version"]
    db.execute(
        "INSERT INTO refunds VALUES ('m-demo', 'R-LATE', 'O-104', 'L2', 1, 'pending', 100, "
        "'FAKE-REF-LATE', now())")
    refused = resolve(client, approve(version))
    assert refused.status_code == 409 and "changed" in refused.json()["detail"].lower()


def test_already_refunded_and_in_transit_offer_no_approval(api):
    client, _ = api
    assert view(client, "D-105")["allowed_actions"] == []
    assert view(client, "D-106")["allowed_actions"] == ["request_evidence"]


def test_a_case_outside_the_review_can_still_be_decided_on_screen():
    """The H37 gap: a person had nowhere to act."""
    client, connection = client_on(HISTORY_URL)
    try:
        case = view(client, "D-H37")
        assert case["needs_person"] and case["allowed_actions"] == ["approve", "reject"]
        assert view(client, "D-H38") == {"detail": "No such case"}  # another shop
    finally:
        connection.rollback()
        connection.close()


def test_no_secret_is_sent_to_the_browser(api):
    client, _ = api
    text = json.dumps(view(client)).lower()
    for word in ("postgres", "api_key", "database_url", "127.0.0.1:55432"):
        assert word not in text
