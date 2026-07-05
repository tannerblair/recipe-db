import base64

import anthropic

from .config import settings
from .schemas import ParsedRecipe

_client = anthropic.Anthropic()  # key from env; module-level singleton

EXTRACTION_PROMPT = """You are transcribing a recipe from photographed cookbook page(s).

Transcribe faithfully. Do not invent ingredients, steps, or values that are not visible in
the photo(s). If multiple photos are provided, treat them as consecutive pages of the same
recipe.

Rules:
- Convert unicode fraction characters to decimals (e.g. "½" -> 0.5, "¾" -> 0.75).
- Ingredient `name` is the ingredient itself (e.g. "yellow onion"). Put any preparation
  instruction (e.g. "finely diced", "room temperature") in `note`, not in `name`.
- `steps` should contain only the numbered/ordered cooking instructions, one per step, with
  any leading numbering stripped.
- If a cook time is printed on the page, convert it to total whole minutes in
  `cook_time_minutes` (e.g. "1 hour 15 minutes" -> 75, "40 minutes" -> 40). If only a prep time
  is printed and no cook time, leave `cook_time_minutes` null -- do not substitute prep time.
- Suggest 1 to 3 short tags describing the dish type (e.g. "soup", "dessert", "vegetarian").
- Use null for any field that is not visible on the page (e.g. a missing serving count or
  page number). Do not guess.
"""


class ScanError(Exception):
    """User-displayable scan failure."""


def scan_photos(jpeg_images: list[bytes]) -> ParsedRecipe:
    content = [
        {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/jpeg",
                "data": base64.standard_b64encode(img).decode(),
            },
        }
        for img in jpeg_images
    ]
    content.append({"type": "text", "text": EXTRACTION_PROMPT})
    try:
        response = _client.messages.parse(
            model=settings.model,
            max_tokens=16000,
            thinking={"type": "adaptive"},
            messages=[{"role": "user", "content": content}],
            output_format=ParsedRecipe,
            output_config={"effort": "medium"},
        )
    except anthropic.APIConnectionError as e:
        raise ScanError("Could not reach the Claude API. Check the network.") from e
    except anthropic.APIStatusError as e:
        raise ScanError(f"Claude API error ({e.status_code}). Try again.") from e
    except anthropic.AnthropicError as e:
        raise ScanError("Claude API error. Try again.") from e
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise ScanError("The page could not be parsed. Enter the recipe manually.")
    return response.parsed_output
