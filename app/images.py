import io
import uuid

from PIL import Image, UnidentifiedImageError

from .config import settings

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_DIMENSION = 2000
JPEG_QUALITY = 85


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
