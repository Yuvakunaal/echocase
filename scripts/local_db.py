"""Run EchoCase's own local database, kept in .pgdata inside the project.

  uv run python scripts/local_db.py start   (safe to run again)
  uv run python scripts/local_db.py stop

It listens on this computer only and uses no password, so keep only made-up data in it.
"""

import shutil
import subprocess
import sys
from pathlib import Path

import psycopg
from dotenv import dotenv_values, set_key

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / ".pgdata"
PORT = 55432
USER = "echocase"
DATABASES = ("echocase", "echocase_test", "echocase_history_test",
             "echocase_release_test")


# en_US if this computer has it; otherwise another UTF-8 locale, or the one every system has.
LOCALES = ("en_US.UTF-8", "en_US.utf8", "C.UTF-8", "C.utf8")


def pick_locale(installed: set[str]) -> str:
    return next((name for name in LOCALES if name in installed), "C")


def installed_locales() -> set[str]:
    try:
        done = subprocess.run(["locale", "-a"], capture_output=True, text=True, check=False)
    except OSError:
        return set()
    return set(done.stdout.split())


def url(database: str) -> str:
    return f"postgresql://{USER}@127.0.0.1:{PORT}/{database}?sslmode=disable"


def pg(tool: str, *args: str) -> int:
    path = shutil.which(tool)
    if not path:
        sys.exit(f"'{tool}' not found. Install PostgreSQL 14 or newer first.")
    env = {"LC_ALL": pick_locale(installed_locales()), "PATH": f"{Path(path).parent}:/usr/bin:/bin"}
    return subprocess.run([path, *args], env=env, check=False).returncode


def start() -> None:
    if not (DATA / "PG_VERSION").exists():
        if pg("initdb", "-D", str(DATA), "-U", USER, "-A", "trust", "-E", "UTF8"):
            sys.exit("Could not create the database folder.")
    if pg("pg_ctl", "-D", str(DATA), "status") != 0:
        options = f"-p {PORT} -c listen_addresses=127.0.0.1 -c unix_socket_directories=''"
        log = str(DATA / "server.log")
        if pg("pg_ctl", "-D", str(DATA), "-o", options, "-l", log, "-w", "start"):
            sys.exit(f"Could not start. See {log}")
    with psycopg.connect(url("postgres"), autocommit=True) as connection:
        for name in DATABASES:
            exists = connection.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s", (name,)
            ).fetchone()
            if not exists:
                connection.execute(f'CREATE DATABASE "{name}"')
                print("created database", name)
    env_file = ROOT / ".env"
    if not dotenv_values(env_file).get("DATABASE_URL"):
        set_key(env_file, "DATABASE_URL", url("echocase"))
        print("Added DATABASE_URL to .env")
    print("Database is running on this computer, port", PORT)


if __name__ == "__main__":
    if sys.argv[1:] == ["start"]:
        start()
    elif sys.argv[1:] == ["stop"]:
        sys.exit(pg("pg_ctl", "-D", str(DATA), "-w", "stop"))
    else:
        sys.exit(__doc__)
