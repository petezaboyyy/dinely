"""B3: a failed image upload must not describe the storage backend.

upload_image_to_supabase interpolated the caught exception straight into the
HTTP detail, so a storage failure answered the caller with bucket names,
internal project URLs and library internals. The invariant: the exception goes
to the log, the caller gets a fixed sentence.
"""

import io

import pytest
from fastapi import HTTPException, UploadFile


LEAK = ("StorageApiError: bucket 'menu-images' at "
        "https://abcdefghijklm.supabase.co/storage/v1/object rejected the key, "
        "service_role token row-level security")


class _ExplodingStorage:
    def from_(self, bucket):
        raise RuntimeError(LEAK)


def _png_upload():
    return UploadFile(filename="photo.png", file=io.BytesIO(b"\x89PNG\r\n\x1a\n"),
                      headers={"content-type": "image/png"})


@pytest.mark.asyncio
async def test_a_storage_failure_is_not_echoed_to_the_caller(monkeypatch, caplog):
    from app.utilities import upload

    monkeypatch.setattr(upload, "supabase", type("_C", (), {"storage": _ExplodingStorage()})())

    with pytest.raises(HTTPException) as raised:
        await upload.upload_image_to_supabase(_png_upload())

    assert raised.value.status_code == 500
    detail = raised.value.detail
    assert LEAK not in detail
    assert "supabase.co" not in detail
    assert "menu-images" not in detail
    assert "service_role" not in detail
    assert detail == "Failed to upload the image"


@pytest.mark.asyncio
async def test_the_storage_failure_still_reaches_the_log(monkeypatch, caplog):
    """Suppressing the detail must not suppress the diagnosis."""
    from app.utilities import upload

    monkeypatch.setattr(upload, "supabase", type("_C", (), {"storage": _ExplodingStorage()})())

    with caplog.at_level("ERROR", logger="app.utilities.upload"):
        with pytest.raises(HTTPException):
            await upload.upload_image_to_supabase(_png_upload())

    assert any(LEAK in record.getMessage() for record in caplog.records)
