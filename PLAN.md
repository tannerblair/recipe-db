# Recipe DB — Execution Plan

How to build what `SPEC.md` describes, in order, with verification at every step. This plan is
written to be executed by a coding model working milestone by milestone.

## Ground rules for the executing model

1. **Read SPEC.md first.** It is the source of truth for behavior. This file is the source of
   truth for order, structure, and code patterns. On conflict, SPEC.md wins for *what*, this
   file wins for *how*.
2. **One milestone per session/PR.** Finish the milestone's verification checklist before
   moving on. Do not start the next milestone with the current one failing.
3. **Do not add dependencies** beyond the list in M0 without an explicit instruction from the
   owner.
4. **Do not add features** beyond SPEC.md. §9 of the spec lists explicit non-goals.
5. **Schema changes:** there is no migration tooling. During development, if the schema
   changes, delete `data/app.db` and let `create_all` rebuild it. After the owner has real
   data (M7 onward), any schema change requires a hand-written `ALTER TABLE` script and the
   owner's sign-off.
6. **Claude API code:** use the exact call pattern given in M3. Do not substitute a different
   SDK method, add retry loops, or change the structured-output mechanism.
7. **Testing:** run `pytest -q` after every milestone. Tests must pass before the milestone is
   done. Mock the Anthropic client in all tests — tests must never make network calls.

## Repository layout (target state)

```
recipe-db/
├── SPEC.md
├── PLAN.md
├── README.md                  # written in M7
├── requirements.txt           # top-level deps (unpinned)
├── requirements.lock          # pip freeze output, created in M0
├── Containerfile              # M7
├── compose.yaml               # M7 (desktop fallback)
├── deploy/
│   └── recipe-db.container    # M7 (Podman quadlet unit)
├── app/
│   ├── __init__.py
│   ├── main.py                # FastAPI app factory, router includes, startup
│   ├── config.py              # env-driven settings
│   ├── db.py                  # engine, session dependency, create_all
│   ├── models.py              # SQLModel tables (SPEC §3)
│   ├── schemas.py             # Pydantic: ParsedRecipe, ParsedIngredient (SPEC §5)
│   ├── claude.py              # scan_photos() — the only file that touches the API
│   ├── images.py              # downscale/re-encode/save helpers (SPEC §6)
│   ├── units.py               # conversion tables, normalize_unit, format_quantity (SPEC §7)
│   ├── shopping.py            # merge logic, manual-item parsing (SPEC §7, F5)
│   ├── routers/
│   │   ├── cookbooks.py
│   │   ├── recipes.py         # browse/detail/edit + scan endpoints
│   │   └── shopping.py
│   ├── templates/             # Jinja2
│   │   ├── base.html
│   │   ├── bookshelf.html
│   │   ├── cookbook_form.html
│   │   ├── cookbook_detail.html
│   │   ├── recipes_list.html
│   │   ├── recipe_detail.html
│   │   ├── recipe_form.html   # review/edit AND manual entry (F2)
│   │   ├── scan.html
│   │   └── shopping.html
│   └── static/
│       ├── style.css
│       ├── app.js
│       ├── manifest.json
│       └── icons/ (icon-192.png, icon-512.png)
├── data/                      # gitignored; SQLite + photos volume
└── tests/
    ├── conftest.py            # test app + in-memory DB + mocked claude
    ├── test_units.py
    ├── test_shopping.py
    ├── test_scan.py
    └── test_routes.py
```

Dependencies (`requirements.txt`): `fastapi`, `uvicorn[standard]`, `sqlmodel`, `jinja2`,
`python-multipart`, `anthropic`, `pillow`, `pytest`, `httpx`.
Install latest versions, then `pip freeze > requirements.lock`.

---

## M0 — Scaffold and walking skeleton

**Tasks**
1. `git init` (if not already a repo); `.gitignore` covering `data/`, `.venv/`, `__pycache__/`,
   `.pytest_cache/`.
2. Create the layout above with empty/minimal modules. `config.py` reads env vars with
   defaults: `RECIPE_MODEL=claude-opus-4-8`, `DATA_DIR=./data`, `PORT=8176`;
   `ANTHROPIC_API_KEY` is read by the SDK itself, but `config` should expose
   `api_key_present: bool` for a startup warning.
3. `main.py`: app factory, mounts `/static`, includes routers, `GET /healthz` → `{"ok": true}`,
   startup hook calls `db.create_all()` and warns (not crashes) if the API key is missing.
4. `base.html` with viewport meta, manifest link, nav bar (Bookshelf / Recipes / Scan /
   Shopping List), and a placeholder `style.css`.
5. `tests/conftest.py`: fixture building the app with a temp-dir `DATA_DIR` and an in-memory
   SQLite engine; `TestClient` fixture. One test asserting `/healthz` returns 200.

**Verify**
- `python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt`
- `pip freeze > requirements.lock`
- `uvicorn app.main:app --port 8176` then `curl -s localhost:8176/healthz` → `{"ok":true}`
- `pytest -q` passes.

## M1 — Data model, images, units

**Tasks**
1. `models.py`: all tables from SPEC §3 exactly (names, nullability, JSON columns for
   `steps`/`source_photos`). Enable WAL in `db.py` (`PRAGMA journal_mode=WAL` on connect).
2. `images.py`: `save_upload(file_bytes) -> str` — validate it decodes as an image, downscale
   long edge to ≤ 2000 px, re-encode JPEG q85, save as `photos/<uuid4>.jpg` under `DATA_DIR`,
   return the relative path. `prepare_for_api(file_bytes) -> bytes` — same downscale/encode,
   returns bytes without saving. Raise `ValueError` on non-images / > 20 MB.
3. `units.py`: `DIMENSIONS` tables and alias map from SPEC §7; `normalize_unit(s) ->
   (canonical_name, dimension, factor) | None`; `format_quantity(q, unit)` per SPEC §7.
4. Route `GET /photos/{name}` serving files from the photo dir (validate the name is a bare
   `<uuid>.jpg` — no path separators).

**Verify**
- `pytest -q`: `test_units.py` covers ≥ 12 cases including aliases ("Tablespoons" → tbsp),
  unknown units → None, fraction formatting (`0.75` → `3/4`, `1.5` → `1 1/2`, `2.0` → `2`),
  metric formatting (`1500 g` stays `1500 g`, one decimal max).
- Manual: uploading a large PNG via a scratch script produces a ≤ 2000 px JPEG in `data/photos/`.

## M2 — Cookbooks and bookshelf

**Tasks**
1. `routers/cookbooks.py`: bookshelf home (`GET /`), create form (`GET/POST /cookbooks/new`,
   multipart for the cover photo → `images.save_upload`), detail (`GET /cookbooks/{id}` —
   lists its recipes), edit, delete (recipes become unfiled per SPEC F1).
2. Templates: `bookshelf.html` (cover grid, placeholder tiles for missing covers, "Unfiled"
   pseudo-shelf when applicable), `cookbook_form.html`, `cookbook_detail.html`.
3. Mobile CSS for the grid (2 columns on phones).

**Verify**
- `pytest -q`: route tests — create cookbook (with and without cover), delete unfiles recipes.
- Manual on phone: create a cookbook photographing a real cover; bookshelf shows it.

## M3 — Scan pipeline and recipe forms (the core milestone)

**Tasks**
1. `schemas.py`: `ParsedIngredient` / `ParsedRecipe` exactly as SPEC §5.
2. `claude.py` — use this pattern verbatim (fill in the prompt per SPEC §5's prompt
   requirements):

   ```python
   import base64
   import anthropic
   from .config import settings
   from .schemas import ParsedRecipe

   _client = anthropic.Anthropic()  # key from env; module-level singleton

   EXTRACTION_PROMPT = """..."""  # per SPEC §5 prompt requirements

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
           )
       except anthropic.APIConnectionError as e:
           raise ScanError("Could not reach the Claude API. Check the network.") from e
       except anthropic.APIStatusError as e:
           raise ScanError(f"Claude API error ({e.status_code}). Try again.") from e
       if response.stop_reason == "refusal" or response.parsed_output is None:
           raise ScanError("The page could not be parsed. Enter the recipe manually.")
       return response.parsed_output
   ```
3. `scan.html`: camera file input (`accept="image/*" capture="environment"`), thumbnail strip
   of added photos, ability to add more / remove before submitting, submit via JS `fetch` to
   `POST /api/scan` (multipart) with a spinner. On success, render the review form pre-filled
   from the JSON; on `ScanError`, show the message with an "Enter manually" button.
4. `recipe_form.html` + `routers/recipes.py`: one form template used for scan review, manual
   entry (`GET /recipes/new`), and edit (`GET /recipes/{id}/edit`). Fields per SPEC F2.
   Ingredient rows and steps managed with small vanilla-JS add/remove/reorder helpers in
   `app.js`; the form posts as JSON. Saving persists the recipe + ingredient lines + tags
   (create tags on first use, lowercase) + `source_photos` (photos were already saved at scan
   time via `images.save_upload`; pass their paths through hidden fields).
5. Recipe delete endpoint (cascades ingredient lines and tag links; leaves photos on disk).

**Verify**
- `pytest -q`: `test_scan.py` mocks `claude.scan_photos` (or the SDK call) and covers: happy
  path returns parsed JSON; `ScanError` surfaces as a 502 with the message; refusal path.
  `test_routes.py` covers create-via-form, edit, delete.
- Manual on phone (needs `ANTHROPIC_API_KEY` exported): scan a real cookbook page end to end —
  photo → review form → fix a field → save → recipe visible with correct ingredients. This is
  the acceptance gate for the whole project; do not proceed until it works.

## M4 — Browse, search, detail, scaling

**Tasks**
1. `GET /recipes` with combinable query params `q`, `ingredient`, `tag`, `cookbook`
   (SPEC F3). `ingredient` uses a join against `IngredientLine.name` with `LIKE %…%`.
   Filter UI: search box with a title/ingredient toggle, tag chips.
2. `recipe_detail.html`: everything in SPEC F3 + the scaling controls from SPEC F4. Scaling is
   client-side: quantities get `data-qty` attributes; `app.js` recomputes displayed values
   with `format_quantity`-equivalent JS (reimplement the fraction formatter in JS; keep the
   Python one authoritative for copy-as-text).
3. Source-photo thumbnails linking to full size.

**Verify**
- `pytest -q`: filter combinations (title hit, ingredient hit, tag+ingredient combined, no
  results), detail 404.
- Manual: search "onion" as ingredient finds the M3 recipe; ×2 doubles displayed quantities
  with correct fractions.

## M5 — Shopping list

**Tasks**
1. `shopping.py`: `add_recipe_to_list(session, recipe_id, multiplier)` implementing the merge
   rule from SPEC §7 (same normalized name + same dimension → convert to the larger unit and
   sum; count-type requires identical unit string; None quantities never merge numerically).
   `parse_manual_item(text)` per SPEC F5.
2. `routers/shopping.py` + `shopping.html`: list page (unchecked first, checked greyed),
   endpoints — `POST /api/shopping-list/add` `{recipe_id, multiplier}`, manual add, toggle,
   clear-checked, clear-all (confirm dialog), `GET /api/shopping-list/text`.
3. "Add to shopping list" button on recipe detail passes the active multiplier; show a toast.
4. Copy-as-text modal: try `navigator.clipboard.writeText`; on failure or unavailability show
   the textarea fallback with the text pre-selected (SPEC §8 — this fallback is mandatory).

**Verify**
- `pytest -q`: `test_shopping.py` ≥ 10 cases — tbsp+cup merge to cup, g+kg merge to kg,
  clove+clove merges, clove+head does not, None-qty doesn't merge, checked items don't merge,
  manual parse of "2 lb chicken thighs" / "paper towels", text export format.
- Manual: add two recipes sharing an ingredient; verify one merged line; copy text on the
  phone via the fallback modal and paste into Notes.

## M6 — Test Mode

**Tasks**
1. Run `uvicorn app.main:app` locally (not containerized) with a real `ANTHROPIC_API_KEY`
   exported.
2. Walk through SPEC §2's four user flows end-to-end against the local dev server:
   - **Capture:** scan a real recipe photo, review, save.
   - **Browse:** bookshelf → cookbook → recipe search/filter.
   - **Cook/shop:** scale servings, add to shopping list.
   - **Shopping list:** merge check, manual add, copy-as-text.
3. Fix any bugs found. No new features — this milestone is verification only.

**Verify**
- All four flows work without errors on a real browser/phone against the local dev server.
- `pytest -q` still green.

## M7 — Polish, container, deployment

**Tasks**
1. `manifest.json` + icons (generate simple ones with Pillow: colored square, "R" glyph, 192
   and 512 px). Final CSS pass on all pages at iPhone width.
2. `Containerfile` (works for both Podman and Docker):
   ```dockerfile
   FROM python:3.12-slim
   WORKDIR /app
   COPY requirements.lock .
   RUN pip install --no-cache-dir -r requirements.lock
   COPY app/ app/
   ENV DATA_DIR=/app/data
   EXPOSE 8176
   CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8176"]
   ```
3. `deploy/recipe-db.container` — Podman quadlet for the Bazzite miniPC (primary target):
   ```ini
   [Unit]
   Description=Recipe DB

   [Container]
   Image=localhost/recipe-db:latest
   PublishPort=8176:8176
   Volume=%h/recipe-db-data:/app/data:Z
   EnvironmentFile=%h/.config/recipe-db/env

   [Service]
   Restart=always

   [Install]
   WantedBy=default.target
   ```
4. `compose.yaml` — fallback for the desktop PC: same image, same port/volume/env-file.
5. `README.md` with owner-facing instructions:
   - build: `podman build -t recipe-db .`
   - miniPC install: copy the quadlet to `~/.config/containers/systemd/`, create
     `~/.config/recipe-db/env` containing `ANTHROPIC_API_KEY=...` (and optional
     `RECIPE_MODEL=`), `systemctl --user daemon-reload && systemctl --user start recipe-db`,
     `loginctl enable-linger $USER` so it runs without an active login.
   - phone setup: browse to `http://<minipc-ip>:8176`, Share → Add to Home Screen.
   - backup: the whole state is the `recipe-db-data` volume directory — copy it.
   - model switching and rough per-scan costs (from SPEC §5).

**Verify**
- `podman build` (or `docker build`) succeeds; container serves `/healthz` with a mounted
  volume and env file.
- On the miniPC: quadlet starts, survives `systemctl --user restart`, and the phone can scan a
  recipe end to end over the LAN.
- `pytest -q` still green. Full walkthrough of SPEC §2's four user flows on the phone.

---

## Milestone summary

| #  | Deliverable                       | Gate                                      |
|----|-----------------------------------|-------------------------------------------|
| M0 | Running skeleton + tests wired    | `/healthz` + pytest green                 |
| M1 | Schema, image pipeline, unit math | unit tests green                          |
| M2 | Bookshelf CRUD                    | cookbook created from phone               |
| M3 | Scan → review → save              | **real cookbook page scanned end to end** |
| M4 | Browse/search/scale               | ingredient search + scaling verified      |
| M5 | Shopping list + merge + export    | merge tests green, copy works on phone    |
| M6 | Test Mode                         | running on local machine, all flows pass  |
| M7 | Container + quadlet + README      | running on the miniPC, all flows pass     |
