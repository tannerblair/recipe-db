import json
import zipfile

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from sqlmodel import Session

from .. import export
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
