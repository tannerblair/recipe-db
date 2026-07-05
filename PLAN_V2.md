# Recipe DB — v2 Feature Plan

`SPEC.md`/`PLAN.md` describe v1 (M0–M7, shipped). This document plans a second phase of
owner-requested features that go beyond v1's scope — including one explicit reversal of a v1
non-goal (image crop/rotate, see M10). Same house style as `PLAN.md`: milestones with Tasks and
Verify, one milestone per session, `pytest -q` green before moving on.

## Decisions already made (resolved via clarifying questions, do not re-litigate)

- **Cooking Mode** does *not* associate ingredients/tools with individual steps. No per-step
  tagging, no "tools" concept. It's a one-step-at-a-time swipeable view with a toggle to show/hide
  the full ingredient list without losing your place. Much simpler than the original ask implied.
- ~~**Local image processing** means real OCR + heuristic field-splitting...~~ **Built, tried,
  and removed** — see M13.
- **Ratings**: overall and taste are 1–5 stars. Effort is a 5-point *named* ordinal scale —
  Low / Medium-Low / Medium / Medium-High / High — not stars (effort isn't a "more is better"
  metric, so a labeled control reads better than a star count).
- Recipes also get a **cook time** field.
- **Import** always merges (matches cookbooks/tags by name, skips exact-duplicate recipes,
  remaps IDs) — never a destructive replace. Two servers' exports can be combined freely.

## Assumptions I'm making (flag if wrong, otherwise treated as settled)

- Ratings are stored as three plain nullable columns on `Recipe` (`overall_rating`,
  `taste_rating` as `int|None` 1–5; `effort_rating` also stored as `int|None` 1–5 internally for
  consistent sorting, just *displayed* via the 5 named labels instead of stars), not a separate
  table — fine for a single-user app with 1:1 cardinality.
- Cook time is stored as `cook_time_minutes: int | None` — a single integer, not a free-text
  field — so it can be displayed formatted (e.g. "40 min", "1h 15m") and, later, sorted/filtered
  on if ever wanted. The cookbook page scanned back in M3 literally printed "COOK TIME: 40
  MINUTES," so this is also worth extracting during scan, not just manual entry (see M9 tasks).
- Export excludes `ShoppingListItem` (it's ephemeral/server-local, not "recipe data").
- Crop/rotate: the client defines a crop rectangle + rotation angle over the *original* saved
  photo; a server endpoint executes the actual crop/rotate via Pillow (keeps all real image
  processing in one place, matching the existing `images.py` pattern, rather than shipping
  cropped/re-encoded bytes from the browser).
- List/thumbnail view preference and dark/light/system preference are both client-side only
  (`localStorage`), no new DB fields, no server round-trip — reasonable for a single-user app.

## Milestone order and why

Simple/independent features first (de-risk, build momentum), thumbnail infra before the view
toggle that depends on it, export/import last so its format only has to be defined once, after
every other schema change in this phase has landed. (Local OCR was also meant to go before
export/import for the same reason — moot now that it's removed, see M13.)

| # | Feature | Depends on |
|---|---|---|
| M8 | Dark/Light/System mode | — |
| M9 | Recipe ratings + cook time | — |
| M10 | Image crop/rotate + recipe thumbnail | — |
| M11 | List/thumbnail view toggle | M10 |
| M12 | Cooking Mode | — |
| M13 | ~~Local (OCR) vs AI processing toggle~~ — removed after trying it | — |
| M14 | Export/Import | all of the above (schema must be final) |

---

## M8 — Dark / Light / System mode

**Tasks**
1. Convert `style.css`'s hard-coded colors to CSS custom properties in `:root` (`--bg`, `--fg`,
   `--card-bg`, `--border`, `--btn-primary-bg`, etc.).
2. Add a `prefers-color-scheme: dark` media query overriding those variables, plus a
   `:root[data-theme="dark"]` / `:root[data-theme="light"]` override that wins regardless of
   system preference (system default when no override is stored).
3. A toggle (Light → Dark → System) somewhere in the top bar, persisted to `localStorage`
   (`theme-preference`), applied via a small inline `<script>` in `<head>` (before CSS paints, to
   avoid a flash of the wrong theme) plus a live update on toggle.
4. Spot-check contrast in dark mode for buttons, tag chips, the shopping-list modal, and the
   toast — these were only ever designed against a light background.

**Verify**
- Manual on phone: cycle Light/Dark/System, confirm no flash-of-wrong-theme on reload, confirm
  System mode tracks the OS setting.
- `pytest -q` still green (no backend changes).

## M9 — Recipe ratings + cook time

**Tasks**
1. `models.py`: add `overall_rating`, `taste_rating` (`int | None`, 1–5), `effort_rating`
   (`int | None`, 1–5, but see UI note below), and `cook_time_minutes` (`int | None`) to `Recipe`.
2. `_recipe_form_fields.html` + `app.js`: tap-to-rate star widgets for overall/taste; a 5-option
   labeled segmented control for effort (Low / Medium-Low / Medium / Medium-High / High) instead
   of stars; a plain numeric minutes input for cook time.
3. `recipe_detail.html`: display overall/taste as filled/outline stars, effort as its text label,
   and cook time formatted (`"40 min"` under an hour, `"1h 15m"` at or above).
4. `schemas.py`/`claude.py`: add `cook_time_minutes: int | None` to `ParsedRecipe`; update
   `EXTRACTION_PROMPT` to convert any printed cook time to total minutes (e.g. "1 hour 15
   minutes" → 75), `null` if not visible. (Ratings are never scanned — they're always
   user-entered after the fact, so no schema change needed for those three.)
5. `POST /api/recipes` / `PUT /api/recipes/{id}`: accept and persist all four new fields.

**Verify**
- `pytest -q`: create/edit a recipe with ratings + cook time, confirm persisted; confirm `None`
  (unrated / unset) round-trips correctly; mock a scan response including `cook_time_minutes`
  and confirm it flows through to the save payload.
- Manual: rate a recipe and set its cook time on phone, reload, confirm both stuck.

## M10 — Image crop/rotate + recipe thumbnail

**This reverses SPEC.md §9's "Editing photos (crop/rotate) in-app" non-goal — noted, not
re-litigated, since it's explicitly requested now.**

**Tasks**
1. `images.py`: add `crop_and_rotate(source_path, box: tuple[int,int,int,int], angle: int) ->
   str` — Pillow crop + rotate (90° increments to start; free rotation is a nice-to-have, not
   required), re-encode JPEG q85, save as a new `photos/<uuid4>.jpg`, return the relative path.
2. A crop/rotate UI: `<canvas>`-based drag-to-crop rectangle + rotate buttons, vanilla JS, no
   new dependency. Applies to cookbook covers and to any recipe source photo being set as the
   thumbnail.
3. `models.py`: add `thumbnail: str | None` to `Recipe` (same relative-path convention as
   `cover_image`/`source_photos`).
4. New endpoint (e.g. `POST /api/photos/crop`) accepting `{source_path, box, angle, target}`
   (`target` = `cookbook_cover` | `recipe_thumbnail`) — calls `crop_and_rotate`, then updates the
   relevant `Cookbook.cover_image` or `Recipe.thumbnail`.
5. "Set as thumbnail" action reachable from the recipe edit form's existing source-photo
   thumbnails.

**Verify**
- `pytest -q`: `crop_and_rotate` produces correctly sized/rotated output for known inputs
  (e.g. rotate 90° swaps width/height); the crop endpoint persists `thumbnail`/`cover_image`
  correctly.
- Manual: crop a cookbook cover and a recipe thumbnail on phone, confirm the result looks right
  and survives a reload.

## M11 — List/thumbnail view toggle

**Depends on M10** (needs `Recipe.thumbnail` to exist).

**Tasks**
1. `recipes_list.html` + `app.js`: a List/Thumbnail toggle, persisted via `localStorage`
   (no server round-trip — single-user app).
2. Thumbnail view: card grid showing `recipe.thumbnail`, falling back to a generated
   color+title placeholder (reuse the existing `cover_hue` pattern from the bookshelf) when unset.
3. List view: today's existing plain list, unchanged.

**Verify**
- Manual: toggle views on phone, confirm the thumbnail grid shows correct images/placeholders
  and the preference survives navigation/reload.

## M12 — Cooking Mode

**Tasks**
1. `GET /recipes/{id}/cook`: new route/template. Shows one step at a time; step index tracked
   client-side (JS state, optionally reflected in a URL fragment so back/forward work).
2. Navigation: swipe left/right (touch events with a distance threshold) plus on-screen
   Prev/Next buttons as the non-touch/desktop fallback.
3. A toggle button reveals/hides the full ingredient list (today's existing `ingredient_lines`,
   unchanged data) without leaving the current step or losing position when toggled.
4. Large step text and large tap targets — this needs to be usable one-handed, at arm's length,
   with messy hands.
5. Clear way to exit back to the recipe detail page.

**Verify**
- Manual: open Cooking Mode on a real recipe on phone, swipe through every step, toggle the
  ingredient panel open/closed mid-recipe without losing step position, confirm readability at
  arm's length.
- `pytest -q`: route renders 200 for a real recipe, 404 for a missing one.

## M13 — Local (OCR) vs AI processing toggle — REMOVED

Built (pytesseract + system tesseract, `local_ocr.py` heuristic parsing, `/api/scan-local` +
`/api/scan-escalate`, the scan-page Local/AI toggle) and verified working — real Tesseract OCR on
a synthetic recipe image extracted nearly everything correctly, and the "Submit to AI" escalation
against the live Claude API worked and clearly demonstrated the intended quality gap. Owner
feedback after using it: **"trash... worse than worthless."** Reverted wholesale via
`git revert` (commit `fd315da`, reverting `669beab`) rather than fixed — this wasn't a bug to
patch, the feature itself wasn't wanted once tried. Not re-attempting in a different form; if a
non-AI scan path is ever wanted again, revisit from scratch rather than resurrecting this
implementation.

## M14 — Export/Import

**Goes last — the export format should only need to be defined once, after every schema change
above has landed.**

**Tasks**
1. `GET /api/export`: a zip archive — `data.json` (every `Cookbook`, `Recipe`,
   `IngredientLine`, `Tag`/`RecipeTag`, including ratings, cook time, and thumbnail paths;
   excludes `ShoppingListItem`) plus a `photos/` folder with every referenced photo file.
2. `POST /api/import`: accepts an archive in the same format.
   - Cookbooks/Tags: match by name, reuse if found, else create.
   - Recipes: match by `(title, cookbook)`; skip if an identical one already exists, else insert
     as new with remapped `cookbook_id`/tag links.
   - Photos: copied in under fresh UUIDs (collision-proof by construction); `source_photos`/
     `thumbnail`/`cover_image` paths remapped to match.
3. A minimal settings page (new — nothing like it exists yet) exposing Export (download) and
   Import (file upload), with a dry-run summary ("N cookbooks, M recipes will be added") before
   committing.

**Verify**
- `pytest -q`: export → import into a second empty DB reproduces the same data; import a
  modified export containing one exact-duplicate recipe and one genuinely new one — confirm the
  duplicate is skipped and the new one is added; confirm photos survive the round trip.
- Manual: export from the dev server, import into a fresh local DB, confirm cookbooks, recipes,
  photos, ratings, and thumbnails all appear correctly.

## M15 — Material Design 3 redesign (retroactive note)

Not in the original plan — added after M14 shipped, once the owner wanted to move on to
aesthetics. Relaxes SPEC.md §8's "single plain CSS file, no framework" only in spirit (still a
single hand-written CSS file, no JS framework/build step added) rather than adopting Google's
actual Material Web Components, which would have meant rearchitecting every interactive piece of
vanilla JS built across M0–M14 around Lit/shadow-DOM custom elements — judged too high-risk for
the payoff.

**What changed:**
- Full MD3 color-role token system (primary/secondary/tertiary/error/surface, each with "on-X"
  and light/dark variants), generated from the existing brand green (`#2a6f4f`) as the seed via
  Google's own `@material/material-color-utilities` `themeFromSourceColor` — run once as a
  one-off Node script (not a runtime or project dependency) to get the algorithmically-correct
  palette rather than a hand-guessed approximation. Wired through the same `prefers-color-scheme`
  / `data-theme` override mechanism from M8.
- MD3 shape scale, elevation levels, and component patterns (filled/outlined buttons, outlined
  text fields, chips, cards, list items, dialogs, snackbar) applied to every existing template's
  markup via CSS only — no template rewrites beyond `base.html`.
- Desktop experience per MD3's own responsive nav guidance: bottom navigation bar below 600px
  width (unchanged interaction, restyled), switching to a persistent left navigation rail above
  600px, with `.content` gaining a centered max-width. Single shared nav markup in `base.html`;
  the mobile/desktop switch is pure CSS, no JS or duplicated markup.
- Regenerated the manifest icons and `theme_color` to match the new primary tone.

**Verify**
- `pytest -q` still green (106 passed) — confirms `request.url.path`-based active-nav-item
  logic didn't break any route.
- Structural check via an isolated dev server: every page 200s, active nav-item/icon-button
  highlighting confirmed correct per route, CSS token/media-query presence confirmed, brace-
  balance sanity check on the full stylesheet.
- Visual judgment (does it actually look clean/cohesive, mobile and desktop, light and dark) is
  the owner's to make — this environment has no working screenshot/browser-automation path (see
  memory), so this wasn't confirmed visually before handing off.

## M16 — Add additional photos to an existing recipe

Not in the original plan — added after M15 shipped, once the owner wanted one more feature: a way
to attach more source photos to a recipe after initial scan/entry (e.g. a photo taken later, or a
missed page).

**What changed:**
- New `POST /api/photos/upload` endpoint (`app/routers/recipes.py`) — accepts a single
  multipart file, saves it via the existing `images.save_upload()` (same path/UUID convention as
  scan uploads), returns `{"path": "photos/<uuid>.jpg"}`. No DB write; the caller is responsible
  for attaching the path to a recipe's `source_photos` list via the existing create/update
  endpoints.
- `_recipe_form_fields.html` gained a `Photos` file input (`#add-photo-input`, `multiple`,
  `capture="environment"` so it opens the camera directly on the iPhone) plus an
  "Uploading…" status hint, shared across manual entry, scan review, and edit — all three flows
  get this for free since they all render the same partial.
- `app.js`: extracted `getSourcePhotos()`/`setSourcePhotos()` helpers around the existing
  `#f-source-photos` hidden field (previously read/written ad hoc). `renderThumbnails()` now
  renders a small "✕" remove button on each thumbnail (removes just that path from
  `source_photos` client-side — the file itself is left on disk, consistent with the app's
  existing "never delete photos, only references" pattern used elsewhere). A new `change`
  listener on `#add-photo-input` uploads each selected file to `/api/photos/upload` in turn,
  appends the returned path to `source_photos`, and re-renders; the existing "Set as thumbnail"
  flow works unchanged against newly-added photos.
- No model/migration changes — `source_photos` was already a JSON list column.

**Verify**
- `node --check app/static/app.js` clean.
- `pytest -q` still green (106 passed).
- Manual round-trip on an isolated dev server: uploaded a photo via `/api/photos/upload`,
  attached it to a recipe's `source_photos` via `PUT /api/recipes/{id}`, confirmed the edit
  page's `initial_json` reflects the new path and the photo is servable at `/photos/<uuid>.jpg`.

## M17 — Add a recipe directly from a cookbook's page

Not in the original plan — added after M16 shipped. Previously `/recipes/new` (manual entry) had
no link pointing to it anywhere in the UI (only reachable by typing the URL), and `/scan` had no
way to pre-file the result into a specific cookbook — every scanned/manually-entered recipe
landed as Unfiled until edited afterward.

**What changed:**
- `cookbook_detail.html` (used for both a real cookbook and the `/unfiled` pseudo-view) gained a
  `grid-header` with "+ Manual entry" and "+ Scan recipe" links, both carrying
  `?cookbook_id={{ cookbook.id }}` when viewing a real cookbook (omitted on the Unfiled view,
  where no cookbook is the correct default anyway).
- `GET /recipes/new` and `GET /scan` (`app/routers/recipes.py`) now accept an optional
  `cookbook_id` query param, validated against the DB via a small `_valid_cookbook_id()` helper
  (an unknown/deleted id silently falls back to unfiled rather than erroring).
- Manual entry: the validated id flows straight into `initial_json` (`{"cookbook_id": ...}`),
  which `populateForm()` already applies on load — no JS changes needed there.
- Scan: `initial_json` isn't used on this page, so the validated id is exposed instead via a
  small inline `window.DEFAULT_COOKBOOK_ID = ...;` script rendered before `app.js` loads. Both
  `populateForm()` call sites in the scan flow (`scan-btn` success handler and
  `enter-manually-btn` handler) now pass `cookbook_id: window.DEFAULT_COOKBOOK_ID ?? null`
  explicitly — needed because Claude's parsed scan result has no `cookbook_id` field, so without
  this the existing `data.cookbook_id ?? ""` fallback in `populateForm()` would silently clear
  back to Unfiled.

**Verify**
- `node --check app/static/app.js` clean; `pytest -q` still green (106 passed).
- Manual check on an isolated dev server: `/cookbooks/1` renders both links with the correct
  `?cookbook_id=1`; `GET /recipes/new?cookbook_id=1` embeds `{"cookbook_id": 1}` in
  `initial-data`; `GET /scan?cookbook_id=1` embeds `DEFAULT_COOKBOOK_ID = 1;`; an invalid id
  (`999`) correctly falls back to `null` in both cases.

## M18 — Dietary restriction tracking (Vegetarian / Vegan / Gluten-Free / Dairy-Free / Nut-Free)

Not in the original plan — added after M17 shipped. Owner wanted to record, per recipe, which of
a small set of diets it's compatible with, where each one can additionally be marked "if
modified" (the recipe has notes/steps for a substitution that makes it compatible, rather than
being compatible as written). Asked whether the diet list should be fixed or free-form like tags;
owner chose fixed/curated for consistency and easy filtering later.

**What changed:**
- New `app/diets.py`: `DIET_TYPES` (ordered list of `(slug, label)` pairs — vegetarian, vegan,
  gluten_free, dairy_free, nut_free) plus derived `DIET_LABELS`/`DIET_SLUGS`. Single source of
  truth for the curated set, imported by both the router and `main.py`.
- `Recipe.diets`: new JSON column, `list[dict]` shaped like `[{"diet": "vegan", "modified": bool}]`
  — same JSON-column pattern already used for `steps`/`source_photos`, so no join table and no
  migration machinery needed (dev DB is recreated from `create_all`, per the project's existing
  migration policy for test data).
- `RecipeIn` gained a `diets: list[DietIn]` field; `_clean_diets()` in `app/routers/recipes.py`
  drops anything not in `DIET_SLUGS` and de-dupes by slug (defense against a stale/forged
  payload) before it's stored on create/update.
- `scan_page`, `new_recipe_form`, and `edit_recipe_form` all now pass `diet_types=DIET_TYPES`
  into the shared form context; `edit_recipe_form`'s `initial_json` also includes the recipe's
  current `diets` so the edit page reopens with the right chips pre-filled.
- `_recipe_form_fields.html` gained a "Dietary restrictions" section: one chip per diet type,
  each a 3-state toggle (`none` → `compatible` → `modified` → `none` on click), styled distinctly
  when modified (tertiary-container color vs secondary-container). `app.js`'s `populateForm()` /
  `serializeForm()` read and write these chips against the new `diets` field, mirroring the
  existing star-rating/segmented-control wiring pattern.
- `recipe_detail.html` displays the recorded diets as badges (e.g. "Vegan", "Gluten-Free (if
  modified)") right below the ratings row, via a new `diet_label()` Jinja global registered in
  `main.py`.
**Verify**
- `node --check app/static/app.js` clean; `pytest -q` green (109 passed — 3 new tests covering
  create-with-diets round-trip, unknown/duplicate diet filtering, and update-then-reflected-in-
  edit-form).
- Manual check on an isolated dev server: created a recipe via the API with a plain "vegan" diet
  and a "gluten_free" diet marked modified; confirmed both badges render correctly on the detail
  page (including the "(if modified)" suffix only on the modified one) and that the edit page's
  `initial_json` carries the same two entries back out.

### Follow-up — diet filter on `/recipes`

Added right after M18 shipped, per the owner's request to add the filter that was deliberately
left out above.

- `GET /recipes` gained a `diet` query param. Since `Recipe.diets` is a JSON column (not a join
  table — there was no relational structure to filter on), matching is done in Python after the
  existing SQL-level filters run: `recipes = [r for r in recipes if any(d.get("diet") == diet for
  d in r.diets)]`. Fine at this app's scale (single user's personal recipe collection); would need
  revisiting only if the recipe count grew large enough for that post-filter step to matter.
- `recipes_list.html` gained a second chip row (fixed, from `diet_types`, always shown — unlike
  the tag row which only appears `{% if all_tags %}`) with the same active/clear-chip pattern as
  tags.
- Tag and diet filters now compose: chip links and "Clear" links preserve the *other* filter while
  only ever touching their own. This needed splitting the old single `base_query` (q/ingredient/
  cookbook only) into `query_without_tag` (base + diet) and `query_without_diet` (base + tag) —
  each chip row's links are built from the query that excludes its own filter, so switching or
  clearing one never drops the other. The search form's hidden-input pattern for preserving `tag`
  across a title/ingredient search was mirrored for `diet` too.

**Verify**
- `pytest -q` green (111 passed — 2 new tests: filter-by-diet alone, and tag+diet combined).
- Manual check on an isolated dev server: confirmed diet chips carry an active `tag` param and
  vice versa, the combined `tag=soup&diet=vegan` filter returns only the matching recipe, and
  both "Clear tag"/"Clear diet" links drop only their own filter.

## M19 — Emoji icons replaced with Material Symbols; redundant labels dropped

Owner asked to swap the emoji icons (📚 🍽️ 📷 🛒 ⚙️ ☀️ 🌙 🖥️ ▶ ✕ ✓) used throughout the MD3
redesign (M15) for real Material Symbols glyphs, and to drop the accompanying word wherever the
icon alone is unambiguous (their example: a moon icon doesn't need the word "Dark" next to it).
Asked whether that should extend to the bottom nav/rail's labels too — owner chose to keep labels
there (matches MD3's own primary-nav convention); only secondary controls lost their text.

**What changed:**
- New `app/icons.py`: an `ICON_PATHS` dict of real path data pulled directly from Google's
  `material-design-icons` GitHub repo (outlined style, 24px/960 viewBox) — not hand-approximated —
  plus `icon_svg(name, size=24)` returning a `Markup`-safe inline `<svg>`. Registered as the
  `icon()` Jinja global in `main.py`, following the same pattern as `photo_url`/`effort_label`/etc.
  Inline SVG (rather than an icon font or CDN) keeps the app dependency-free and working offline,
  consistent with the project's "no build tooling" rule; `fill="currentColor"` means every icon
  automatically inherits its container's existing color rules (active/hover states) for free.
- Nav rail (`base.html`): 📚→`menu_book`, 🍽️→`restaurant_menu`, 📷→`photo_camera`,
  🛒→`shopping_cart` — labels kept per the owner's answer. Settings ⚙️→`settings` (was already
  label-less). Theme toggle ☀️/🌙/🖥️ + "Light"/"Dark"/"System" text → icon-only
  `light_mode`/`dark_mode`/`brightness_auto`, since a sun/moon/auto-brightness icon is exactly the
  kind of self-explanatory case the owner called out.
- Icon-only conversions elsewhere: cooking mode's "✕ Exit" → close icon only (standard top-corner
  dismiss pattern); ingredient/step row and photo-thumbnail remove buttons (already icon-only ✕)
  → close icon SVG; shopping list's checked-item ✓ → `check` icon (same treatment, extended for
  consistency since it's the same "icon standing in for a word" pattern).
- Icon + label kept: "▶ Start cooking" → `play_arrow` + "Start cooking" (a bare play icon doesn't
  specifically say *cooking*); "Clear tag ✕"/"Clear diet ✕" → text + `close` icon (the icon alone
  doesn't say which filter it clears). Star ratings (★) and the segmented effort control were left
  untouched — those are rating/selection widgets, not decorative icon-for-word substitutions, so
  out of scope for this pass.
- `app.js` got a small duplicate `ICON_PATHS`/`iconMarkup()` (only the 4 icons built dynamically:
  light_mode/dark_mode/brightness_auto/close) since JS-created elements can't call the Jinja
  global — kept as plain path-data constants mirroring `app/icons.py`, no shared module needed
  across a Python/JS boundary.
- CSS: added a plain `.icon { display: block; flex-shrink: 0; }` reset, dropped now-unused
  `font-size` rules on `.icon-button`/`.nav-icon` (emoji sizing, meaningless for SVG), added
  explicit flex-centering to the small round remove-buttons (`.thumb-remove-btn`, `.thumb button`,
  `.row-controls button`) that previously centered a single text glyph by accident.

**Verify**
- `node --check app/static/app.js` clean; `pytest -q` green (111 passed, no test depended on the
  old emoji/text strings).
- Manual check on an isolated dev server: confirmed no leftover emoji on bookshelf/recipes/scan/
  shopping-list/settings pages (only the intentionally-kept ★ rating glyphs remain); confirmed the
  play icon renders next to "Start cooking" on a recipe detail page, the close icon renders alone
  with `aria-label="Exit cooking mode"` on the cooking-mode page, and the check icon renders inside
  a toggled shopping-list item's checkbox.

## M20 — Bulk add: scan more than one recipe per session

Owner's goal: make it painless to work through a whole cookbook that's already in regular
rotation, scanning recipe after recipe without bouncing back to `/scan` each time.

**What changed:**
- `scan.html`'s review section now has two buttons instead of one: "Save & add another"
  (`btn-primary` — the expected common path for a bulk session) and "Finish" (`btn-secondary` —
  the old single "Save recipe" button, renamed, unchanged behavior: `POST /api/recipes` then
  redirect to `/recipes/{id}/edit`). Manual entry and edit (`recipe_form.html`) are untouched —
  they still only render the single shared `save-btn`, since bulk-adding is a scan-specific
  workflow.
- New `app.js` handler for `save-and-add-another-btn`: `POST /api/recipes` with the serialized
  form (always a create — same as the scan flow already assumed, since `f-recipe-id` is never
  populated during scan review), then — instead of navigating away — shows a toast ("Saved
  "<title>".") and calls a new `resetScanForNextRecipe()`: clears `selectedPhotos` and its
  thumbnail strip, hides the review section, re-shows the capture section, and calls
  `populateForm({ cookbook_id: window.DEFAULT_COOKBOOK_ID ?? null })` to clear every field for the
  next recipe while re-seeding the cookbook default (so a bulk session started from a cookbook's
  page via M17's `?cookbook_id=` keeps filing every recipe into that same cookbook without
  re-selecting it each time).
- A small running counter (`#bulk-add-count`, shown above the capture section) reads "N recipes
  added this session" after each successful "Save & add another", purely client-side (`bulkAddCount`
  in-memory, resets on page reload) — a lightweight progress cue for a long bulk session, not
  persisted anywhere.
- Reused the existing `showToast()`/`#toast` pattern (previously only on `recipe_detail.html`) by
  adding a `#toast` div to `scan.html` too, rather than inventing a second notification mechanism.

**Verify**
- `node --check app/static/app.js` clean; `pytest -q` green (111 passed — extended the existing
  scan/new-form render test to assert `save-and-add-another-btn` and `bulk-add-count` are present
  on `/scan` and absent from `/recipes/new`).
- Manual check on an isolated dev server: confirmed both buttons render on `/scan` with correct
  labels/classes, confirmed sequential `POST /api/recipes` calls against the same `cookbook_id`
  succeed and both recipes show up on that cookbook's page (the same request pattern "Save & add
  another" performs repeatedly), and confirmed `?cookbook_id=` still seeds
  `window.DEFAULT_COOKBOOK_ID` correctly (which `resetScanForNextRecipe()` re-reads each cycle).

## M21 — Continuous multi-recipe scan capture (supersedes M20's UI)

Owner walked through the actual desired workflow after trying M20 and it wasn't quite right: the
photo-taking flow itself should never pause — not for a multi-page recipe, and not between
recipes either. Clarified the exact button semantics needed: **Next image** (another page of the
current recipe), **Next recipe** (this recipe's photos are done — start the next one), **Done**
(this recipe's photos are done and the whole session is over). Also confirmed that since capture
can never pause to show results, reviewing/editing scanned recipes happens afterward from a queue,
fully decoupled from capturing. This replaces M20's "Save & add another" / "Finish" pair and its
`resetScanForNextRecipe()` — that UI paused after every single recipe to show its parsed result,
which is exactly the interruption this milestone removes.

**Technical constraint surfaced to the owner:** browsers (particularly iOS Safari) require a real
user gesture to open the camera via `input[type=file].click()` — there is no way to auto-open the
camera on page load with zero taps. The unavoidable minimum is one tap to start a session; every
subsequent reopen (Next image / Next recipe) is triggered from within a real click handler, so
those work reliably and don't add friction.

**What changed:**
- `scan.html` rebuilt around three sections instead of two:
  - `capture-section` — a "Start scanning" prompt (the one unavoidable tap) that opens the camera;
    once a photo lands, shows the current recipe's photo thumbnails plus the three action buttons.
  - `queue-section` — appears only after "Done." Lists every recipe group captured this session
    with its thumbnail and status (Processing… / ready for review / Failed: <reason> / saved), and
    a "Scan more" button that reopens the camera without losing the queue.
  - `review-section` — unchanged `_recipe_form_fields.html`, now entered by tapping "Review" (or
    "Enter manually" on a failed item) on a specific queue entry, with **Save** / **Back to queue**
    instead of the old Save/Finish pair.
- `app.js` rewritten around a `scanQueue` array (`{id, thumbUrl, status, parsed, sourcePhotos,
  errorMessage, cookbookId}`) instead of a single `selectedPhotos` list:
  - `next-image-btn` just reopens the camera; the `photo-input` change handler appends to
    `currentGroupPhotos` and re-shows the same three-button screen.
  - `next-recipe-btn` / `done-scanning-btn` both call `finalizeCurrentGroup({continueCapturing})`:
    push a `processing` queue item, `fetch("/api/scan", ...)` **without awaiting** (fire-and-forget
    — the promise updates that queue item's status to `ready`/`error` whenever Claude responds,
    completely independent of what the user does next), then either reopen the camera
    (`continueCapturing: true`) or show the queue (`false`). This is what lets scanning happen in
    the background while the user keeps photographing the next recipe.
  - `openReviewForItem()` / `save-review-btn` / `back-to-queue-btn` move between the queue and the
    review form; saving marks that queue item `saved` (greyed out, left in the list rather than
    removed, so the session's full history stays visible) and returns to the queue.
  - Added a `beforeunload` guard: warns before leaving the page if any queued item isn't `saved`
    yet, since a bulk session with several recipes still pending review represents real
    unsaved work (the photos are on disk, but nothing is in the recipe table yet).
- `photo-input` dropped its `multiple` attribute — one photo per camera invocation is what the
  continuous re-open loop is built around; picking several at once from a gallery would bypass the
  per-photo Next-image/Next-recipe/Done decision point entirely.
- New CSS: `.scan-queue-list`/`.scan-queue-item`/`.scan-queue-thumb`/`.scan-queue-label` plus
  status modifier classes for the error (red label) and saved (dimmed) states.

**Verify**
- `node --check app/static/app.js` clean; `pytest -q` green (111 passed — updated the scan-page
  render test for the new element ids, since M20's `save-and-add-another-btn`/`bulk-add-count`
  no longer exist).
- Manual check on an isolated dev server: confirmed all new element ids render on `/scan` and
  none leak into `/recipes/new`; sent a real two-photo group to `/api/scan` (using a placeholder
  API key, so Claude legitimately rejects it) and confirmed the 401 error path returns both
  `detail` and `source_photos` exactly as `finalizeCurrentGroup()`'s `.catch`/error branch expects;
  confirmed those same `source_photos` attach correctly to a manually-completed recipe via
  `POST /api/recipes`, matching the "Enter manually" path for a failed queue item.

## M22 — Cookbook view: sort order + overall rating shown everywhere

**What changed:**
- `Recipe.manual_position`: new plain nullable int column. Assigned automatically on every create
  via `_next_manual_position()` (`app/routers/recipes.py`) — `max(manual_position)` among recipes
  in the same cookbook (or the same "unfiled" bucket), `+1`. No migration needed (test-data-only
  policy); never touched by the edit form itself, only by the new move endpoint below.
- `SORT_OPTIONS`/`_sorted_recipes()` in `app/routers/cookbooks.py`: four modes — `page` (default;
  page number ascending, nulls last, title as tiebreak — recreates "flipping through the physical
  book"), `created` (date added, newest first), `rating` (overall rating descending, nulls last),
  `manual` (by `manual_position`). Both `cookbook_detail` and `unfiled_recipes` take a `sort` query
  param (defaulting to/falling back to `"page"` on any unrecognized value) and apply the same
  helper, so Unfiled gets the same sort options as a real cookbook.
- Nulls-last ordering avoids SQL `NULLS LAST` (version-dependent in SQLite) in favor of a portable
  trick already usable across backends: `order_by(Recipe.overall_rating.is_(None),
  Recipe.overall_rating.desc())` — the boolean-cast first key groups non-null rows first, the
  second key orders within that group.
- New `POST /recipes/{id}/move` (`app/routers/recipes.py`, form field `direction: "up"|"down"`):
  loads this recipe's cookbook-siblings in manual order, swaps `manual_position` with the adjacent
  sibling, no-ops safely at either end of the list. Redirects back to the cookbook (or `/unfiled`)
  with `?sort=manual`. Reuses the existing up/down-arrow row-reorder pattern from ingredient/step
  rows (`.row-controls button` styling) rather than introducing drag-and-drop.
- `cookbook_detail.html`: sort chips (reusing the `.tag-chip` pattern from tag/diet filters) above
  the recipe list; move arrows appear only when `sort == "manual"` (reordering while looking at a
  different sort order wouldn't make sense) as two tiny same-cookbook `<form>` posts per row.
- Overall rating (`star_display()`) now shown in all three recipe-listing contexts, per the
  request: `cookbook_detail.html`'s list, `recipes_list.html`'s list view, and its thumbnail/cover-
  grid view. Required restructuring the recipe-list anchor into a flex row (`a.recipe-list-link`)
  so title and rating can sit on opposite ends — `.recipe-list a`'s existing `display:block` still
  applies as a fallback; the more-specific `.recipe-list a.recipe-list-link` rule adds the flex
  layout without duplicating the padding/color/decoration rules.

**Verify**
- `pytest -q` green (116 passed — 5 new tests: default page-number sort order, rating-sort order,
  manual-sort default-matches-creation-order plus a move-up round trip and a boundary no-op, and
  overall-rating rendering in both `/recipes` views and a cookbook page).
- Manual check on an isolated dev server: created 3 recipes in one cookbook with different pages/
  ratings; confirmed `page` (default), `rating`, and `manual` sorts each produce the expected
  order; confirmed the sort chips render with the correct one marked `active`; exercised
  `/recipes/{id}/move` twice via curl and confirmed the resulting manual order matched two swaps
  applied to the original creation order; confirmed rating stars render on the cookbook page and
  in both the list and thumbnail views of `/recipes`.

## Production incident — `no such column: recipe.manual_position`

After deploying the container with real recipes already saved, the owner hit a 500 on every page:
`sqlite3.OperationalError: no such column: recipe.manual_position`. Root cause: `SQLModel.metadata
.create_all()` only issues `CREATE TABLE IF NOT EXISTS` — it never `ALTER TABLE`s a table that
already exists. Every column added to `Recipe` across M9 (ratings/cook_time), M10 (thumbnail), M18
(diets), and M22 (manual_position) was invisible to any database file created before that
milestone. This was flagged as a risk in [[migration_policy]] but deprioritized on the assumption
the container only ever held disposable test data — that assumption broke once the owner actually
started using it for real cookbooks (consistent with the M20/M21 bulk-scan work being explicitly
aimed at real-world use). Confirmed with the owner they have real data in the container and want
it preserved, not wiped.

**Fix — self-healing schema sync, not a one-off script:** rather than hand a single migration
script for just `manual_position` (which would only kick the can to the next milestone that adds a
column), `app/db.py`'s `create_all()` now also calls a new `_ensure_recipe_columns()` after the
usual `create_all`: it reads `PRAGMA table_info(recipe)`, and for every column in
`RECIPE_COLUMNS_ADDED_AFTER_INITIAL_RELEASE` (cook_time_minutes, overall_rating, taste_rating,
effort_rating, thumbnail, manual_position, diets) that's missing, runs `ALTER TABLE recipe ADD
COLUMN`. `diets` gets `DEFAULT '[]'` (matching the model's `default_factory=list`); the rest stay
NULL-default, matching their `Optional[...] = None` fields. Guarded against a table that doesn't
exist yet at all (fresh install — `create_all()` already created it with every current column, so
`PRAGMA table_info` returning empty rows means "skip, nothing to backfill" rather than "add
everything"). Since this runs inside `create_all()`, both the real app's startup lifespan and
every test's `engine` fixture exercise it — a rebuild + restart of the owner's container is enough
to self-heal their existing `data.db`, no manual script or shell access to the volume required.
This should prevent this exact class of incident from recurring on future schema changes too.

**Verify**
- New `tests/test_db.py`: hand-creates a `recipe` table via raw SQL matching the *original* (M0–M7)
  schema, inserts a row, then calls `create_all()` and confirms — via a normal SQLModel query —
  that the row survives with its original data intact and every later column reads back its
  correct default (`None` for the plain ones, `[]` for `diets`).
  `pytest -q` green (117 passed).
- Manual check: built a throwaway `app.db` with that same original-era schema plus a real cookbook
  and recipe row, pointed an isolated dev server at it. Before the fix this reproduced the owner's
  exact 500; after, the homepage returns 200, the pre-existing cookbook/recipe are unchanged, and
  a fresh `POST /api/recipes` against that now-healed database — with a rating and a diet, both
  from later milestones — round-trips correctly.

## M23 — Comparison search filters + sort on `/recipes`

Owner wanted more ways to find recipes on the global `/recipes` page: filtering by overall rating,
cook time, and effort with comparisons ("`overall_rating >= 4 AND cook_time <= 30m`"), plus the
ability to sort by any of those comparable fields. Read "comparisons when appropriate" as wanting
structured per-field operator+value controls (an "at least"/"at most" pair per field), not a
free-text expression parser — the owner's example was illustrating the kind of filter wanted, and
"expose these as additional search parameters" pointed at discrete named params, consistent with
how tag/diet filtering already works on this page.

**What changed:**
- `GET /recipes` (`app/routers/recipes.py`) gained three comparison filters, each a `_cmp`
  ("gte"/"lte") + `_value` pair: `rating_cmp`/`rating_value`, `cook_time_cmp`/`cook_time_value`,
  `effort_cmp`/`effort_value`. Applied via `CMP_OPS = {"gte": operator.ge, "lte": operator.le}` —
  `CMP_OPS[cmp](Recipe.column, value)` builds the right SQLAlchemy comparison without an if/elif
  chain, since SQLAlchemy columns overload `__ge__`/`__le__` the same way `operator.ge`/`le` expect.
  A filter only applies when its `_value` is set; defaults (`rating_cmp="gte"`, the other two
  `"lte"`) match the most common intent for each field (find *highly* rated, *quick*, *easy*
  recipes) without forcing the user to also pick a direction.
- Also gained `sort` (`title` default / `rating` / `cook_time` / `effort`), mirroring M22's
  `_sorted_recipes()` pattern from `cookbooks.py` but kept local to `recipes.py` as
  `_apply_recipe_sort()` since cookbook-view sort and recipes-view sort are separate concerns with
  different option sets. Same nulls-last trick (`.is_(None)` as a first sort key) as M22.
- `recipes_list.html`: a collapsible `<details class="filters-panel">` (native HTML, no JS) inside
  the existing search form, reusing the `.field-row`/`label` layout already used in the recipe
  form rather than inventing new filter-specific CSS — each row is a operator `<select>` + a value
  `<input>`/`<select>`, both native form fields so they submit as part of the normal GET without
  any JS wiring. Sort exposed as a fourth `.tag-chip` row, matching M22's cookbook-view sort chips.
- The tag/diet chip-link "preserve every *other* active filter" logic (from M18) now needs to
  account for a third filter category, so `base_params` includes the three new comparison params
  and `query_without_sort` was added alongside the existing `query_without_tag`/`query_without_diet`
  — switching sort now preserves tag/diet/rating/cook_time/effort, and vice versa for all four.
- Confirmed the riskiest interaction directly: `ORDER BY` on a derived boolean expression
  (`Recipe.cook_time_minutes.is_(None)`) combined with `SELECT DISTINCT` (triggered whenever a tag
  filter joins `RecipeTag`) — SQLite requires `DISTINCT` queries' `ORDER BY` terms to be resolvable
  from the selected columns, and since `select(Recipe)` already selects every column of the entity,
  this holds even though the sort key itself isn't literally one of the selected expressions.

**Verify**
- `pytest -q` green (122 passed — 5 new tests: rating-at-least filter, cook-time-at-most filter,
  effort+rating combined filter, cook-time sort order, and sort combined with a tag-triggered
  join/distinct to specifically cover the DISTINCT+derived-ORDER BY concern above).
- Manual check on an isolated dev server: `?rating_value=4&cook_time_cmp=lte&cook_time_value=30`
  returned only the recipe satisfying both; confirmed all four sort chips render with the correct
  one active and the right query string.

### Follow-up — declutter the filters UI

Owner tried M23 live and flagged two things from a screenshot: the diet chips sat in their own row
below the filter box (visually disconnected from the other filters even though they're the same
kind of thing), and each filter field's operator dropdown and value box were both `flex: 1` inside
`.field-row`, so on a wide viewport they ended up stretched far apart with a large dead gap between
them instead of reading as one control.

- Diet chips moved from their standalone `.tag-chips` row into a fourth field inside
  `.filters-panel` ("Diet"), styled and labeled the same as Rating/Cook time/Effort. They're still
  plain `<a href>` links (instant-navigate, not part of the form submission) — moving them inside
  the `<details>` doesn't change that, it's a pure layout change. `open` now also triggers when
  `diet` is set, alongside the three comparison values, so an active diet filter keeps the panel
  expanded on reload.
- Replaced the reused-but-ill-fitting `.field-row` (designed for two independent same-width
  labeled inputs, e.g. Servings/Page # in the recipe form) with purpose-built
  `.filter-field`/`.filter-field-label`/`.filter-field-controls`: a block label above a tight
  `flex-wrap` row where the operator `<select>` and value `<input>`/`<select>` are both
  `flex: 0 1 160px` — sized to content up to a cap, sitting directly next to each other, instead of
  each stretching to fill half the panel.

**Verify**
- `pytest -q` still green (122 passed — pure template/CSS change, no route behavior touched).
- Manual check on an isolated dev server: confirmed the Diet field renders inside
  `.filters-panel` with the same label styling as the other three, confirmed `?diet=vegan` keeps
  the panel `open` on reload with the matching chip marked `active`.

## M24 — Recipes page redesign: dropdown filters + sortable table (Jira-style)

Owner shared a Jira screenshot as a reference for where they wanted `/recipes` to head: compact
"Status ▾"-style dropdown filter buttons instead of an expanded box, and a data table with
sortable columns instead of a plain list. Explicitly not a 1:1 copy. Two real forks here, resolved
via clarifying questions before building:
1. A wide sortable table is a desktop pattern — doesn't fit a phone screen, and this app is
   primarily used from an iPhone. Owner agreed: **table at ≥600px, existing simpler list stays on
   mobile** — but instead of clickable column headers (awkward on mobile, no headers to tap in a
   stacked layout), sorting is driven by a **Sort-by dropdown + Ascending/Descending toggle** that
   works identically on both layouts. Column headers get a small non-interactive ▲/▼ indicating
   the active sort, but aren't themselves clickable.
2. Filters becoming real dropdown *buttons* (open a popover, close on outside click) rather than
   the tightened-but-still-a-big-box `<details>` from the previous follow-up — owner chose this
   explicitly even knowing it's genuinely new UI machinery (this app had no popover/menu component
   until now).

**What changed:**
- `app/routers/recipes.py`: `list_recipes` gained a `direction` param (`"asc"`/`"desc"`).
  `_apply_recipe_sort()` now takes `(query, sort, direction)` instead of a hardcoded direction per
  field — `RECIPE_SORT_COLUMNS` maps the four sort keys to their columns, and
  `DEFAULT_SORT_DIRECTION` supplies a sensible default per field (rating: highest first / desc;
  cook_time & effort: lowest first / asc; title: A→Z / asc) whenever `direction` isn't explicitly
  passed, so switching *which* field you sort by still lands on a sensible direction rather than
  always defaulting to ascending.
  Since Rating/Cook time/Effort/Diet/Sort/Direction are now all native fields inside the *same*
  `<form>` (no longer separate instant-navigate chip links except Tag), the whole
  `query_without_tag`/`query_without_diet`/`query_without_sort` multi-variant URL-building scheme
  collapsed down to just `query_without_tag` — the one remaining chip-link filter.
- `diet` moved from a chip row to a plain `<select>` (with an "Any" option, matching Effort's
  pattern) — the *filtering logic* is unchanged (still a Python-side post-filter since `diets` is
  a JSON column), only the control changed.
- `recipes_list.html`: four `.filter-dropdown` components (Rating, Cook time, Effort, Diet), each
  a button showing "Field: value ▾" (with an `.active` style once set) that reveals a small
  popover menu with that field's controls plus **Apply** (submits the form) and **Clear** (blanks
  just that field, then resubmits). Sort-by/Direction are plain `<select>`s that auto-submit on
  change. Tag chips are untouched (still instant-navigate links, not converted to a dropdown —
  they don't have a comparison/value shape like the other three, and weren't part of this ask).
- New `#recipes-list-view` now contains *two* server-rendered blocks: `<table class="recipe-table">`
  (Title/Cook time/Effort/Rating columns, hidden by default) and the existing
  `<ul class="recipe-list mobile-recipe-list">` (shown by default) — a pure CSS media-query swap
  at 600px, exactly mirroring the nav-rail/bottom-bar responsive pattern from M15. The
  List/Thumbnails JS toggle is unchanged and sits a layer above this (List ⇄ Thumbnails first,
  then table-vs-mobile-list is resolved by viewport width within "List").
- New `app.js` behavior — the app's first popover-menu component: click a `.filter-dropdown-btn`
  to toggle its `.filter-dropdown-menu` (closing any other open one first), a document-level click
  listener closes any open menu on an outside click, `.filter-clear-btn` blanks its
  `data-clear`-named field(s) and calls `form.requestSubmit()`, and `.auto-submit` selects call
  `form.requestSubmit()` on change. Used `requestSubmit()` deliberately, not the older `submit()`
  — `submit()` bypasses the `submit` event entirely, which would skip `prepareSearchForm()` and
  silently drop the current title/ingredient search text every time a filter was cleared or the
  sort order changed.

**Verify**
- `pytest -q` green (122 passed — updated one assertion count from 2→3 since the rating now
  renders in three server-side blocks (table + mobile list + thumbnails) instead of two).
- Manual check on an isolated dev server: confirmed all four filter dropdown buttons render;
  applied `cook_time_value=30` and `diet=vegan` and confirmed both buttons switch to their
  `active` style with a value summary ("Cook time: ≤30m ▾", "Diet: Vegan ▾"); confirmed the table
  renders with all four columns populated correctly for a recipe with rating/cook-time/effort/diet
  set.
- Not verified by me: actual dropdown open/close/outside-click interaction and the
  Clear/auto-submit JS paths, since this environment has no browser automation (see
  `no_screenshot_automation` memory) — reasoned through carefully (including the `submit()` vs
  `requestSubmit()` fix) but worth a real click-through on a phone/desktop before considering this
  fully done.

### Bug found in real use — empty filter fields crashed the sort dropdown

The gap flagged above ("worth a real click-through... before considering this fully done") turned
up a real bug on the first try: changing "Sort by" to Cook time returned a raw 422 —
`int_parsing` errors on `rating_value`/`cook_time_value`/`effort_value`. Root cause: all the
filter/sort/direction controls live in one `<form>` now (M24), so *every* field submits on any
trigger — including the number/select inputs the owner never touched, which submit as literal
empty strings (`rating_value=`). FastAPI's `int | None = None` only substitutes `None` when a
query param is *absent*; an empty string fails Pydantic's int coercion outright, 422ing the whole
request. This is exactly the class of bug curl-based manual testing doesn't catch — every manual
check up to this point passed specific params directly, never simulated a real "submit the whole
form with untouched fields" round trip.

**Fix:** `rating_value`/`cook_time_value`/`effort_value`/`cookbook` in `list_recipes` now accept
`str | None` and go through a new `_parse_optional_int()` (treats `None` and `""` as `None`,
otherwise `int()`s it) before any filtering logic runs. Everything downstream is untouched since
the parsed values are reassigned to the same names with the same `Optional[int]` shape.

**Verify**
- New regression test `test_recipes_list_tolerates_empty_filter_fields_from_form_submission`
  sends exactly the query string a real "change Sort by" submission produces (every field present,
  three of them empty strings) — confirmed it 422s against the pre-fix code and returns 200 with
  correct ordering against the fix. `pytest -q` green (123 passed).
- Manual check on an isolated dev server: the same query string that crashed in the owner's
  browser now returns 200.

## M25 — Rating/cook-time/effort filter controls redesigned; diet goes multi-select

Follow-up refinements to M24's filter dropdowns, aimed at making each control fit its data better:
rating becomes a star-picker for a "minimum rating" (dropping the at-least/at-most choice — a
minimum is the only comparison that makes sense for "pick your rating floor"), cook time and
effort become min/max range sliders (with a plain number input as an alternative to dragging), and
diet becomes multi-select instead of one-at-a-time.

**What changed:**
- `app/routers/recipes.py`: `rating_cmp`/`rating_value` → single `rating_min`. `cook_time_cmp`/
  `cook_time_value` → `cook_time_min`/`cook_time_max`. `effort_cmp`/`effort_value` →
  `effort_min`/`effort_max`. All five go through the existing `_parse_optional_int()` (same
  empty-string defense as the bug fixed moments ago). `diet` changed from a single `str` to
  `Annotated[list[str], Query()]` collecting every checked checkbox — matching recipes if *any* of
  the selected diets apply (checked via the same Python-side post-filter as before, since `diets`
  is a JSON column). `CMP_OPS`/`operator` import removed entirely, no longer needed.
- **Real bug caught before it shipped**: a bare `diet: list[str] = []` (no `Query()` wrapper)
  silently returned `[]` regardless of how many `?diet=` params were on the URL — this FastAPI
  version needs the parameter explicitly annotated with `Query()` to treat repeated query keys as
  a list; without it, every multi-diet test failed with the *wrong* recipes matching (nothing
  filtered at all) rather than a clean error, which is a more dangerous failure mode than a crash.
  Caught by running the test suite, not assumed correct.
- `recipes_list.html`:
  - **Rating**: the `.star-rating`/`.star` widget already used in the recipe form, reused as-is
    inside the popover — same CSS, same click-to-select/click-again-to-clear JS. Its value lives
    in a hidden `rating_min` input rather than being read via `serializeForm()` (this page is a
    plain GET form, not the JS-driven recipe editor).
  - **Cook time**: two `<input type="range">` (Min/Max) each paired with a visible
    `<input type="number">` of the same name — dragging the slider fills the number field,
    editing the number field moves the slider, and *only the number field* is ever part of the
    form's data (the range input has no `name`, so it can never trigger the empty-string bug).
  - **Effort**: same min/max slider pair, but since 1–5 reads better as Low…High than as raw
    numbers, each slider updates a `.range-value-label` span instead of a visible number, with the
    actual submitted value living in a paired hidden input.
  - **Diet**: five checkboxes (`name="diet"` on all of them — the HTML/HTTP-standard way multiple
    same-named checked checkboxes become repeated query params) instead of a single `<select>`.
- `app.js`: `setStarRating()` now also writes to a hidden input inside its container if one
  exists (harmless no-op for the recipe form's own rating widgets, which don't have one) — this is
  what lets the filter's star picker plug into the existing widget without a parallel
  implementation. New range-slider sync (bidirectional for cook time's number-linked sliders,
  one-way + label text for effort's hidden-linked sliders) and extended `.filter-clear-btn` to
  also support `data-clear-checkboxes` (unchecks every checkbox with that name before resubmitting)
  alongside the existing `data-clear` (blank named field(s)).
- New CSS: `accent-color: var(--md-primary)` on range inputs (one line, native browser slider
  theming, no custom track/thumb redraw needed), `.range-value-label`, `.filter-checkbox-label`.

**Verify**
- `pytest -q` green (124 passed) — updated the M23-era comparison tests to the new field names
  (`rating_min`, `cook_time_min`/`max`, `effort_max`) and added a multi-diet "any match" test and a
  cook-time-range test (min *and* max together, then max-only).
- Manual check on an isolated dev server: confirmed the star widget renders the correct number of
  filled stars for an applied `rating_min`; confirmed all four filter buttons show a live summary
  when active ("Rating: ≥4★", "Cook time: 10–30m", "Effort: Low–Medium-Low",
  "Diet: Vegan, Gluten-Free"); confirmed each filter in isolation and all four combined correctly
  isolate the one matching recipe; re-confirmed the empty-field-tolerance fix still holds under
  the new field names.

## M26 — Diet is the only dropdown left; ranges become one double-ended slider

Owner feedback after trying M25 live: the popover pattern only really earns its keep for Diet
(genuinely has several independent checkbox choices to hide away); Rating/Cook time/Effort are
better off placed directly on the page since there's nothing to hide. Also asked for the range
filters (cook time, effort) to become one slider with two ends — like a flight-search departure-
time filter, two circular handles on a single track — rather than two separate sliders. And the
Sort controls needed their own row so they stop visually "jumping" depending on how wide the
filters row happens to wrap.

**What changed:**
- Rating (star picker) and the two range filters lost their `.filter-dropdown`/
  `.filter-dropdown-menu` wrapper entirely — now plain `.filter-field` blocks sitting directly in
  the filter bar, always visible, no click-to-reveal. Only Diet keeps the dropdown-button-plus-
  popover treatment from M24/M25 (still the one filter where hiding several checkboxes behind a
  button earns its keep).
- New **double-ended slider** (`.dual-range`): two overlapping native `<input type="range">`
  (min/max) sharing one visual track, built with the standard technique for this without a
  library — both inputs are absolutely positioned on top of each other with a transparent body
  (`pointer-events: none`), and only their `::-webkit-slider-thumb`/`::-moz-range-thumb` re-enable
  `pointer-events: auto`, so each circular handle is independently draggable even though the two
  `<input>` elements fully overlap. A `.dual-range-fill` div's `left`/`right` are set by JS on
  every `input` event to draw the connecting bar between the two handles, and text labels above
  the track (`10 min` / `240+ min`, or `Low` / `Medium-High` for effort) update live — closely
  matching the referenced flight-filter screenshot. Replaces the two-separate-sliders-plus-number-
  inputs version from M25.
  - Dragging min past max (or vice versa) clamps rather than lets the handles cross.
  - Whichever handle is past the midpoint gets a higher z-index, so it stays grabbable once the
    two handles are close together or overlapping — a known rough edge of the overlapping-range-
    inputs technique, mitigated but not perfectly solved.
  - The "leave it alone = no filter" convention from M25 carries over: at the slider's full
    default extent the hidden `_min`/`_max` fields are blank, only narrowing the range populates
    them — no separate "is this filter on" toggle needed.
  - Direct numeric entry (explicitly requested earlier) is dropped in favor of matching the
    reference image exactly — the live-updating label above the track is the readout, and dragging
    the handle is the only input method now. Easy to add back if the owner wants typed entry
    restored.
- Sort-by/Direction moved out of `.filter-bar` into a sibling `.sort-controls` div inside the same
  `<form>`, both given `flex-basis: 100%` — each is unconditionally its own full-width row inside
  the wrapping flex layout, so Sort's position never shifts based on how many filter fields wrap
  onto how many lines.

**Verify**
- `pytest -q` green (124 passed, unchanged from M25 — this was a pure front-end layout/interaction
  change, no route behavior touched).
- Manual check on an isolated dev server: confirmed only Diet still renders as a
  `.filter-dropdown`; confirmed Rating/Cook-time/Effort render as plain always-visible
  `.filter-field` blocks; confirmed both dual-range sliders render with the correct
  `data-min-name`/`data-max-name` wiring and initial track values; re-ran the existing
  rating/cook-time-range/effort-range/diet filter checks against the unchanged backend to confirm
  nothing regressed.
- Not verified by me: actual two-finger/mouse drag interaction on the double-ended slider
  (crossing prevention, z-index handle-swap, fill-bar positioning) — no browser automation
  available here (see `no_screenshot_automation` memory). Traced the logic carefully but this is
  exactly the kind of interaction that should be tried live on a phone before calling it done.

## M27 — Filters apply on change, no "Search" click required

Owner was happy with M26 and asked for one more interaction change: every filter (including the
free-text search box) should apply as soon as its value changes, not after an explicit "Search"
click.

**What changed (all front-end — no route/query-param behavior touched, `pytest` count unchanged):**
- Discrete controls (the Title/Ingredient `<select>`, the four diet checkboxes, Sort-by,
  Direction) got the existing `.auto-submit` class — the change-listener that already drove
  Sort/Direction (`el.form.requestSubmit()` on `change`) is fully generic, so adding the class
  was enough; no new JS needed for these.
- **Search text** got a new `.debounce-submit` behavior instead: submitting on every keystroke
  would reload the page mid-word, so a 400ms pause-in-typing timer (cleared and restarted on each
  `input` event) triggers the actual submit. Uses `requestSubmit()` like everywhere else, so
  `prepareSearchForm()` still runs and syncs the hidden q/ingredient fields correctly regardless
  of what triggered the submission.
- **Minimum-rating star picker**: `wireStarRating()` now checks whether its container has the
  `auto-submit` class and, if so, calls `form.requestSubmit()` right after `setStarRating()` —
  gated on that class so the *recipe form's own* rating widgets (which auto-submitting would
  break, since that's a JS-driven save flow, not a GET filter form) are unaffected. Only the new
  filter's star-rating container has the class.
- **Cook time / Effort dual-range sliders**: kept the existing `input`-event listeners for the
  live fill-bar/label updates while dragging, and added a *separate* `change`-event listener
  (fires once, when the drag ends) that triggers the submit. This distinction matters —
  submitting on `input` would reload the page on every pixel of drag movement.
- Diet's dropdown lost its now-redundant "Apply" button (checking a box already submits
  immediately) but kept "Clear", which already auto-submits via the existing
  `.filter-clear-btn` handler.
- The top-level "Search" button was left in place as an explicit/no-JS fallback, even though
  every control now applies on its own.

**Verify**
- `pytest -q` green (124 passed, unchanged — pure interaction-layer change).
- Manual check on an isolated dev server: confirmed the new `auto-submit`/`debounce-submit`
  classes render on the expected elements (search field/text, star-rating container, diet
  checkboxes) and that the redundant Diet "Apply" button is gone; re-confirmed basic filtering
  (`?q=chili`) still returns correct results against the unchanged backend.
- Not verified by me: the live debounce timing and drag-release auto-submit feel right in an
  actual browser — no automation available here, same caveat as M26's slider-drag interaction.

### Bug found in real use — debounced search reload stole keyboard focus

Confirmed the M26 caveat above wasn't idle worry: the owner tried it live and the debounced
search-text auto-submit (M27) reloads the page after the 400ms pause, which is a real page
navigation — the browser tears down and rebuilds the DOM, so whatever had focus (the search box
the owner was still looking at) loses it. Mid-typing-pause reloads kept kicking focus out from
under them, breaking the "keep typing" flow the whole feature was supposed to enable.

**Fix:** right before the debounced `requestSubmit()` fires, stash which field triggered it in
`sessionStorage` (`sessionStorage.setItem("refocus-field", el.id)`). `sessionStorage` survives a
same-tab navigation, so once the reloaded page's `app.js` runs, it checks for that key, and if
present, focuses the matching field and moves the cursor to the end of its text (not the
default start-of-field position) via `setSelectionRange()`, then clears the key so it doesn't
fire again on some unrelated future page load. Scoped only to `.debounce-submit` fields (just the
search box) — the other auto-submitting controls (star picker, checkboxes, sliders, selects) are
single discrete actions, not something the owner is "mid-typing" through, so losing focus after
one of those isn't the same kind of disruptive and doesn't need the same treatment.

**Verify**
- `pytest -q` green (124 passed, unchanged — pure client-side behavior fix, no route touched).
- Not independently re-verified live (no browser automation here); reasoned through the
  sessionStorage-survives-navigation mechanism carefully, but this is exactly the kind of fix that
  benefits from a quick real check given the previous fix in this area also needed one round of
  real-world correction.

## Code-review batch — 12 findings executed via delegated subagents

After M27, the owner asked for a whole-project review with a mandate to "improve structure,
behavior, and parameters/performance, reduce total cost of ownership, leverage existing work."
The full pass produced 12 ranked findings. All were executed by lower-tier delegated subagents
(Sonnet/Haiku) with the orchestrator only partitioning work into non-conflicting file sets,
verifying each batch, and committing. Landed as eight commits, `0574dc7`..`3e80fec`.

**What changed:**
- `0574dc7` — Export/import round-trips `diets` + `manual_position` (finding #1; the backup zip
  previously dropped both on restore). Also a guard test asserting the export dict covers every
  `Recipe` column so the next new column can't silently regress the backup path.
- `cb88324` — `scan_photos` catches `anthropic.AnthropicError` (base class) so a missing API key
  surfaces the friendly ScanError instead of a raw 500 (#4); `messages.parse` now passes
  `output_config={"effort": "medium"}` — transcription doesn't need high effort (#8). Verified
  supported in the installed SDK (anthropic 0.116.0) before adding.
- `ed603fd` — Deleted `migrations/001_add_ratings_and_cook_time.py`, a strict subset of
  `RECIPE_COLUMNS_ADDED_AFTER_INITIAL_RELEASE`; schema sync now lives solely in `app/db.py`'s
  self-healing startup path (#6).
- `6e2fda6` — Bookshelf's unfiled check is a `LIMIT 1` existence query instead of fetching every
  unfiled recipe; the SQLite connect hook adds `PRAGMA busy_timeout=5000` next to WAL to avoid
  "database is locked" with two phones writing (#9).
- `dbde0ec` — `/photos/{name}` delegates to `images.resolve_photo_path()` (deleting main.py's
  duplicate regex); `save_upload`/`crop_and_rotate` share a `_write_photo()` helper (#10). Pure
  dedupe, locked in with new 404/path-traversal/output-shape tests.
- `b8215db` — Blocking Claude + PIL calls in async endpoints wrapped in `run_in_threadpool` so a
  30s+ scan no longer freezes every other request (#2); `create_recipe` is now flush + single
  commit, so a mid-create failure can't leave an orphaned recipe row (#3).
- `7362698` — Unreferenced `Tag` rows are garbage-collected on retag and recipe delete, so dead
  chips stop rendering (#7); the thrice-repeated ingredient-lines+tag-names block is now
  `_load_recipe_parts()` (#11); moving a recipe to another cookbook reassigns `manual_position`
  via `_next_manual_position()` (#12).
- `3e80fec` — Settings page gained a "Clean up unused photos" action: `referenced_photo_paths()`
  extracted from `build_export`, and `POST /settings/cleanup-photos` deletes only unreferenced
  plain files directly inside the photos dir (symlinks/out-of-dir skipped; a test proves a
  `data.db` stand-in survives) (#5).

**Deliberately not changed** (per the review's own judgment): diet filtering stays a Python-side
post-filter (fine at household scale), the image downscale limits were already right, and no
auth/CSRF was added (LAN-only single-user app — keep it off the public internet).

**Verify**
- `pytest -q` green: 124 → 144 passed across the batch (each package verified on its own test
  files while agents ran in parallel, full suite between waves and before each commit).
- Flagged for real-world checking by the owner: whether `effort: medium` dents scan transcription
  quality on a real cookbook page (easy revert), and a first press of the cleanup button on the
  real container reporting a plausible removal count.

## M28 — Scan guesses dietary restrictions and suggests curated tags

Owner asked for the scan feature to make a best guess at dietary restrictions and suggest tags,
supplying a four-category tag taxonomy (meal type; time/equipment/technique; cuisine & flavor;
occasion & season) and inviting additions. Executed by a delegated Sonnet subagent, same
orchestration pattern as the code-review batch. Along the way a latent bug surfaced: `populateForm`
read `data.tags` while the scan result carried `suggested_tags`, so the 1–3 free-form tags Claude
was already suggesting since M3-era scanning never actually reached the review form — the new
wiring is the first time tag suggestions are visible to the user at all.

**What changed:**
- New `app/tags.py` — `TAG_VOCABULARY`, four categories as the single source of truth (mirroring
  `app/diets.py`): meal type (Breakfast … Cocktail, plus Appetizer/Side Dish added beyond the
  owner's list), time & technique (Under 30 Minutes, No-Cook, One-Pot, Sheet-Pan, Slow-Cooker,
  Instant-Pot, Air-Fryer, Grill, Make-Ahead), cuisine & flavor (owner's list plus Indian and
  American), occasion & season (all four seasons, Holiday, Meal Prep, Entertaining, Date Night,
  Kid-Friendly). Combined entries from the owner's draft were split into one-name-per-tag
  ("One-Pot or Sheet-Pan" → two tags; "Holiday or Thanksgiving" → Holiday).
- `ParsedRecipe.diets` (new `ParsedDiet` schema) uses the exact `[{"diet": slug, "modified": bool}]`
  shape the form chips and `_clean_diets` already handle, so no new JS and no new server
  validation were needed — the guesses flow into the existing 3-state diet chips on the review
  form.
- `EXTRACTION_PROMPT` is now built by `_build_extraction_prompt(existing_tags)`: tags must come
  ONLY from the rendered vocabulary or the user's existing tags (2–6, clearly supported by the
  page, never invented); diets are conservative — included only when the printed ingredients
  clearly support compatibility (allergy-adjacent claims; omit when uncertain), `modified: true`
  only when the page itself prints a substitution note, vegan implies vegetarian + dairy-free.
- The scan endpoint now fetches existing `Tag` names and passes them through `run_in_threadpool`
  to `scan_photos`, so suggestions prefer the household's established tag names over
  near-duplicates. The existing-tags prompt line dedupes case-insensitively against the
  vocabulary.
- `populateForm` fills `#f-tags` from `data.tags || data.suggested_tags` — the one-line fix for
  the latent bug above.

**Verify**
- `node --check app/static/app.js` clean; `pytest -q` green, 144 → 149 (new tests: diets+tags in
  the scan JSON response, existing-tags line present/absent in the outgoing prompt, vocabulary
  rendered into the prompt, and DB tag names flowing route → scan_photos).
- Not verified live: actual guess quality on a real cookbook page (diet conservatism and tag
  pickiness are prompt-enforced only) — worth watching the first few real scans, same as any
  prompt change; the owner reviews every guess on the form before saving either way.

### Follow-up — no tags suggested for a salsa recipe

The owner's first real scan after M28 produced good diet guesses (vegetarian/vegan both applicable) but zero tag suggestions. Root cause: the tag rule required tags "clearly supported by what's on the page" inside a prompt globally framed as faithful transcription — classification tags like "Mexican" never literally appear on a salsa recipe, so the model was correctly suggesting nothing (it was following the rules, even though those rules were too strict). Diets worked because their rule explicitly licensed judgment from the ingredient list; tags had no such permission.

Fix: the tag bullet in `_build_extraction_prompt` now frames `suggested_tags` as classification, not transcription — tag words need not appear on the page, and the rule now explicitly encourages "always include a meal type, plus a cuisine/flavor tag when identifiable (e.g. a salsa recipe is 'Mexican' and likely 'Spicy' even though the page never prints those words)." The closing "Do not guess" rule is simultaneously rescoped to transcribed fields only, with a parenthetical clarifying that `suggested_tags` and `diets` are judgment calls governed by their own rules, not transcription.

**Verify**
- `pytest -q` green (149 → 151 passed — added three new assertions covering the key phrase changes: "classification, not transcription", "tag word does not need to appear", "Do not guess transcribed values").
- Not verified live: this is a pure prompt reframing aimed at loosening the tag rule's grip; same caveat as M28 — real-scan quality is prompt-enforced only, so the next real scan is the true test.

### Follow-up 2 — tags still missing; cause was deployment, not the model

After the classification-framing fix, the owner rescanned and still saw no tags, and shared the actual page photo (a molcajete salsa). Rather than iterating blind on the prompt, the orchestrator ran the photo through the real scan pipeline locally (`prepare_for_api` + `scan_photos`, live API, current prompt) — Claude returned Mexican / Spicy / Appetizer / Make-Ahead / Side Dish plus all five diets (correct: the recipe is entirely vegetables), title, page 35. So the model and prompt were fine; the running container simply predated commit `e92663d` — it had M28's frontend (confirmed by curling the live container's app.js and finding the `suggested_tags` wiring) but the old page-evidence-only tag rule. Remedy: rebuild the container.

The investigation exposed a second latent hazard: static assets were served with no cache-busting, so even after a rebuild, iOS Safari could keep serving a stale `app.js` indefinitely — silently reproducing the same "backend fixed, phone shows nothing" symptom on any future front-end change. Shipped as commit `7a78be8` (delegated to a Sonnet subagent): `base.html`'s four static references now go through a new `static_url()` Jinja global that appends `?v=<first 8 hex of md5 of the file bytes>`, computed once at startup (`build_static_hashes` walking `app/static/`), graceful fallback to an unversioned URL for unknown files. The manifest's internal icon paths were deliberately left alone.

**Verify**
- `pytest -q` green, 151 → 154 (versioned-URL regex on GET /, missing-file fallback, missing-dir fallback).
- Live proof of the model side: the owner's actual salsa page produced the tag/diet output above via the real API with the current prompt.
- Remaining owner action: rebuild/restart the container (`podman compose up -d --build` or docker equivalent) to pick up everything since its last build.

## M29 — Ratings editable in place on the recipe detail page

Owner asked for overall rating, taste, and effort to be changeable without opening edit mode. Executed by a delegated Sonnet subagent (same orchestration pattern as M28 and the code-review batch). One wrinkle worth recording: the detail page previously hid any unset rating row entirely (`{% if recipe.overall_rating %}`...), so inline editing also required always rendering all three rows — otherwise an unrated recipe could never be rated inline.

**What changed:**
- New `PATCH /api/recipes/{id}/ratings` (`RecipeRatingsIn`: three `int | None` fields, `Field(ge=1, le=5)` so out-of-range 422s before anything persists). The client always sends all three current values and the server assigns all three (null clears) in one commit — a deliberate whole-triple contract instead of true sparse-PATCH semantics, avoiding an "absent vs null" sentinel. 404 for a missing recipe. The heavyweight `PUT /api/recipes/{id}` (full recipe payload) was the wrong tool for a one-tap change.
- `recipe_detail.html`: the `.ratings-display` block is now unconditional; the three rows carry the same star-widget / segmented-control markup as `_recipe_form_fields.html` (so existing CSS applies), with initial state rendered server-side via Jinja (`data-value` + `filled`/`active` classes matching exactly what `setStarRating`/`setSegmentedControl` produce) — no JS init pass needed; recipe id rides on `data-recipe-id`.
- `app.js`: `wireStarRating`/`wireSegmentedControl` gained an optional `onChange(next, previous)` callback fired only from the click handler — the four pre-existing call sites pass nothing, so form and filter behavior is byte-identical. A guarded `wireDetailRatings()` IIFE PATCHes all three values on any change, `showToast("Saved.")` on success, revert-the-touched-widget + error toast on failure.
- Small CSS additions to make the form-designed widgets sit in a horizontal label+widget `.rating-row` (including a `:has()` alignment rule for the segmented control).

**Verify**
- `node --check` clean; `pytest -q` green, 154 → 158 (PATCH happy path, null-clears, out-of-range-persists-nothing, 404; plus the unrated-recipe-renders-all-three-widgets regression — two older tests updated in place since they asserted the old read-only `★★★★☆` markup).
- Not verified live (no browser automation here, as usual): the actual tap → toast → persist loop and the revert-on-failure path on a phone; the owner needs a container rebuild to see it, and the M-cache-busting from the salsa follow-up means the fresh app.js arrives without cache tricks.

### Follow-up — effort control redesigned as a 5-setpoint slider

After trying M29 live, the owner found the 5-button segmented effort control bulky next to the inline star ratings and asked for a slider with 5 setpoints. Applied in both places the control appeared — the shared recipe form partial and the detail page — since keeping two different effort widgets would have been worse than either; the filter bar's dual-range effort slider (M26) was left alone, and the new single-thumb control visually rhymes with it. Executed by a delegated Sonnet subagent.

The design wrinkle a slider introduces over buttons: the thumb always sits somewhere, so "not rated" became an explicit state — `.unset` class muting the track with the thumb parked at 3, a "Not rated" label, and an icon clear button (rendered only when a value is set) as the way back to unrated. The old `data-value` container contract ("" or "1".."5") and the `onChange(next, prev)` commit-on-release semantics were preserved exactly, so `populateForm`/`serializeForm`/the detail page's PATCH wiring needed only function-name swaps (`wireSegmentedControl`/`setSegmentedControl` deleted after grep confirmed no other consumers; the `.segment` CSS rules removed the same way, with `.view-toggle-btn`/`.scale-btn` verified unrelated and kept). Five setpoint dots are plain CSS under the native range input (datalist tick rendering is too inconsistent across browsers); `accent-color` keeps the MD3 primary without custom track redraws.

**Verify**
- `node --check` clean; `pytest -q` green at 158 (two markup assertions updated from segment classes to slider state: seeded `value` + label for a rated recipe, `.unset` + "Not rated" for an unrated one).
- Not verified live (no browser automation): drag/snap feel, the muted-unset → first-drag transition, and clear-button behavior on a phone — owner rebuild + tap-through is the real test, same as M29.

## M30 — Shopping list: "Copy for Apple Reminders"

Owner asked for a shopping-list button that outputs the list in Markdown checkbox form (`- [ ] item — qty`), which Apple Reminders turns into one reminder per line on paste. Executed by a delegated Sonnet subagent (commit `35cc98a`). Landed as a pure client-side variant of the existing "Copy as text" flow: the copy logic was refactored into a shared prefix-aware helper (`copyShoppingList(prefix)`) fetching the same server-rendered `/api/shopping-list/text` (unchecked items only, same ordering/format), so both buttons share one code path including the clipboard-attempt-then-modal-fallback shape that exists because clipboard APIs are unreliable on insecure LAN origins. New `#copy-reminders-btn` sits beside the old button in `.shopping-actions`.

**Verify**
- `node --check` clean; `pytest -q` green, 158 → 159 (render assertion for the new button).
- Not verified live: the actual paste-into-Reminders round trip on an iPhone — the `- [ ] ` per-line convention is what Reminders parses, but the owner's paste is the real test.

### Follow-up — Reminders ignores Markdown; ship a rich HTML list on the clipboard

The owner tried M30 and the paste didn't split into reminders — but noticed copying a checklist from Apple Notes into Reminders does work, and correctly guessed Notes carries "magic sauce" the web copy lacked. Exactly right: the iOS pasteboard holds multiple representations, and Notes includes a rich HTML/RTF list structure — that structure, not any text convention, is what Reminders splits on. Markdown `- [ ] ` means nothing to it. Compounding it, over the app's plain-HTTP LAN origin the modern clipboard API isn't even available, so M30's copy went out via the manual-textarea modal: plain text only, by nature.

The Reminders button now builds its item list synchronously from the rendered DOM (`.shopping-item:not(.checked)`, formatted to match `export_text()` exactly since the template renders the same `format_quantity` string) — synchronous because iOS only honors copy commands issued inside the original tap, and the old code awaited a fetch first. It then copies a real `<ul><li>` HTML flavor: `ClipboardItem` with both text/html and text/plain on secure contexts, and on the realistic LAN path the classic hidden-selectable-node + `document.execCommand("copy")` trick, which puts the HTML flavor on the pasteboard even on insecure origins. Old modal remains the last-resort fallback; the shopping page also gained the `#toast` div it never had, for the "Copied." confirmation. "Copy as text" is untouched.

**Verify**
- `node --check` clean; `pytest -q` green, 159 → 160 (toast-div render assertion).
- The decisive test is the owner's: rebuild, tap, paste into Reminders — the HTML-list flavor is the same mechanism Notes uses, but Reminders' paste handling isn't documented, so if it still doesn't split, the next lever is matching Notes' RTF flavor instead.
