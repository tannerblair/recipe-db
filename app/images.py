import io
import re
import uuid
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from .config import settings

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_DIMENSION = 2000
JPEG_QUALITY = 85

_PHOTO_PATH_RE = re.compile(
    r"^photos/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.jpg$"
)


def _downscale_and_encode(file_bytes: bytes) -> bytes:
    if len(file_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError("File exceeds the 20 MB upload limit.")
    try:
        image = Image.open(io.BytesIO(file_bytes))
        image.load()
    except (UnidentifiedImageError, OSError) as e:
        raise ValueError("File is not a valid image.") from e

    image = image.convert("RGB")
    long_edge = max(image.size)
    if long_edge > MAX_DIMENSION:
        scale = MAX_DIMENSION / long_edge
        new_size = (round(image.width * scale), round(image.height * scale))
        image = image.resize(new_size, Image.LANCZOS)

    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=JPEG_QUALITY)
    return buffer.getvalue()


def prepare_for_api(file_bytes: bytes) -> bytes:
    return _downscale_and_encode(file_bytes)


def save_upload(file_bytes: bytes) -> str:
    encoded = _downscale_and_encode(file_bytes)
    photos_dir = settings.data_dir / "photos"
    photos_dir.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4()}.jpg"
    (photos_dir / name).write_bytes(encoded)
    return f"photos/{name}"


def resolve_photo_path(relative_path: str) -> Path:
    """Validate a stored relative photo path (e.g. 'photos/<uuid>.jpg') and resolve it
    to an absolute path under DATA_DIR. Raises ValueError if it doesn't match the
    expected convention -- guards against path traversal from client-supplied paths."""
    if not _PHOTO_PATH_RE.match(relative_path):
        raise ValueError("Invalid photo path.")
    return settings.data_dir / relative_path


def crop_and_rotate(
    source_relative_path: str, box: tuple[int, int, int, int], angle: int = 0
) -> str:
    """Crop+rotate an already-saved photo and save the result as a new photo.

    `angle` is applied (clockwise, expanding the canvas) before `box` is used to crop,
    so `box` is expressed in the coordinate system of the ROTATED image -- matching how
    a crop UI would show the user the already-rotated preview before letting them drag
    a crop rectangle over it.
    """
    angle = angle % 360
    if angle % 90 != 0:
        raise ValueError("Angle must be a multiple of 90 degrees.")

    source_path = resolve_photo_path(source_relative_path)
    if not source_path.is_file():
        raise ValueError("Source photo not found.")

    image = Image.open(source_path)
    image = image.convert("RGB")
    if angle:
        image = image.rotate(-angle, expand=True)

    width, height = image.size
    left, top, right, bottom = box
    left = max(0, min(left, width))
    top = max(0, min(top, height))
    right = max(left + 1, min(right, width))
    bottom = max(top + 1, min(bottom, height))
    image = image.crop((left, top, right, bottom))

    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=JPEG_QUALITY)
    encoded = buffer.getvalue()

    photos_dir = settings.data_dir / "photos"
    photos_dir.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4()}.jpg"
    (photos_dir / name).write_bytes(encoded)
    return f"photos/{name}"
