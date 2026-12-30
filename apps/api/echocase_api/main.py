"""The running server: the real local database and the built web page."""

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from echocase_agents.model import GeminiModel
from echocase_agents.workflow import postgres_saver

from .app import create_app
from .investigations import MOST, Investigator

ROOT = Path(__file__).resolve().parents[3]
load_dotenv(ROOT / ".env")


def get_db():
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:  # commits on success
        yield connection


def investigator() -> Investigator:
    key = os.environ.get("GEMINI_API_KEY", "")  # stays on the server
    return Investigator(
        connect=lambda: psycopg.connect(os.environ["DATABASE_URL"]),
        saver=lambda: postgres_saver(os.environ["DATABASE_URL"]),
        make_model=(lambda: GeminiModel(key, MOST)) if key else None,
        secrets=(key,))


app = create_app(get_db, ROOT / "apps" / "web" / "dist", investigator=investigator())
