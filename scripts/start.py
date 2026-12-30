"""Start EchoCase on this computer:  uv run python scripts/start.py

It starts the local database, loads the made-up data (safe to repeat), builds the web page
and serves it at http://127.0.0.1:8000. It listens on this computer only. Ctrl+C stops it.
It calls neither Gemini nor Meko.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "apps" / "web"
ADDRESS, PORT = "127.0.0.1", "8000"


def run(*command: str, cwd: Path = ROOT) -> None:
    if subprocess.run(command, cwd=cwd, check=False).returncode:
        sys.exit(f"This step failed: {' '.join(command[-3:])}")


def main() -> None:
    # Where the program's own modules live, for every step below.
    folders = (ROOT, ROOT / "packages" / "domain", ROOT / "apps" / "api")
    os.environ["PYTHONPATH"] = os.pathsep.join(str(f) for f in folders)
    pnpm = shutil.which("pnpm")
    if not pnpm:
        sys.exit("pnpm not found. Install Node, then run: npm install -g pnpm")
    python = sys.executable
    run(python, "scripts/local_db.py", "start")
    run(python, "-m", "alembic", "upgrade", "head")
    run(python, "db/seed.py")
    run(python, "db/seed_history.py")
    run(python, "db/seed_lesson.py")
    run(python, "scripts/review_history.py", "review")  # rules only; already done: no change
    run(pnpm, "install", "--silent", cwd=WEB)
    run(pnpm, "build", cwd=WEB)
    print(f"\nEchoCase is ready: open http://{ADDRESS}:{PORT}\n", flush=True)
    try:
        run(python, "-m", "uvicorn", "echocase_api.main:app",
            "--host", ADDRESS, "--port", PORT)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
