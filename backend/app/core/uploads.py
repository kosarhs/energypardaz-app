"""
Minimal local file storage for admin-uploaded campaign banner images -
spec §7's "Admin - Notification Campaigns" form needs a real image upload
(not just a pasted URL). No S3/object-storage integration exists yet
(spec §2 lists exactly one provider per integration, and file storage
isn't one of them), so this just writes to a local directory that's
served back out as static files by `main.py`'s `StaticFiles` mount.

Deliberately lives OUTSIDE `app/` (at the backend project root, sibling to
`app/`, `tests/`, `alembic/`) - see the Dockerfile's `--reload-dir app`:
uvicorn's reloader only watches the `app/` package, so uploading an image
here never triggers a dev-server restart.
"""

import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

# `parents[2]` from .../app/core/uploads.py -> app/core -> app (package) -> backend root.
BACKEND_ROOT = Path(__file__).resolve().parents[2]
UPLOAD_ROOT = BACKEND_ROOT / "uploads"
CAMPAIGN_IMAGE_DIR = UPLOAD_ROOT / "campaigns"

_ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
_MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB - a banner has no business being bigger than this.


def save_campaign_image(file: UploadFile) -> str:
    """
    Validates and persists an uploaded campaign banner, returning a
    path (e.g. `/uploads/campaigns/<uuid>.png`) relative to this API's own
    origin - the router combines it with the request's base URL to hand
    the frontend back a URL it can put directly into `image_url`.
    """
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Only image files are allowed."
        )

    extension = Path(file.filename or "").suffix.lower()
    if extension not in _ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported image extension. Allowed: {sorted(_ALLOWED_IMAGE_EXTENSIONS)}.",
        )

    contents = file.file.read()
    if len(contents) > _MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Image must be smaller than 5MB."
        )

    CAMPAIGN_IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    # A generated name (not the client-supplied filename) sidesteps any
    # path-traversal/collision concerns entirely.
    filename = f"{uuid.uuid4()}{extension}"
    (CAMPAIGN_IMAGE_DIR / filename).write_bytes(contents)

    return f"/uploads/campaigns/{filename}"
