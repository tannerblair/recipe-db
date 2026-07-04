# Recipe DB

A self-hosted app for photographing recipes out of cookbooks, storing them as structured data,
and building a weekly shopping list. Single user, accessed from an iPhone browser over the home
network. See `SPEC.md` for the full functional spec and `PLAN.md` for how it was built.

## Local development

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
```

Local (non-AI) scanning uses [Tesseract](https://github.com/tesseract-ocr/tesseract) via
`pytesseract`, which wraps the system `tesseract` binary — install it separately, it's not a
Python package:

```bash
brew install tesseract   # macOS
# or: apt-get install tesseract-ocr   # Debian/Ubuntu
```

Create a `.env` file at the repo root (gitignored) with your Anthropic API key:

```
ANTHROPIC_API_KEY=sk-ant-...
```

Run the dev server:

```bash
set -a && source .env && set +a
DATA_DIR=./data uvicorn app.main:app --host 0.0.0.0 --port 8176 --reload
```

Visit `http://localhost:8176`, or from your phone (same WiFi network) `http://<mac-lan-ip>:8176`.
Run tests with `pytest -q`.

## Build the container image

```bash
podman build -t recipe-db -f Containerfile .
```

(`docker build -t recipe-db -f Containerfile .` also works — the image is Podman/Docker
agnostic.)

## MiniPC install (primary target: Bazzite via Podman + quadlet)

1. Build (or pull) the image so `localhost/recipe-db:latest` exists on the miniPC.
2. Copy the quadlet unit into place:
   ```bash
   mkdir -p ~/.config/containers/systemd/
   cp deploy/recipe-db.container ~/.config/containers/systemd/
   ```
3. Create the env file the quadlet references:
   ```bash
   mkdir -p ~/.config/recipe-db/
   cat > ~/.config/recipe-db/env <<'EOF'
   ANTHROPIC_API_KEY=sk-ant-...
   RECIPE_MODEL=claude-opus-4-8
   EOF
   ```
   `RECIPE_MODEL` is optional (see "Model switching" below).
4. Start it:
   ```bash
   systemctl --user daemon-reload
   systemctl --user start recipe-db
   ```
5. Let it run without an active login session:
   ```bash
   loginctl enable-linger $USER
   ```

The service restarts automatically (`Restart=always`) and survives `systemctl --user restart
recipe-db` or a reboot.

## Desktop fallback (docker-compose)

If you're not on the miniPC, `compose.yaml` runs the same image via Docker:

```bash
cat > .env <<'EOF'
ANTHROPIC_API_KEY=sk-ant-...
EOF
docker compose up -d --build
```

## Phone setup

Browse to `http://<minipc-or-desktop-ip>:8176` from your iPhone (same LAN). Tap Share → **Add to
Home Screen** for an app-like icon and standalone launch. There's no HTTPS and no login — this is
meant for a trusted home network only (see `SPEC.md` §8).

## Backup

All state — the SQLite database and every photo — lives under the mounted volume
(`~/recipe-db-data` for the quadlet, `./recipe-db-data` for compose). Back up that one directory
and you have everything; there's nothing else to restore.

## Scan modes: Local vs AI

The Scan page offers two modes:

- **Local** (default) — runs OCR on-device via Tesseract, then guesses at title/servings/
  ingredients/steps with simple heuristics. Free and instant, but noticeably less accurate on
  messy or multi-column cookbook layouts than the AI path — treat it as a rough first draft.
  A "Submit to AI instead" button appears after a local scan and re-runs the same photos through
  Claude without re-uploading them.
- **AI** — the original Claude vision + structured-output pipeline (see below for cost).

## Model switching and cost

Set `RECIPE_MODEL` in the env file to switch models — no code change needed. Rough cost per scan
(~2.5K input + ~1.5K output tokens):

| Model | Price (in/out per MTok) | Approx. cost/scan |
|---|---|---|
| `claude-opus-4-8` (default) | $5 / $25 | ≈ $0.05 |
| `claude-sonnet-5` | $3 / $15 | ≈ $0.03 |
| `claude-haiku-4-5` | $1 / $5 | ≈ $0.01 |
