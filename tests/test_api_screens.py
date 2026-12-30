"""Server data for the replay, lesson, impact and report screens. Made-up data.

From docs/EchoCase.md sections 11, 12, 15 and 16, and the committed answer key.
"""

import json
import uuid
from datetime import date, timedelta
from pathlib import Path

import pytest
from echocase_agents import lessons
from echocase_agents.review import run_batch
from echocase_api.app import create_app
from fastapi.testclient import TestClient

from tests.test_api import client_on, sign_in
from tests.test_history import KEY
from tests.test_history import URL as HISTORY_URL
from tests.test_agents import URL

ROOT = Path(__file__).resolve().parents[1]
CONTENT = json.loads((ROOT / "fixtures/saved_lesson.json").read_text())["content"]


def get(client, path, user="reviewer"):
    return client.get(path, headers=sign_in(client, user))


def app_on(url, **options):
    _, connection = client_on(url)

    def get_db():
        yield connection

    return TestClient(create_app(get_db, **options), base_url="http://127.0.0.1"), connection


@pytest.fixture
def history():
    batch = f"test-{uuid.uuid4().hex[:8]}"
    client, connection = app_on(HISTORY_URL, batch=batch)
    yield client, connection, batch
    connection.rollback()
    connection.close()


@pytest.fixture
def lesson():
    client, connection = client_on(URL)
    content = {**CONTENT, "version": 1, "expires_on": str(date.today() + timedelta(days=90))}
    saved = lessons.save_draft(connection, f"T-{uuid.uuid4().hex[:8]}", content, policy_version=1,
                               run_id="run-x", status="drafted")
    yield client, saved
    connection.rollback()
    connection.close()


def test_replay_counts_match_the_answer_key(history):
    client, db, batch = history
    run_batch(db, batch, "m-history")
    data = get(client, "/v1/replay").json()
    expected = KEY["expected_counts"]
    assert data["data"] == "MADE-UP" and data["available"]
    assert data["groups"] == {g: expected[g] for g in ("mistake", "correct_refusal", "unclear")}
    assert data["reviewed"] == expected["reviewed"] == 34 and data["searched"] == 39
    assert data["done"] == data["to_do"] == len(data["rows"]) == 36
    assert data["outstanding_paise"] == 8_448_800
    assert sum(bool(r["needs_person"]) for r in data["rows"]) == 8


def test_a_stopped_batch_says_how_much_is_left(history):
    client, db, batch = history
    run_batch(db, batch, "m-history", stop_after=17)
    data = get(client, "/v1/replay").json()
    assert (data["done"], data["to_do"], data["complete"]) == (17, 36, False)


def test_no_batch_is_reported_as_missing_not_as_zero(history):
    client, _, _ = history
    assert get(client, "/v1/replay").json() == {"available": False}


def decide(client, saved, user, **change):
    body = {"version": saved.version, "content_hash": saved.content_hash, "approve": True}
    return client.post(f"/v1/lessons/{saved.lesson_id}/decide", json=body | change,
                       headers=sign_in(client, user))


def shown(client, saved, user="owner"):
    found = get(client, "/v1/lessons", user).json()
    return next(x for x in found if x["lesson_id"] == saved.lesson_id)


def test_a_lesson_shows_its_limits_and_the_tricky_examples(lesson):
    client, saved = lesson
    view = shown(client, saved)
    assert view["approval"] is None and view["can_decide"]
    assert view["exclusions"] and view["expires_on"] and view["rule"]
    tried = {row["variant"]: row for row in view["examples"]}
    assert tried["original"]["lesson_applies"]
    for name in ("already_refunded", "replacement_open", "carrier_conflict"):
        assert tried[name]["lesson_applies"] is False
    assert shown(client, saved, "reviewer")["can_decide"] is False


def test_only_the_lesson_owner_can_approve_the_exact_text(lesson):
    client, saved = lesson
    assert decide(client, saved, "reviewer").status_code == 403
    assert decide(client, saved, "owner", content_hash="something-else").status_code == 409
    assert decide(client, saved, "owner").status_code == 201
    assert decide(client, saved, "owner").status_code == 409  # one decision per version
    view = shown(client, saved)
    assert view["approval"]["approved"] and not view["can_decide"]
    assert view["published"] is False  # approving on screen publishes nothing


def test_reports_are_listed_and_only_report_files_can_be_read():
    client, connection = client_on(URL)
    try:
        listed = get(client, "/v1/reports").json()
        assert len(listed) == 10 and "H02" in [r["case"] for r in listed]
        assert "MADE-UP" in get(client, "/v1/reports/H02").json()["markdown"]
        for bad in ("H99", "..%2F..%2F.env", "%2E%2E"):
            assert get(client, f"/v1/reports/{bad}").status_code == 404
        assert client.get("/v1/reports/H02").status_code == 401
    finally:
        connection.close()
