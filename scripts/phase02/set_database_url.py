"""Save the database address into .env without showing it.

Run it yourself in a Terminal. What you type at the hidden prompts is not displayed.
"""

import sys
from getpass import getpass
from pathlib import Path
from urllib.parse import quote

from dotenv import set_key

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def ask(label: str, default: str = "") -> str:
    hint = f" [press Return for {default}]" if default else ""
    return input(f"{label}{hint}: ").strip() or default


def build_url(host: str, port: str, database: str, user: str, password: str) -> str:
    return (
        f"postgresql://{quote(user, safe='')}:{quote(password, safe='')}"
        f"@{host}:{port}/{quote(database, safe='')}?sslmode=require"
    )


def main() -> None:
    if not sys.stdin.isatty():
        sys.exit("Please run this yourself in a Terminal window.")
    prompt = "Paste the full connection string OR just the endpoint address (hidden): "
    first = getpass(prompt).strip()
    if not first:
        sys.exit("Nothing entered. Nothing saved.")
    if first.startswith(("postgres://", "postgresql://")):
        url = first
    else:
        host, _, port = first.partition(":")
        port = port or ask("Port number", "5433")
        database = ask("Database name", "yugabyte")
        user = ask("User name", "cloud_admin")
        password = getpass("Password (hidden): ")
        if not password:
            sys.exit("No password entered. Nothing saved.")
        url = build_url(host, port, database, user, password)
    set_key(ENV_FILE, "DATABASE_URL", url)
    print("Saved DATABASE_URL in .env. It was not displayed.")


if __name__ == "__main__":
    main()
