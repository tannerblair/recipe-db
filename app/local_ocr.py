import io
import re

import pytesseract
from PIL import Image

from .schemas import ParsedIngredient, ParsedRecipe
from .shopping import parse_manual_item

_STEP_MARKER_RE = re.compile(r"^\d+[.\)]\s*(.+)$")
_SERVINGS_RE = re.compile(r"serves\s*(\d+)|(\d+)\s*servings", re.IGNORECASE)
_COOK_TIME_LABEL_RE = re.compile(r"cook time:?\s*([^\n]+)", re.IGNORECASE)
_HOURS_RE = re.compile(r"(\d+)\s*hours?", re.IGNORECASE)
_MINUTES_RE = re.compile(r"(\d+)\s*min", re.IGNORECASE)


def extract_text(image_bytes: bytes) -> str:
    """OCR an image via the system Tesseract binary. No AI, no structured output --
    just whatever text Tesseract can read off the page, in roughly reading order."""
    image = Image.open(io.BytesIO(image_bytes)).convert("L")
    return pytesseract.image_to_string(image)


def _parse_servings(text: str) -> int | None:
    match = _SERVINGS_RE.search(text)
    if not match:
        return None
    return int(match.group(1) or match.group(2))


def _parse_cook_time_minutes(text: str) -> int | None:
    label_match = _COOK_TIME_LABEL_RE.search(text)
    if not label_match:
        return None
    segment = label_match.group(1)
    hours_match = _HOURS_RE.search(segment)
    minutes_match = _MINUTES_RE.search(segment)
    if not hours_match and not minutes_match:
        return None
    total = 0
    if hours_match:
        total += int(hours_match.group(1)) * 60
    if minutes_match:
        total += int(minutes_match.group(1))
    return total


def heuristic_parse(text: str) -> ParsedRecipe:
    """Best-effort, non-AI structuring of raw OCR text into a ParsedRecipe.

    This has no idea about page layout -- a two-column cookbook page (ingredients
    on the left, steps on the right) will likely come out garbled, since Tesseract's
    plain-text extraction reads roughly left-to-right, top-to-bottom without
    understanding columns. It is meant as a rough first draft, not a Claude-quality
    substitute; the scan UI always offers "Submit to AI instead" as an escalation.
    """
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    title = lines[0] if lines else ""
    servings = _parse_servings(text)
    cook_time_minutes = _parse_cook_time_minutes(text)

    ingredients: list[ParsedIngredient] = []
    steps: list[str] = []

    for line in lines[1:]:
        step_match = _STEP_MARKER_RE.match(line)
        if step_match:
            steps.append(step_match.group(1).strip())
            continue

        quantity, unit, name = parse_manual_item(line)
        if quantity is not None:
            ingredients.append(
                ParsedIngredient(quantity=quantity, unit=unit, name=name, note=None)
            )

    return ParsedRecipe(
        title=title,
        servings=servings,
        page_number=None,
        cook_time_minutes=cook_time_minutes,
        ingredients=ingredients,
        steps=steps,
        suggested_tags=[],
    )
