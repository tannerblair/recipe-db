import json
import zipfile

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse, Response
from sqlmodel import Session

from .. import export
from ..config import settings
from ..db import get_session

router = APIRouter()


@router.get("/settings")
def settings_page(request: Request):
    return request.app.state.templates.TemplateResponse(request, "settings.html", {})


@router.get("/api/export")
def export_data(session: Session = Depends(get_session)):
    archive_bytes = export.build_export(session)
    return Response(
        content=archive_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=recipe-db-export.zip"},
    )


@router.post("/api/import")
async def import_data(
    archive: UploadFile = File(...),
    dry_run: bool = Form(False),
    session: Session = Depends(get_session),
):
    archive_bytes = await archive.read()
    try:
        if dry_run:
            summary = export.preview_import(session, archive_bytes)
        else:
            summary = export.apply_import(session, archive_bytes)
    except (zipfile.BadZipFile, KeyError, json.JSONDecodeError) as e:
        raise HTTPException(status_code=400, detail="Invalid import archive.") from e

    return {
        "cookbooks_created": summary.cookbooks_created,
        "tags_created": summary.tags_created,
        "recipes_created": summary.recipes_created,
        "recipes_skipped": summary.recipes_skipped,
        "dry_run": dry_run,
    }


@router.post("/settings/cleanup-photos")
def cleanup_photos(session: Session = Depends(get_session)):
    """Delete photo files under DATA_DIR/photos that no cookbook or recipe references.
    Only plain files directly inside the photos directory are considered; symlinks and
    anything resolving outside it are left alone, and nothing else in DATA_DIR (e.g.
    data.db) is ever touched."""
    referenced = export.referenced_photo_paths(session)
    photos_dir = (settings.data_dir / "photos").resolve()

    removed = 0
    if photos_dir.is_dir():
        for entry in sorted(photos_dir.iterdir()):
            if entry.is_symlink() or not entry.is_file():
                continue
            if entry.resolve().parent != photos_dir:
                continue
            if f"photos/{entry.name}" in referenced:
                continue
            entry.unlink()
            removed += 1

    return RedirectResponse(url=f"/settings?photos_removed={removed}", status_code=303)
