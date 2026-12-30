"""Send one made-up sentence to Gemini and check the reply has the shape we asked for."""

import sys
from typing import Literal

from google import genai
from google.genai import types
from pydantic import BaseModel

from common import env, redact, require

MODEL = "gemini-3.1-flash-lite"
TEXT = (
    "Made-up test data: order O-104 had two parcels. The headphones parcel was "
    "delivered. The keyboard parcel was confirmed lost by the carrier."
)


class ParcelFacts(BaseModel):
    order_id: str
    headphones_status: Literal["delivered", "lost", "unknown"]
    keyboard_status: Literal["delivered", "lost", "unknown"]


def main() -> None:
    require("GEMINI_API_KEY")
    client = genai.Client(api_key=env("GEMINI_API_KEY"))
    try:
        response = client.models.generate_content(
            model=MODEL,
            contents=TEXT,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=ParcelFacts,
            ),
        )
    except Exception as error:
        sys.exit("FAIL: " + redact(f"{type(error).__name__}: {error}"))

    expected = ParcelFacts(
        order_id="O-104", headphones_status="delivered", keyboard_status="lost"
    )
    print("model:", MODEL)
    print("reply:", response.parsed)
    usage = response.usage_metadata
    print("tokens in/out:", usage.prompt_token_count, "/", usage.candidates_token_count)
    if response.parsed != expected:
        sys.exit("FAIL: reply did not match the expected facts")
    print("PASS")


if __name__ == "__main__":
    main()
