"""Prepare the test databases and run every test:  uv run python scripts/test.py

Uses only this computer and made-up data. It calls neither Gemini nor Meko.
"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(*command: str, database: str = "") -> None:
    folders = (ROOT, ROOT / "packages" / "domain", ROOT / "apps" / "api")
    env = os.environ | {"PYTHONPATH": os.pathsep.join(str(f) for f in folders)}
    if database:
        env["DATABASE_URL"] = f"postgresql://echocase@127.0.0.1:55432/{database}?sslmode=disable"
    if subprocess.run([sys.executable, *command], cwd=ROOT, env=env, check=False).returncode:
        sys.exit(f"This step failed: {' '.join(command)}")


def main() -> None:
    run("scripts/local_db.py", "start")
    for name in ("echocase_test", "echocase_history_test", "echocase_release_test"):
        run("-m", "alembic", "upgrade", "head", database=name)
    run("db/seed.py", database="echocase_test")
    run("-m", "pytest", "-q")


if __name__ == "__main__":
    main()
