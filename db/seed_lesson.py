"""Load the saved lesson so the lesson screen has one. It is NOT approved by loading it."""

import json
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from echocase_agents import lessons

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    load_dotenv(ROOT / ".env")
    saved = json.loads((ROOT / "fixtures/saved_lesson.json").read_text())
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        if db.execute("SELECT 1 FROM lessons WHERE lesson_id = %s",
                      (saved["lesson_id"],)).fetchone():
            return  # this computer already has it; leave it and its approval alone
        lessons.save_draft(db, saved["lesson_id"], saved["content"],
                           policy_version=saved["policy_version"], run_id=saved["run_id"],
                           status="drafted")


if __name__ == "__main__":
    main()
