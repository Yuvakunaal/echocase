"""Run policy P-03 on the three seeded orders and print what it decides. No AI."""

import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "packages" / "domain")]

from db.load_case import load_case  # noqa: E402
from echocase_domain.p03 import evaluate_at_decision, evaluate_now, rupees  # noqa: E402

load_dotenv(ROOT / ".env")
with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
    for decision_id in ("D-104", "D-105", "D-106"):
        case = load_case(connection, "m-demo", decision_id)
        now, then = evaluate_now(case), evaluate_at_decision(case)
        print(f"{case.order_id} | {now.action} | {rupees(now.amount_paise)} | rule {now.rule}")
        print(f"  why: {now.explanation}")
        print(f"  on the original date: {then.action}, rule {then.rule}")
        print(f"  evidence: {', '.join(now.evidence_ids)}")
