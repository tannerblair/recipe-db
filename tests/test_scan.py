import io
from types import SimpleNamespace

import anthropic
import httpx
import pytest
from PIL import Image

from app import claude
from app.schemas import ParsedDiet, ParsedIngredient, ParsedRecipe
from app.tags import TAG_VOCABULARY

FAKE_PARSED = ParsedRecipe(
    title="Tomato Soup",
    servings=4,
    page_number=42,
    cook_time_minutes=35,
    ingredients=[ParsedIngredient(quantity=2.0, unit="cup", name="tomato", note="diced")],
    steps=["Simmer the tomatoes.", "Blend until smooth."],
    notes="A family favorite; best with crusty bread.",
    suggested_tags=["soup"],
    diets=[ParsedDiet(diet="vegetarian"), ParsedDiet(diet="gluten_free", modified=True)],
)


def _make_jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (10, 10), (200, 50, 50)).save(buf, format="JPEG")
    return buf.getvalue()


# --- unit tests for app.claude.scan_photos ---------------------------------


def test_scan_photos_happy_path(monkeypatch):
    fake_response = SimpleNamespace(stop_reason="end_turn", parsed_output=FAKE_PARSED)
    monkeypatch.setattr(claude._client.messages, "parse", lambda **kwargs: fake_response)

    result = claude.scan_photos([_make_jpeg_bytes()])
    assert result == FAKE_PARSED


def test_scan_photos_refusal_raises_scan_error(monkeypatch):
    fake_response = SimpleNamespace(stop_reason="refusal", parsed_output=None)
    monkeypatch.setattr(claude._client.messages, "parse", lambda **kwargs: fake_response)

    with pytest.raises(claude.ScanError):
        claude.scan_photos([_make_jpeg_bytes()])


def test_scan_photos_none_parsed_output_raises_scan_error(monkeypatch):
    fake_response = SimpleNamespace(stop_reason="end_turn", parsed_output=None)
    monkeypatch.setattr(claude._client.messages, "parse", lambda **kwargs: fake_response)

    with pytest.raises(claude.ScanError):
        claude.scan_photos([_make_jpeg_bytes()])


def test_scan_photos_api_status_error_raises_scan_error(monkeypatch):
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    response = httpx.Response(status_code=529, request=request)
    error = anthropic.APIStatusError("overloaded", response=response, body=None)

    def raise_error(**kwargs):
        raise error

    monkeypatch.setattr(claude._client.messages, "parse", raise_error)

    with pytest.raises(claude.ScanError):
        claude.scan_photos([_make_jpeg_bytes()])


def test_scan_photos_connection_error_raises_scan_error(monkeypatch):
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    error = anthropic.APIConnectionError(message="Could not connect", request=request)

    def raise_error(**kwargs):
        raise error

    monkeypatch.setattr(claude._client.messages, "parse", raise_error)

    with pytest.raises(claude.ScanError):
        claude.scan_photos([_make_jpeg_bytes()])


def test_scan_photos_missing_credentials_raises_scan_error(monkeypatch):
    # The SDK raises its base AnthropicError (not APIConnectionError/APIStatusError)
    # at auth-resolution time when no API key can be found, e.g. no ANTHROPIC_API_KEY.
    error = anthropic.AnthropicError(
        "Could not resolve authentication method. Expected either api_key or auth_token to be set."
    )

    def raise_error(**kwargs):
        raise error

    monkeypatch.setattr(claude._client.messages, "parse", raise_error)

    with pytest.raises(claude.ScanError):
        claude.scan_photos([_make_jpeg_bytes()])


def _captured_prompt_text(kwargs) -> str:
    content = kwargs["messages"][0]["content"]
    text_blocks = [block["text"] for block in content if block["type"] == "text"]
    assert len(text_blocks) == 1
    return text_blocks[0]


def test_scan_photos_includes_existing_tags_in_prompt(monkeypatch):
    fake_response = SimpleNamespace(stop_reason="end_turn", parsed_output=FAKE_PARSED)
    captured = {}

    def fake_parse(**kwargs):
        captured.update(kwargs)
        return fake_response

    monkeypatch.setattr(claude._client.messages, "parse", fake_parse)

    claude.scan_photos([_make_jpeg_bytes()], ["Family Favorite"])

    prompt_text = _captured_prompt_text(captured)
    assert "Family Favorite" in prompt_text
    assert "The user's existing tags -- prefer these when applicable" in prompt_text


def test_scan_photos_omits_existing_tags_line_when_none(monkeypatch):
    fake_response = SimpleNamespace(stop_reason="end_turn", parsed_output=FAKE_PARSED)
    captured = {}

    def fake_parse(**kwargs):
        captured.update(kwargs)
        return fake_response

    monkeypatch.setattr(claude._client.messages, "parse", fake_parse)

    claude.scan_photos([_make_jpeg_bytes()])

    prompt_text = _captured_prompt_text(captured)
    assert "The user's existing tags -- prefer these when applicable" not in prompt_text


def test_scan_photos_prompt_includes_tag_vocabulary(monkeypatch):
    fake_response = SimpleNamespace(stop_reason="end_turn", parsed_output=FAKE_PARSED)
    captured = {}

    def fake_parse(**kwargs):
        captured.update(kwargs)
        return fake_response

    monkeypatch.setattr(claude._client.messages, "parse", fake_parse)

    claude.scan_photos([_make_jpeg_bytes()])

    prompt_text = _captured_prompt_text(captured)
    assert "Instant-Pot" in prompt_text
    assert "Mediterranean" in prompt_text
    assert TAG_VOCABULARY["Meal type"][0] in prompt_text


def test_scan_photos_prompt_frames_tags_as_classification(monkeypatch):
    fake_response = SimpleNamespace(stop_reason="end_turn", parsed_output=FAKE_PARSED)
    captured = {}

    def fake_parse(**kwargs):
        captured.update(kwargs)
        return fake_response

    monkeypatch.setattr(claude._client.messages, "parse", fake_parse)

    claude.scan_photos([_make_jpeg_bytes()])

    prompt_text = _captured_prompt_text(captured)
    assert "classification, not transcription" in prompt_text
    assert "does not need to appear anywhere on" in prompt_text


def test_scan_photos_prompt_describes_notes_transcription(monkeypatch):
    fake_response = SimpleNamespace(stop_reason="end_turn", parsed_output=FAKE_PARSED)
    captured = {}

    def fake_parse(**kwargs):
        captured.update(kwargs)
        return fake_response

    monkeypatch.setattr(claude._client.messages, "parse", fake_parse)

    claude.scan_photos([_make_jpeg_bytes()])

    prompt_text = _captured_prompt_text(captured)
    assert "`notes` captures supplementary prose" in prompt_text
    assert "headnote" in prompt_text


def test_scan_photos_prompt_scopes_do_not_guess_to_transcribed_fields(monkeypatch):
    fake_response = SimpleNamespace(stop_reason="end_turn", parsed_output=FAKE_PARSED)
    captured = {}

    def fake_parse(**kwargs):
        captured.update(kwargs)
        return fake_response

    monkeypatch.setattr(claude._client.messages, "parse", fake_parse)

    claude.scan_photos([_make_jpeg_bytes()])

    prompt_text = _captured_prompt_text(captured)
    assert "Do not guess transcribed values" in prompt_text
    assert "suggested_tags` and `diets` are\n  judgment calls" in prompt_text


# --- route tests for POST /api/scan ----------------------------------------


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (10, 10), (0, 128, 255)).save(buf, format="PNG")
    return buf.getvalue()


def test_api_scan_happy_path(client, monkeypatch):
    monkeypatch.setattr(claude, "scan_photos", lambda images, tags=None: FAKE_PARSED)

    files = [("photos", ("page1.png", _make_png_bytes(), "image/png"))]
    resp = client.post("/api/scan", files=files)

    assert resp.status_code == 200
    body = resp.json()
    assert body["parsed"]["title"] == "Tomato Soup"
    assert body["parsed"]["ingredients"][0]["name"] == "tomato"
    assert body["parsed"]["cook_time_minutes"] == 35
    assert body["parsed"]["notes"] == "A family favorite; best with crusty bread."
    assert len(body["source_photos"]) == 1
    assert body["source_photos"][0].startswith("photos/")


def test_api_scan_error_returns_502_with_message(client, monkeypatch):
    def raise_scan_error(images, tags=None):
        raise claude.ScanError("The page could not be parsed. Enter the recipe manually.")

    monkeypatch.setattr(claude, "scan_photos", raise_scan_error)

    files = [("photos", ("page1.png", _make_png_bytes(), "image/png"))]
    resp = client.post("/api/scan", files=files)

    assert resp.status_code == 502
    body = resp.json()
    assert "Enter the recipe manually" in body["detail"]
    assert len(body["source_photos"]) == 1


def test_api_scan_refusal_surfaces_same_error_message(client, monkeypatch):
    def raise_scan_error(images, tags=None):
        raise claude.ScanError("The page could not be parsed. Enter the recipe manually.")

    monkeypatch.setattr(claude, "scan_photos", raise_scan_error)

    files = [("photos", ("page1.png", _make_png_bytes(), "image/png"))]
    resp = client.post("/api/scan", files=files)

    assert resp.status_code == 502
    assert resp.json()["detail"] == "The page could not be parsed. Enter the recipe manually."


def test_api_scan_rejects_invalid_image(client, monkeypatch):
    monkeypatch.setattr(claude, "scan_photos", lambda images, tags=None: FAKE_PARSED)

    files = [("photos", ("not-an-image.png", b"not an image", "image/png"))]
    resp = client.post("/api/scan", files=files)

    assert resp.status_code == 400


def test_api_scan_response_includes_diets_and_suggested_tags(client, monkeypatch):
    monkeypatch.setattr(claude, "scan_photos", lambda images, tags=None: FAKE_PARSED)

    files = [("photos", ("page1.png", _make_png_bytes(), "image/png"))]
    resp = client.post("/api/scan", files=files)

    assert resp.status_code == 200
    body = resp.json()
    assert body["parsed"]["suggested_tags"] == ["soup"]
    assert body["parsed"]["diets"] == [
        {"diet": "vegetarian", "modified": False},
        {"diet": "gluten_free", "modified": True},
    ]


def test_api_scan_passes_existing_tag_names_to_scan_photos(client, session, monkeypatch):
    from app.models import Tag

    session.add(Tag(name="family favorite"))
    session.commit()

    captured = {}

    def fake_scan_photos(images, tags=None):
        captured["tags"] = tags
        return FAKE_PARSED

    monkeypatch.setattr(claude, "scan_photos", fake_scan_photos)

    files = [("photos", ("page1.png", _make_png_bytes(), "image/png"))]
    resp = client.post("/api/scan", files=files)

    assert resp.status_code == 200
    assert captured["tags"] == ["family favorite"]
