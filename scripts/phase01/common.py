"""Shared helpers for the Phase 01 access checks. Secrets are never printed."""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
NAMES = (
    "GEMINI_API_KEY",
    "MEKO_API_KEY",
    "MEKO_DATAPACK_ID",
    "MEKO_PRACTICE_DATAPACK_ID",
    "DATABASE_URL",
)

load_dotenv(ROOT / ".env")


def env(name: str) -> str:
    return os.environ.get(name, "").strip()


def require(*names: str) -> None:
    missing = [name for name in names if not env(name)]
    if missing:
        sys.exit("Missing in .env: " + ", ".join(missing))


def redact(text: str) -> str:
    """Remove secret values before anything is shown."""
    for name in NAMES:
        if env(name) and ("KEY" in name or name == "DATABASE_URL"):
            text = text.replace(env(name), f"<{name}>")
    return text


if __name__ == "__main__":
    for name in NAMES:
        print(f"{name}: {'present' if env(name) else 'missing'}")
