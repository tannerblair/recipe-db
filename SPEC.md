# Recipe DB — Specification

A self-hosted web app for photographing recipes out of cookbooks, storing them as structured
data, and building a weekly shopping list. Single user, personal use, accessed from an iPhone
browser over the home network. Runs as a container on an always-on home machine.

This document says **what** to build. `PLAN.md` says **how and in what order**.

---

## 1. Background and decisions already made

These decisions are settled. Do not re-litigate them.

| Decision | Choice | Why |
|---|---|---|
| Platform | Web app (server + mobile browser), not a native iOS app | Free Apple accounts require re-signing the app every 7 days; a LAN web app is free forever |
| Backend | Python 3.12+, FastAPI, SQLite (via SQLModel), Jinja2 templates, vanilla JS | Owner is a Python user; no build tooling; easy for smaller models to maintain |
| Recipe parsing | Photo sent directly to the Claude API (vision + structured output) | Handles messy cookbook layouts far better than OCR + heuristics |
| Apple Reminders | **Not integrated.** The app keeps its own shopping list with a "copy as text" export | Owner's choice; avoids storing iCloud credentials |
| Hosting | Container image. Primary target: Bazzite miniPC via Podman + quadlet. Fallback: desktop PC via docker-compose | Bazzite is immutable Fedora; containers are the idiomatic deployment there |
| Access | HTTP over the LAN, no TLS, no auth in v1 | Home network, single user. Note the secure-context caveats in §8 |
| iPhone UX | Mobile-first pages + web app manifest so "Add to Home Screen" gives an app-like icon/launch | No service worker / offline support needed |

## 2. Core user flows

1. **Capture:** open the app on the phone → "Scan recipe" → camera opens → photograph the
   cookbook page (multiple photos allowed for multi-page recipes) → server sends photo(s) to
   Claude → a pre-filled, editable review form appears (title, servings, ingredients, steps,
   tags, cookbook) → user fixes any mistakes → Save.
2. **Browse:** a **bookshelf** home screen shows cookbook covers in a grid. Tapping a cookbook
   lists its recipes. A global recipe list supports full-text title search, **search by
   ingredient**, and tag filtering.
3. **Cook / shop:** the recipe detail page shows ingredients and steps, a serving-size scaler,
   and an "Add to shopping list" button that adds the (scaled) ingredients.
4. **Shopping list:** one flat list. Quantities from multiple recipes **merge** when the
   ingredient and unit are compatible. Items can be checked off, added manually, and the whole
   list can be copied as plain text (to paste into Apple Reminders or anywhere else).

## 3. Data model

SQLite database, SQLModel ORM. `id` fields are auto-increment integer primary keys.
All tables get `created_at` (UTC datetime, default now).

### Cookbook
| Field | Type | Notes |
|---|---|---|
| title | str | required |
| author | str \| None | |
| cover_image | str \| None | relative path under the photo store |

### Recipe
| Field | Type | Notes |
|---|---|---|
| cookbook_id | int \| None FK | None = "Unfiled" shelf (magazine clippings, etc.) |
| title | str | required |
| servings | int \| None | base serving count for scaling |
| page_number | int \| None | page in the cookbook |
| steps | JSON list[str] | ordered instructions |
| source_photos | JSON list[str] | relative paths of the original page photos |
| notes | str \| None | free text |

### IngredientLine
| Field | Type | Notes |
|---|---|---|
| recipe_id | int FK | cascade delete with recipe |
| position | int | display order |
| quantity | float \| None | None for "to taste" style lines |
| unit | str \| None | freeform as parsed (e.g. "cup", "g", "clove"); normalized only at shopping-list time |
| name | str | e.g. "yellow onion" |
| note | str \| None | e.g. "finely diced" |

### Tag / RecipeTag
`Tag(name str unique)`, `RecipeTag(recipe_id FK, tag_id FK)` — many-to-many.
Tag names are stored lowercase.

### ShoppingListItem
| Field | Type | Notes |
|---|---|---|
| name | str | display name |
| normalized_name | str | lowercase/trimmed, used for merging |
| quantity | float \| None | |
| unit | str \| None | canonical unit after merging (see §7) |
| checked | bool | default false |
| source | str | "recipe" or "manual" |

### Photo storage
Photos live on disk under `data/photos/` with UUID4 filenames (`.jpg`); the DB stores relative
paths. Uploads are re-encoded to JPEG via Pillow (strips EXIF, bounds size). The `data/`
directory (SQLite file + photos) is the container volume — backing it up backs up everything.

## 4. Functional requirements

### F1 — Cookbooks & bookshelf
- Home page = bookshelf: grid of cookbook cover images (title/author overlay or below).
  A cookbook with no cover shows a generated placeholder (solid color + title text).
- Create cookbook: title, author, optional cover photo taken with the camera or uploaded.
- Edit / delete cookbook (deleting a cookbook moves its recipes to "Unfiled", it does NOT
  delete recipes).
- An "Unfiled" pseudo-shelf appears on the bookshelf iff unfiled recipes exist.

### F2 — Recipe capture (scan)
- Scan page: `<input type="file" accept="image/*" capture="environment">` opens the iPhone
  camera directly. User can add more photos before submitting (multi-page recipes).
- Submit → server downscales images (§6), calls Claude, returns structured JSON.
- **Review/edit screen (required step):** pre-filled form with title, servings, page number,
  cookbook selector, tag input, an editable ingredient table (qty / unit / name / note; rows
  addable/removable/reorderable), and an editable ordered step list. Nothing is saved until the
  user confirms here.
- On any parse failure (API error, refusal, unparseable output) show the error and drop the
  user into the same form empty (= manual entry) so the recipe can still be typed in.
- Manual entry: the same form is reachable directly via "Add manually" — no photo required.
- The original photos are stored with the recipe and viewable from the recipe detail page.

### F3 — Browse & search
- `/recipes` list with combinable filters:
  - `q=` — case-insensitive substring match on recipe title
  - `ingredient=` — case-insensitive substring match against `IngredientLine.name`
  - `tag=` — exact tag match
  - `cookbook=` — cookbook id
- Recipe detail page: title, cookbook + page, tags, servings, ingredients, steps, notes,
  source photo thumbnails (tap to view full size), edit and delete actions.
- Edit reuses the review/edit form pre-filled from the DB.

### F4 — Serving scaling
- On the recipe detail page: buttons `×½ ×1 ×1½ ×2` plus a free-form target-servings input
  (enabled when the recipe has a base `servings` value; multiplier = target / base).
- Scaling multiplies displayed quantities client-side (JS). Quantities render per §7 fraction
  rules. Lines with `quantity=None` are shown unchanged.
- The active multiplier is passed to "Add to shopping list".

### F5 — Shopping list
- "Add to shopping list" posts `{recipe_id, multiplier}`; server adds each ingredient line
  (quantity × multiplier), merging per §7.
- List page: unchecked items first, checked items greyed at the bottom. Tap to toggle.
- Manual add: single text input parsed leniently — leading `<number> <unit>` if present, rest
  is the name (e.g. "2 lb chicken thighs", "paper towels").
- "Clear checked" button; "Clear all" with confirm.
- **Copy as text:** produces one line per unchecked item, `Name — quantity unit` (quantity
  formatted per §7, omitted when None). Uses `navigator.clipboard` when available; because the
  app runs on plain HTTP the mandatory fallback is a modal `<textarea>` with the text
  pre-selected and a "select all" button (see §8).

## 5. Claude API integration

- **SDK:** official `anthropic` Python package. API key from env var `ANTHROPIC_API_KEY`
  (never in code or the DB). Client created once at startup.
- **Model:** env var `RECIPE_MODEL`, default `claude-opus-4-8`. Rough per-scan cost at
  default settings (~2.5K input + ~1.5K output tokens): Opus 4.8 ($5/$25 per MTok) ≈ $0.05;
  `claude-sonnet-5` ($3/$15) ≈ $0.03; `claude-haiku-4-5` ($1/$5) ≈ $0.01. The owner can
  switch models by env var alone; no code change.
- **Request shape:** one `client.messages.parse()` call per scan with all page photos as
  base64 JPEG image blocks followed by one text block containing the extraction prompt;
  `max_tokens=16000`, `thinking={"type": "adaptive"}`, and `output_format=` a Pydantic model
  (structured outputs — guarantees parseable JSON). Exact code is given in PLAN.md M3; do not
  improvise a different call pattern.
- **Extraction schema (Pydantic):**
  ```
  ParsedIngredient: quantity: float|None, unit: str|None, name: str, note: str|None
  ParsedRecipe: title: str, servings: int|None, page_number: int|None,
                ingredients: list[ParsedIngredient], steps: list[str],
                suggested_tags: list[str]
  ```
- **Prompt requirements:** instruct the model to transcribe faithfully (no invented
  ingredients), convert unicode fractions (½ → 0.5), put prep instructions in `note` not
  `name`, keep `steps` as the numbered instructions only, suggest 1–3 tags from the dish type,
  and use `null` for anything not visible on the page.
- **Error handling:** check `response.stop_reason` — on `"refusal"` or when `parsed_output`
  is None, return a clear error to the UI (which falls back to manual entry). Catch
  `anthropic.APIStatusError` / `APIConnectionError` and surface a human-readable message.
  Never retry in a loop more than the SDK's built-in retries.

## 6. Image handling

- Before the API call: downscale so the long edge ≤ 2000 px, re-encode JPEG quality 85
  (Pillow). This keeps image tokens bounded while staying readable for dense cookbook text.
- Stored copies (source photos, covers): same downscale, saved under `data/photos/`.
- Reject non-image uploads and files > 20 MB with a 400.

## 7. Units, merging, and number formatting

### Canonical units and conversion table
Dimension groups (merge is only possible within one group):

- **Volume** (canonical: ml): tsp=4.929, tbsp=14.787, cup=236.588, "fl oz"=29.574,
  pint=473.176, quart=946.353, l=1000, ml=1
- **Mass** (canonical: g): g=1, kg=1000, oz=28.35, lb=453.592
- **Count/other:** `unit is None` or any string not in the tables above ("clove", "can",
  "slice", "bunch"…). These merge only when the unit strings match exactly after
  lowercase/trim.

Accept common aliases when normalizing units: teaspoon(s)/tsp, tablespoon(s)/tbsp/T,
cup(s)/c, gram(s)/g, kilogram(s)/kg, ounce(s)/oz, pound(s)/lb/lbs, liter(s)/litre(s)/l,
milliliter(s)/ml.

### Merge rule (shopping list)
Two items merge iff `normalized_name` matches exactly (lowercase, trimmed, internal whitespace
collapsed) AND their units are in the same dimension group (or both count-type with identical
unit string). The merged quantity is expressed in the **larger unit involved**, e.g.
2 tbsp + 1 cup → 1.125 cup. If either quantity is None, do not merge numerically — keep two
lines. Merging happens at insert time; checked items never merge with new ones (uncheck ≠
merge either — keep it simple).

### Number formatting (display + copy-as-text)
- Metric units (g, kg, ml, l): round to 1 decimal, strip trailing `.0`.
- Imperial/volume/count: render as mixed fractions to the nearest ⅛ (e.g. `1 1/2`, `3/4`,
  `2 1/8`); values that round to a whole number render as integers. Provide this as one pure
  function `format_quantity(q: float, unit: str|None) -> str` with unit tests.

## 8. Non-functional requirements

- **Mobile-first UI.** Single plain CSS file, no framework. Large tap targets, bottom-of-page
  primary actions, viewport meta tag. Must look acceptable on desktop but iPhone Safari is the
  design target.
- **PWA-lite:** `manifest.json` (name, icons 192/512, `display: standalone`, theme color) so
  Add to Home Screen works. **No service worker** — the app is useless offline anyway, and
  service workers require HTTPS.
- **Secure-context caveats (app runs on plain LAN HTTP):**
  - Camera capture MUST use `<input type="file" capture>` (works on HTTP). Do NOT use
    `getUserMedia` (requires HTTPS).
  - `navigator.clipboard` is unavailable on HTTP → the copy-as-text fallback modal in F5 is
    mandatory, not optional.
- **Server:** uvicorn, port 8176, bind 0.0.0.0. All state under `/app/data` (volume).
  SQLite opened with WAL mode.
- **No auth in v1.** The only secret on the server is the Anthropic API key, passed as a
  container env var.
- **Tests:** pytest. Pure-logic modules (unit conversion, merging, quantity formatting,
  manual-item parsing) need thorough unit tests. API routes get happy-path tests via
  FastAPI's TestClient with the Claude client mocked. No browser/E2E tests.

## 9. Out of scope (v1)

Do not build any of these, even if they seem easy:
- Apple Reminders / CalDAV / Shortcuts integration
- Multi-user support, auth, HTTPS
- Offline support / service worker
- Recipe import from URLs or other apps; export formats other than copy-as-text
- Nutrition data, meal planning, pantry inventory
- Editing photos (crop/rotate) in-app
- DB migrations tooling (schema is greenfield; see PLAN.md ground rules)
