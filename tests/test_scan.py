import io
from types import SimpleNamespace

import anthropic
import httpx
import pytest
from PIL import Image

from app import claude
from app.schemas import ParsedIngredient, ParsedRecipe

FAKE_PARSED = ParsedRecipe(
    title="Tomato Soup",
    servings=4,
    page_number=42,
    cook_time_minutes=35,
    ingredients=[ParsedIngredient(quantity=2.0, unit="cup", name="tomato", note="diced")],
    steps=["Simmer the tomatoes.", "Blend until smooth."],
    suggested_tags=["soup"],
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


# --- route tests for POST /api/scan ----------------------------------------


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (10, 10), (0, 128, 255)).save(buf, format="PNG")
    return buf.getvalue()


def test_api_scan_happy_path(client, monkeypatch):
    monkeypatch.setattr(claude, "scan_photos", lambda images: FAKE_PARSED)

    files = [("photos", ("page1.png", _make_png_bytes(), "image/png"))]
    resp = client.post("/api/scan", files=files)

    assert resp.status_code == 200
    body = resp.json()
    assert body["parsed"]["title"] == "Tomato Soup"
    assert body["parsed"]["ingredients"][0]["name"] == "tomato"
    assert body["parsed"]["cook_time_minutes"] == 35
    assert len(body["source_photos"]) == 1
    assert body["source_photos"][0].startswith("photos/")


def test_api_scan_error_returns_502_with_message(client, monkeypatch):
    def raise_scan_error(images):
        raise claude.ScanError("The page could not be parsed. Enter the recipe manually.")

    monkeypatch.setattr(claude, "scan_photos", raise_scan_error)

    files = [("photos", ("page1.png", _make_png_bytes(), "image/png"))]
    resp = client.post("/api/scan", files=files)

    assert resp.status_code == 502
    body = resp.json()
    assert "Enter the recipe manually" in body["detail"]
    assert len(body["source_photos"]) == 1


def test_api_scan_refusal_surfaces_same_error_message(client, monkeypatch):
    def raise_scan_error(images):
        raise claude.ScanError("The page could not be parsed. Enter the recipe manually.")

    monkeypatch.setattr(claude, "scan_photos", raise_scan_error)

    files = [("photos", ("page1.png", _make_png_bytes(), "image/png"))]
    resp = client.post("/api/scan", files=files)

    assert resp.status_code == 502
    assert resp.json()["detail"] == "The page could not be parsed. Enter the recipe manually."


def test_api_scan_rejects_invalid_image(client, monkeypatch):
    monkeypatch.setattr(claude, "scan_photos", lambda images: FAKE_PARSED)

    files = [("photos", ("not-an-image.png", b"not an image", "image/png"))]
    resp = client.post("/api/scan", files=files)

    assert resp.status_code == 400


# --- route tests for POST /api/scan-local -----------------------------------


def test_api_scan_local_happy_path(client, monkeypatch):
    from app import local_ocr

    monkeypatch.setattr(local_ocr, "extract_text", lambda img: "Tomato Soup\nSERVES 4\n")

    files = [("photos", ("page1.png", _make_png_bytes(), "image/png"))]
    resp = client.post("/api/scan-local", files=files)

    assert resp.status_code == 200
    body = resp.json()
    assert body["parsed"]["title"] == "Tomato Soup"
    assert body["parsed"]["servings"] == 4
    assert len(body["source_photos"]) == 1
    assert body["source_photos"][0].startswith("photos/")


def test_api_scan_local_never_fails_on_blank_text(client, monkeypatch):
    from app import local_ocr

    monkeypatch.setattr(local_ocr, "extract_text", lambda img: "")

    files = [("photos", ("page1.png", _make_png_bytes(), "image/png"))]
    resp = client.post("/api/scan-local", files=files)

    assert resp.status_code == 200
    assert resp.json()["parsed"]["title"] == ""


def test_api_scan_local_rejects_invalid_image(client):
    files = [("photos", ("not-an-image.png", b"not an image", "image/png"))]
    resp = client.post("/api/scan-local", files=files)

    assert resp.status_code == 400


# --- route tests for POST /api/scan-escalate ---------------------------------


def test_api_scan_escalate_happy_path(client, monkeypatch):
    monkeypatch.setattr(claude, "scan_photos", lambda images: FAKE_PARSED)

    scan_files = [("photos", ("page1.png", _make_png_bytes(), "image/png"))]
    local_resp = client.post("/api/scan-local", files=scan_files)
    source_photos = local_resp.json()["source_photos"]

    resp = client.post("/api/scan-escalate", json={"source_photos": source_photos})

    assert resp.status_code == 200
    body = resp.json()
    assert body["parsed"]["title"] == "Tomato Soup"
    assert body["source_photos"] == source_photos


def test_api_scan_escalate_error_returns_502(client, monkeypatch):
    def raise_scan_error(images):
        raise claude.ScanError("The page could not be parsed. Enter the recipe manually.")

    monkeypatch.setattr(claude, "scan_photos", raise_scan_error)

    scan_files = [("photos", ("page1.png", _make_png_bytes(), "image/png"))]
    local_resp = client.post("/api/scan-local", files=scan_files)
    source_photos = local_resp.json()["source_photos"]

    resp = client.post("/api/scan-escalate", json={"source_photos": source_photos})

    assert resp.status_code == 502
    assert resp.json()["source_photos"] == source_photos


def test_api_scan_escalate_rejects_invalid_source_path(client):
    resp = client.post(
        "/api/scan-escalate", json={"source_photos": ["photos/../../etc/passwd"]}
    )
    assert resp.status_code == 400


def test_api_scan_escalate_missing_photo_400(client):
    resp = client.post(
        "/api/scan-escalate",
        json={"source_photos": ["photos/00000000-0000-0000-0000-000000000000.jpg"]},
    )
    assert resp.status_code == 400
