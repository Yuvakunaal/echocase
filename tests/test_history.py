"""Replay and audit, from docs/EchoCase.md sections 09, 16, 20 and 24, and the answer key.

All history data is made up. The expected answers were committed before the reviewer.
"""

import json
import uuid
from pathlib import Path

import psycopg
import pytest
from db.seed_history import load_history
from echocase_agents.audit import audit_case
from echocase_agents.model import FakeModel
from echocase_agents.review import run_batch, summary
from echocase_agents.workflow import HandoffError


ROOT = Path(__file__).resolve().parents[1]
KEY = json.loads((ROOT / "fixtures/history_answers.json").read_text())
NOTES = json.loads((ROOT / "fixtures/history_needs_person.json").read_text())["cases"]
SHOP = "m-history"
# Its own database, so the made-up history never mixes with the seeded orders.
URL = "postgresql://echocase@127.0.0.1:55432/echocase_history_test?sslmode=disable"


def history_url() -> str:
    """The history database with the past cases loaded, for tests in other files."""
    with psycopg.connect(URL) as connection:
        load_history(connection)
    return URL


@pytest.fixture(scope="module")
def db():
    with psycopg.connect(URL) as connection:
        load_history(connection)
        load_history(connection)  # loading again adds nothing
        yield connection


@pytest.fixture(scope="module")
def batch(db):
    batch_id = f"test-{uuid.uuid4().hex[:8]}"
    run_batch(db, batch_id, SHOP)
    return batch_id


def rows(db, batch_id) -> dict:
    found = db.execute("SELECT decision_id, data FROM review_results WHERE batch_id = %s",
                       (batch_id,)).fetchall()
    return {decision_id.removeprefix("D-"): data for decision_id, data in found}


@pytest.mark.parametrize("case", KEY["cases"], ids=lambda c: c["id"])
def test_every_case_matches_the_answer_key(db, batch, case):
    expected, row = case["expected"], rows(db, batch).get(case["id"])
    if not expected["reviewed"]:
        assert row is None or row["reviewed"] is False
        return
    assert row["reviewed"]
    assert (row["group"], row["then"]["action"], row["now"]["action"]) == (
        expected["group"], expected["then"], expected["now"])
    assert row["now"]["amount_paise"] == expected["amount_now_paise"]
    assert row["open_new_review"] == expected["open_new_review"]
    assert row["then"]["evidence_ids"] or row["then"]["action"] == "HOLD_UNLINKED"


def test_counts_add_up_and_are_labelled_made_up(db, batch):
    report = summary(db, batch)
    expected = KEY["expected_counts"]
    assert report["data"] == "MADE-UP"
    assert report["groups"] == {g: expected[g] for g in ("mistake", "correct_refusal", "unclear")}
    assert sum(report["groups"].values()) == report["reviewed"] == expected["reviewed"]
    assert report["complete"] and report["searched"] > report["reviewed"]
    # money: only current, unique, outstanding recommendations
    owed = sum(c["expected"].get("amount_now_paise", 0) for c in KEY["cases"])
    assert report["outstanding_paise"] == owed


def test_needs_a_person_notes(db, batch):
    notes = {cid: row["needs_person"] for cid, row in rows(db, batch).items()
             if row["needs_person"]}
    assert set(notes) == set(NOTES)
    for case_id, words in NOTES.items():
        assert words in notes[case_id].lower(), (case_id, notes[case_id])
    assert cause(db, batch, "H34") == "unverified" and cause(db, batch, "H01") == "verified"


def cause(db, batch_id, case_id):
    return rows(db, batch_id)[case_id]["cause"]


def test_another_shop_is_never_read(db, batch):
    assert "H38" not in rows(db, batch)
    assert "H38" not in json.dumps(rows(db, batch))


def test_review_moves_no_money(db, batch):
    def ledger():
        return db.execute("SELECT count(*), coalesce(sum(amount_paise), 0) FROM refunds").fetchone()

    before = ledger()
    run_batch(db, f"test-{uuid.uuid4().hex[:8]}", SHOP)
    assert ledger() == before


def test_stopped_batch_resumes_without_duplicates_or_rework(db):
    batch_id = f"test-{uuid.uuid4().hex[:8]}"
    assert run_batch(db, batch_id, SHOP, stop_after=10) == 10
    partial = summary(db, batch_id)
    assert not partial["complete"] and partial["done"] == 10 < partial["to_do"]
    rest = run_batch(db, batch_id, SHOP)
    assert rest == partial["to_do"] - 10 and run_batch(db, batch_id, SHOP) == 0
    runs = db.execute("SELECT run_id, count(*) FROM run_events WHERE run_id LIKE %s "
                      "AND kind = 'output' GROUP BY run_id", (f"{batch_id}-%",)).fetchall()
    assert len(runs) == partial["to_do"] and {n for _, n in runs} == {1}


def test_no_matches_shows_zero_and_the_scope(db):
    batch_id = f"test-{uuid.uuid4().hex[:8]}"
    run_batch(db, batch_id, "m-nobody")
    report = summary(db, batch_id)
    assert (report["reviewed"], report["searched"], report["shop"]) == (0, 0, "m-nobody")


def good(evidence_ids=("E-H28-P2-lost",), text="The keyboard's parcel was reported lost later."):
    return {"statements": [{"text": text, "evidence_ids": list(evidence_ids)},
                           {"text": "A person must review 7,999 rupees.",
                            "evidence_ids": ["CHECK-NOW"]}]}


def audit(db, batch_id, replies, case_id="H28"):
    return audit_case(db, batch_id, f"D-{case_id}", FakeModel({"auditor": replies}))


def test_audit_report_has_what_section_16_asks_for(db, batch):
    report = audit(db, batch, [good()])
    for part in ("MADE-UP DATA", "D-H28", f"{batch}-D-H28", "ORDER_STATUS_DELIVERED", "P-03",
                 "version 1", "E-H28-P2-lost", "Model", "Tokens", "Reviewer action",
                 "Not yet", "Gaps", "REQUEST_EVIDENCE", "RECOMMEND_REVIEW", "Meko trace"):
        assert part in report, part


def test_missing_information_is_listed(db, batch):
    report = audit(db, batch, [good(("CHECK-THEN",), "Nobody recorded the reason.")], "H34")
    assert "why the claim was refused was not recorded" in report.lower()
    assert "needs a person to check" in report.lower()


@pytest.mark.parametrize("bad", [
    good(evidence_ids=("E-INVENTED",)),
    good(evidence_ids=()),
    good(text="The shop owes 12,345 rupees."),
])
def test_unsupported_statements_get_one_repair_then_stop(db, batch, bad):
    assert "reported lost" in audit(db, batch, [bad, good()])
    model = FakeModel({"auditor": [bad]})
    with pytest.raises(HandoffError):
        audit_case(db, batch, "D-H28", model)
    assert model.roles_called() == ["auditor", "auditor"]


def plain_words(report: str) -> str:
    return report.split("## In plain words")[1].split("## Result")[0].lower()


@pytest.mark.parametrize("case_id, says, never", [
    ("H02", ["keyboard", "reported lost", "was a mistake", "₹5,999", "₹2,000"], []),
    ("H14", ["keyboard", "refusal was right", "nothing is waiting"], ["was a mistake"]),
    ("H25", ["not proven", "in transit"], ["was a mistake", "was right"]),
    ("H28", ["not proven", "after the refusal", "₹7,999"], ["was a mistake", "was right"]),
    ("H37", ["does not judge", "one parcel", "person"], ["was a mistake", "was right"]),
])
def test_the_verdict_comes_from_the_rules_not_the_ai(db, batch, case_id, says, never):
    """Seen in the first real run: the AI called unclear refusals wrong."""
    wild = good(("CHECK-NOW",), "The original refusal was a mistake and was right.")
    wild["statements"] = wild["statements"][:1]
    words = plain_words(audit(db, batch, [wild], case_id))
    for text in says:
        assert text in words, (case_id, text, words)
    for text in never:
        assert text not in words, (case_id, text, words)
    assert "original refusal was a mistake and was right" not in words


# Fixes the project owner asked for after reading the ten reports (31 December 2026).

def report_for(db, batch, case_id) -> str:
    return audit(db, batch, [good(("CHECK-NOW",), "Draft.") | {"statements": [
        {"text": "Draft.", "evidence_ids": ["CHECK-NOW"]}]}], case_id)


def cited(report: str) -> str:
    return report.split("## Evidence cited")[1].split("## How this was produced")[0]


def test_h03_says_what_was_refunded_and_when(db, batch):
    report = report_for(db, batch, "H03")
    assert "₹7,999 was refunded on 12 november 2026, after the refusal" in plain_words(report)
    assert "`R-H03-1`" in cited(report)


@pytest.mark.parametrize("case_id", ["H25", "H27"])
def test_missing_evidence_names_the_next_step(db, batch, case_id):
    words = plain_words(report_for(db, batch, case_id))
    assert "next step: ask for more evidence" in words
    assert "nothing is waiting" not in words


def test_h28_separates_then_from_later(db, batch):
    bullets = plain_words(report_for(db, batch, "H28")).splitlines()
    then = [b for b in bullets if "at the time of the refusal there was no lost scan" in b]
    later = [b for b in bullets if "later, on 10 november 2026" in b]
    assert len(then) == len(later) == 1 and then != later
    assert "reported lost" in later[0] and "reported lost" not in then[0]


def test_h32_explains_why_no_policy_version_was_applied(db, batch):
    report = report_for(db, batch, "H32")
    assert "version None" not in report
    assert "no version was applied" in report and "could not be linked to a parcel" in report


def test_h37_reads_clearly_and_says_where_to_act(db, batch):
    report = report_for(db, batch, "H37")
    assert "and not counted" not in report
    words = plain_words(report)
    for part in ("only one parcel", "no new review is opened", "needs a person to check",
                 "review_history.py review", "open d-h37 in the echocase app"):
        assert part in words, part


def test_h34_uses_plain_words(db, batch):
    words = plain_words(report_for(db, batch, "H34"))
    assert "repeated this mistake" not in words and "a reason nobody recorded" not in words
    assert "the reason for the refusal was not recorded" in words


def test_reports_say_where_a_decision_is_made_now_that_there_is_a_screen(db, batch):
    report = report_for(db, batch, "H37")
    assert "no screen" not in report.lower() and "no approve or reject screen" not in report
    assert "Reviewer action: Not yet recorded in this report" in report
