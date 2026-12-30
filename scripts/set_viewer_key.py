"""Save the second Meko account's key into .env. Typing is hidden; nothing is printed."""

import getpass
from pathlib import Path

from dotenv import dotenv_values, set_key

ENV = Path(__file__).resolve().parents[1] / ".env"
NAME = "MEKO_VIEWER_API_KEY"


def main() -> None:
    key = getpass.getpass("Paste the SECOND account's Meko key (nothing will show), "
                          "then press Return: ").strip()
    if len(key) < 20 or " " in key:
        raise SystemExit("That does not look like a key. Nothing was saved.")
    if key == dotenv_values(ENV).get("MEKO_API_KEY"):
        raise SystemExit("That is your FIRST account's key. Nothing was saved.")
    set_key(ENV, NAME, key, quote_mode="never")
    print(f"Saved as {NAME}. You can close this.")


if __name__ == "__main__":
    main()
