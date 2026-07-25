import base64

import anthropic

from .config import settings
from .diets import DIET_SLUGS
from .schemas import ParsedRecipe
from .tags import ALL_SUGGESTED_TAGS, TAG_VOCABULARY

_client = anthropic.Anthropic()  # key from env; module-level singleton


def _render_tag_vocabulary() -> str:
    lines = []
    for category, tags in TAG_VOCABULARY.items():
        lines.append(f"  {category}: {', '.join(tags)}")
    return "\n".join(lines)


def _build_extraction_prompt(existing_tags: list[str] | None = None) -> str:
    prompt = f"""You are transcribing a recipe from photographed cookbook page(s).

Transcribe faithfully. Do not invent ingredients, steps, or values that are not visible in
the photo(s). If multiple photos are provided, treat them as consecutive pages of the same
recipe.

Rules:
- Convert unicode fraction characters to decimals (e.g. "½" -> 0.5, "¾" -> 0.75).
- Ingredient `name` is the ingredient itself (e.g. "yellow onion"). Put any preparation
  instruction (e.g. "finely diced", "room temperature") in `note`, not in `name`.
- `steps` should contain only the numbered/ordered cooking instructions, one per step, with
  any leading numbering stripped.
- `notes` captures supplementary prose printed with the recipe that is neither an ingredient
  nor a numbered step -- e.g. the headnote/introduction, the author's tips, make-ahead or
  storage instructions, serving suggestions, or variations. Transcribe it faithfully into a
  single string (separate multiple such passages with a blank line). Do NOT move ingredient
  prep or cooking-step text into `notes`, and do not invent commentary -- if the page has no
  such text, use null.
- If a cook time is printed on the page, convert it to total whole minutes in
  `cook_time_minutes` (e.g. "1 hour 15 minutes" -> 75, "40 minutes" -> 40). If only a prep time
  is printed and no cook time, leave `cook_time_minutes` null -- do not substitute prep time.
- `suggested_tags` is a classification, not transcription: choose tags from your understanding
  of the dish (title, ingredients, method) -- the tag word does not need to appear anywhere on
  the page. Suggest 2 to 6 tags chosen ONLY from the vocabulary below or from the user's
  existing tags (if provided); never invent a tag name outside those. Aim to always include a
  meal type, plus a cuisine/flavor tag when identifiable (e.g. a salsa recipe is "Mexican" and
  likely "Spicy" even though the page never prints those words).

  Tag vocabulary, by category:
{_render_tag_vocabulary()}
- For `diets`, consider these five diets: {", ".join(sorted(DIET_SLUGS))}. Include an entry for
  a diet ONLY when the printed ingredient list clearly supports compatibility -- be conservative,
  these are allergy-adjacent claims, and when uncertain, omit the diet entirely rather than
  guess. Set `modified: true` on an entry ONLY when the page itself prints a substitution note
  that makes the recipe compatible (and in that case the base entry should still reflect the
  now-compatible diet). Vegan implies vegetarian and dairy_free -- include those implied entries
  too when a recipe qualifies as vegan. The user reviews every guess before saving, so it is fine
  to leave `diets` empty when the page doesn't make compatibility clear.
- Use null for any transcribed field that is not visible on the page (e.g. a missing serving
  count or page number). Do not guess transcribed values. (`suggested_tags` and `diets` are
  judgment calls governed by their rules above, not transcription.)
"""
    if existing_tags:
        vocab_lower = {t.lower() for t in ALL_SUGGESTED_TAGS}
        seen: set[str] = set()
        deduped = []
        for tag in existing_tags:
            key = tag.lower()
            if key in vocab_lower or key in seen:
                continue
            seen.add(key)
            deduped.append(tag)
        if deduped:
            prompt += (
                "\nThe user's existing tags -- prefer these when applicable: "
                f"{', '.join(deduped)}\n"
            )
    return prompt


class ScanError(Exception):
    """User-displayable scan failure."""


def scan_photos(jpeg_images: list[bytes], existing_tags: list[str] | None = None) -> ParsedRecipe:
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
    content.append({"type": "text", "text": _build_extraction_prompt(existing_tags)})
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
