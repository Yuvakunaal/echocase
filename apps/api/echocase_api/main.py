"""The running server: the real local database and the built web page."""

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

from .app import create_app

ROOT = Path(__file__).resolve().parents[3]
load_dotenv(ROOT / ".env")


def get_db():
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:  # commits on success
        yield connection


app = create_app(get_db, ROOT / "apps" / "web" / "dist")
