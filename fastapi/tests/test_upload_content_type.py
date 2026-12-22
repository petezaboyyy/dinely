"""E: the upload path must trust the bytes, not the client.

The route accepted any file whose client-supplied Content-Type started with
"image/", took the stored extension verbatim from the client's filename, and
stored the caller's own MIME type as the object's Content-Type, into a bucket
created public and shared by every tenant. There was no byte inspection, no
extension allowlist and no size cap.

image/svg+xml passes a prefix test, and an SVG is a document that can carry
script, so a stored one executes in the Supabase project origin every tenant
shares. The same primitive hosts arbitrary content on the operator's trusted
domain. Admin is self-service here, since anyone can register a store, so
require_admin is not a meaningful barrier. A request with no Content-Type or
no filename raised AttributeError rather than a 400.

The invariant: the extension and the stored Content-Type are derived from the
file's own magic bytes against a fixed allowlist, the key is uuid4 plus that
extension and nothing the caller sent, and oversized or unrecognised content is
refused.
"""

import io

import pytest
from fastapi import HTTPException, UploadFile


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
GIF = b"GIF89a" + b"\x00" * 32
WEBP = b"RIFF" + b"\x00\x00\x00\x00" + b"WEBP" + b"\x00" * 32
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'


class _RecordingStorage:
    def __init__(self):
        self.uploads = []

    def from_(self, bucket):
        return self

    def upload(self, path, file, file_options):
        self.uploads.append({"path": path, "file": file, "file_options": file_options})

    def get_public_url(self, path):
        return f"https://project.invalid/storage/v1/object/public/menu-images/{path}"


@pytest.fixture
def storage(monkeypatch):
    from app.utilities import upload

    recorder = _RecordingStorage()
    monkeypatch.setattr(upload, "supabase", type("_C", (), {"storage": recorder})())
    return recorder


def _upload(content, filename="photo.png", content_type="image/png"):
    headers = {"content-type": content_type} if content_type else {}
    return UploadFile(filename=filename, file=io.BytesIO(content), headers=headers)


@pytest.mark.asyncio
@pytest.mark.parametrize("content, extension, stored_type", [
    (PNG, "png", "image/png"),
    (JPEG, "jpg", "image/jpeg"),
    (GIF, "gif", "image/gif"),
    (WEBP, "webp", "image/webp"),
])
async def test_the_allowlisted_formats_are_stored_as_what_they_are(
    storage, content, extension, stored_type
):
    from app.utilities.upload import upload_image_to_supabase

    await upload_image_to_supabase(_upload(content, filename="anything.bin",
                                           content_type="application/octet-stream"))

    written = storage.uploads[0]
    assert written["path"].endswith(f".{extension}")
    assert written["file_options"]["content-type"] == stored_type


@pytest.mark.asyncio
async def test_an_svg_is_refused(storage):
    """The whole reason the prefix test was not enough."""
    from app.utilities.upload import upload_image_to_supabase

    with pytest.raises(HTTPException) as raised:
        await upload_image_to_supabase(_upload(SVG, filename="logo.svg",
                                               content_type="image/svg+xml"))

    assert raised.value.status_code == 400
    assert storage.uploads == []


@pytest.mark.asyncio
async def test_a_claimed_image_that_is_not_one_is_refused(storage):
    from app.utilities.upload import upload_image_to_supabase

    with pytest.raises(HTTPException) as raised:
        await upload_image_to_supabase(_upload(b"#!/bin/sh\necho hi\n",
                                               filename="run.png",
                                               content_type="image/png"))

    assert raised.value.status_code == 400
    assert storage.uploads == []


@pytest.mark.asyncio
async def test_the_client_filename_never_reaches_the_key(storage):
    """The key used to be built from the caller's own filename, so the caller
    chose how the stored object would later be served."""
    from app.utilities.upload import upload_image_to_supabase

    await upload_image_to_supabase(
        _upload(PNG, filename="../../evil.html", content_type="text/html"))

    path = storage.uploads[0]["path"]
    assert path.endswith(".png")
    assert "evil" not in path
    assert "/" not in path
    assert ".." not in path


@pytest.mark.asyncio
async def test_a_missing_content_type_is_a_400_not_a_crash(storage):
    from app.utilities.upload import upload_image_to_supabase

    with pytest.raises(HTTPException):
        await upload_image_to_supabase(_upload(b"", filename=None, content_type=None))


@pytest.mark.asyncio
async def test_an_oversized_image_is_refused(storage):
    from app.utilities.upload import MAX_IMAGE_BYTES, upload_image_to_supabase

    oversized = PNG + b"\x00" * MAX_IMAGE_BYTES

    with pytest.raises(HTTPException) as raised:
        await upload_image_to_supabase(_upload(oversized))

    assert raised.value.status_code == 413
    assert storage.uploads == []
