from fastapi import UploadFile, HTTPException, status
from supabase import create_client, Client
import logging
import uuid

from app.config import settings

logger = logging.getLogger(__name__)

if settings.supabase_project_url and settings.supabase_service_role_key:
    supabase: Client = create_client(
        settings.supabase_project_url,
        settings.supabase_service_role_key
    )
else:
    supabase = None


# The bucket is public and shared by every tenant, so whatever is stored here
# is served from the project's own origin to anybody who asks. The client's
# Content-Type and filename decide none of that: the bytes do.
#
# Each entry is the file's magic prefix, the extension it is stored under, and
# the Content-Type it is served with. SVG is deliberately absent. It passed the
# old "image/" prefix test, and an SVG is a document that can carry script,
# which would then execute in the Supabase origin every tenant shares.
_IMAGE_SIGNATURES = (
    (b"\x89PNG\r\n\x1a\n", "png", "image/png"),
    (b"\xff\xd8\xff", "jpg", "image/jpeg"),
    (b"GIF87a", "gif", "image/gif"),
    (b"GIF89a", "gif", "image/gif"),
)

# 5 MB. A menu photo is far smaller, and without a cap one request can fill the
# bucket.
MAX_IMAGE_BYTES = 5 * 1024 * 1024


def _sniff_image(file_bytes: bytes) -> tuple[str, str]:
    """Return the (extension, content type) the bytes actually are.

    Raises 400 for anything not on the allowlist.
    """
    for prefix, extension, content_type in _IMAGE_SIGNATURES:
        if file_bytes.startswith(prefix):
            return extension, content_type

    # WEBP is "RIFF" + 4 size bytes + "WEBP", so it cannot be matched by a
    # plain prefix like the others.
    if file_bytes[:4] == b"RIFF" and file_bytes[8:12] == b"WEBP":
        return "webp", "image/webp"

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="File must be a PNG, JPEG, WEBP or GIF image",
    )


async def upload_image_to_supabase(file: UploadFile) -> str:
    if not supabase:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Supabase client is not configured")

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File must be an image")
    if len(file_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Image must be {MAX_IMAGE_BYTES // (1024 * 1024)} MB or smaller",
        )

    # Both the extension and the stored Content-Type come from the sniff, never
    # from the request. The client used to choose both, and the key was built
    # from its own filename, so it decided how the object would later be
    # served. The key is now uuid4 plus an allowlisted extension and nothing
    # the caller sent.
    file_extension, content_type = _sniff_image(file_bytes)
    unique_filename = f"{uuid.uuid4()}.{file_extension}"

    try:
        supabase.storage.from_("menu-images").upload(
            path=unique_filename,
            file=file_bytes,
            file_options={"content-type": content_type}
        )

        public_url = supabase.storage.from_("menu-images").get_public_url(unique_filename)

        return public_url
    
    except Exception as e:
        # The storage client's exception carries bucket names, internal URLs
        # and library internals. It goes to the log, never to the caller.
        logger.error(f"Image upload to Supabase Storage failed: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to upload the image")