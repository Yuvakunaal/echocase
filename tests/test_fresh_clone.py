"""What a stranger with a fresh clone meets: no saved runs, no Meko records, any locale.

Uses temporary databases that each test creates and removes. No Gemini or Meko calls.
"""

import json
import os
import re
import subprocess
import sys
import uuid
from contextlib import contextmanager
from pathlib import Path

import psycopg
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import export_traces  # noqa: E402
import local_db  # noqa: E402
import transfer  # noqa: E402


@contextmanager
def empty_database():
    """A database with nothing in it, not even tables."""
    name = f"echocase_tmp_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(local_db.url("postgres"), autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
        try:
            yield local_db.url(name)
        finally:
            admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)')


def prepare(url: str) -> subprocess.CompletedProcess:
    env = os.environ | {"DATABASE_URL": url}
    return subprocess.run([sys.executable, "scripts/transfer.py", "prepare"], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=120)


def test_prepare_works_with_no_tables_and_no_earlier_run():
    with empty_database() as url:
        done = prepare(url)
        assert done.returncode == 0, done.stdout + done.stderr
        assert "check code:" in done.stdout and "Meko calls: 0" in done.stdout
        again = prepare(url)
        assert again.returncode == 0 and again.stdout.count("check code:") == 1


def test_prepare_uses_your_own_latest_drafted_run():
    saved = json.loads((ROOT / "fixtures" / "saved_lesson.json").read_text())
    lesson = {**saved["content"], "title": "A lesson from this computer's own run"}
    with empty_database() as url:
        assert prepare(url).returncode == 0  # creates the tables
        with psycopg.connect(url) as db:
            db.execute("TRUNCATE lessons CASCADE")
            steps = [("policy_analyst", {"policy": {"policy_version": 1}}),
                     ("learning_agent", {"lesson": lesson, "status": "drafted"})]
            for number, (role, payload) in enumerate(steps, 1):
                db.execute(
                    "INSERT INTO run_events (case_id, run_id, sequence, role, kind, payload) "
                    "VALUES ('case-x', 'my-own-run', %s, %s, 'output', %s)",
                    (number, role, json.dumps(payload)))
        done = prepare(url)
        assert lesson["title"] in done.stdout, done.stdout + done.stderr


def test_check_explains_itself_when_there_is_no_saved_draft(monkeypatch, tmp_path):
    monkeypatch.setattr(transfer, "DRAFT_FILE", tmp_path / "missing.json")
    log: list[str] = []
    with pytest.raises(SystemExit, match="record_to_meko.py"):
        transfer.check(None, log)
    assert log == []


def test_no_run_memory_or_conversation_id_is_written_into_the_programs():
    pattern = re.compile(r"run-[0-9a-f]{8}|\b[0-9a-f]{32}\b|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-")
    found = [f"{path.name}: {match}" for folder in ("scripts", "apps/api", "db")
             for path in (ROOT / folder).rglob("*.py")
             for match in pattern.findall(path.read_text())]
    assert found == []


@pytest.mark.parametrize("installed, chosen", [
    ({"C", "POSIX", "en_US.UTF-8"}, "en_US.UTF-8"),
    ({"C", "POSIX", "C.utf8"}, "C.utf8"),
    ({"C", "POSIX", "de_DE.UTF-8"}, "C"),
    (set(), "C"),
])
def test_the_database_uses_a_locale_this_computer_has(installed, chosen):
    assert local_db.pick_locale(installed) == chosen


TRACES = ("investigation-D-104", "second-account-O-104", "second-account-O-105")


@pytest.mark.parametrize("name", TRACES)
def test_the_agent_traces_name_each_role_and_what_decided(name):
    text = (ROOT / "docs" / "traces" / f"{name}.json").read_text()
    trace = json.loads(text)
    assert trace["data"] == "MADE-UP" and trace["events"]
    roles = {event["role"] for event in trace["events"]}
    assert set(trace["roles"]) == roles
    if name.startswith("investigation"):
        assert roles == {"investigator", "policy_analyst", "challenger", "learning_agent"}
        assert trace["roles"]["challenger"] == {"used": "rules only", "gemini_requests_saved": 0}
        assert trace["roles"]["investigator"]["gemini_requests_saved"] >= 1
    else:
        assert roles == {"fresh_agent"}
        assert trace["roles"]["fresh_agent"]["used"].startswith("rules decide")
    assert all(event["by"] for event in trace["events"])
    assert not export_traces.PRIVATE_TEXT.search(text)


def test_exporting_hides_ids_addresses_and_keys():
    dirty = {"a": "mail me@example.com", "b": "c" * 32, "c": "/Users/someone/x",
             "d": "3ce6f59a-46c6-4e97-8e5a-d345ddbad146", "e": "AIza" + "x" * 35,
             "f": "postgresql://u:p@host/db", "keep": "E-O-104-2-lost costs 7999"}
    clean = export_traces.redact(dirty)
    assert clean["keep"] == dirty["keep"]
    assert not export_traces.PRIVATE_TEXT.search(json.dumps(clean))
    assert all("<removed>" in clean[k] for k in "abcdef")


def test_the_draft_note_written_to_meko_is_what_check_looks_for(monkeypatch, tmp_path):
    monkeypatch.setattr(transfer, "DRAFT_FILE", tmp_path / "draft.json")
    transfer.save_draft_ids({"results": [{"id": "note-1"}]}, "talk-1", "agent-1")
    assert transfer.saved_draft() == ("note-1", "talk-1", "agent-1")
    with pytest.raises(RuntimeError):
        transfer.save_draft_ids({"results": []}, "talk-1", "agent-1")
