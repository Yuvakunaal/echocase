"""The three seeded orders must match fixtures/expected.json (written before the rules)."""

import json
from pathlib import Path

import psycopg
import pytest
from db.load_case import load_case
from echocase_domain.p03 import evaluate_at_decision, evaluate_now

URL = "postgresql://echocase@127.0.0.1:55432/echocase_test?sslmode=disable"
EXPECTED = Path(__file__).resolve().parents[1] / "fixtures" / "expected.json"


@pytest.mark.parametrize("case", json.loads(EXPECTED.read_text())["cases"],
                         ids=lambda c: c["decision_id"])
def test_seeded_order(case):
    with psycopg.connect(URL) as connection:
        loaded = load_case(connection, "m-demo", case["decision_id"])
    for result in (evaluate_now(loaded), evaluate_at_decision(loaded)):
        assert (result.action, result.amount_paise) == (case["action"], case["amount_paise"])
