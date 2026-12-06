from __future__ import annotations

import hashlib
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Count, Sum
from django.db.models.functions import Coalesce
from django.http import FileResponse
from rest_framework import status
from rest_framework.decorators import api_view, renderer_classes
from rest_framework.renderers import JSONRenderer
from rest_framework.request import Request
from rest_framework.response import Response

from cases.models import (
    Attachment,
    Case,
)
from core.serializers import (
    attachment_json,
)

from ._common import _actor, _as_uuid, _bad, _case_access, _not_found

# --- Attachments (T2 P3) ---------------------------------------------------
#
# The highest-risk surface of the T2 wave: client-controlled bytes and a client-controlled
# filename. Two rules hold throughout — the client's name is *display data only* and never a path
# component, and the size is checked before a byte reaches permanent storage.

# Concrete types only. A wildcard like `application/octet-stream` is deliberately absent: it would
# declare nothing and defeat the content sniff below.
_ATTACHMENT_MIME_EXTENSIONS: dict[str, str] = {
    "text/plain": ".txt",
    "text/csv": ".csv",
    "text/markdown": ".md",
    "text/x-python": ".py",
    "application/json": ".json",
    "application/x-ndjson": ".ndjson",
    "application/pdf": ".pdf",
    "application/zip": ".zip",
    "application/xml": ".xml",
    "text/xml": ".xml",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/gif": ".gif",
}
_ATTACHMENT_ALLOWED_TYPES = frozenset(_ATTACHMENT_MIME_EXTENSIONS)

# Magic-byte signatures for the binary types above. A declared type that has a signature here must
# match the bytes; a text/JSON/XML type must instead decode as UTF-8 (the fallback in `_sniff`).
_ATTACHMENT_SIGNATURES = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
    (b"%PDF-", "application/pdf"),
    (b"PK\x03\x04", "application/zip"),
)


def _unsupported(message: str) -> Response:
    return Response(
        {"type": "UnsupportedMediaType", "message": message},
        status=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
    )


def _too_large(message: str) -> Response:
    return Response(
        {"type": "TooLarge", "message": message},
        status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
    )


def _safe_attachment_name(raw: str) -> str:
    """A display filename reduced to one harmless segment.

    The stored blob never uses this (see `_attachment_storage_path`), but it is stored and echoed in
    `Content-Disposition`, so `../../etc/passwd` or an embedded NUL must not survive into a header
    or a log line.
    """
    name = Path((raw or "").replace("\x00", "")).name.strip()
    if not name or name in {".", ".."}:
        return "attachment"
    return name[:255]


def _attachment_storage_path(content_type: str) -> str:
    """An opaque, collision-free storage key under the configured prefix.

    The extension comes from the validated content type (never from the client filename),
    so a crafted suffix cannot reintroduce a path separator. The stem is a server-side
    uuid4, so two uploads never share a blob.
    """
    prefix = getattr(settings, "ATTACHMENT_STORAGE_PREFIX", "attachments")
    suffix = _ATTACHMENT_MIME_EXTENSIONS[content_type]
    return f"{prefix}/{uuid4().hex}{suffix}"


def _sniff_attachment(content_type: str, data: bytes) -> bool:
    """True when `data` is consistent with the declared `content_type`.

    A file whose bytes start with a known signature must declare that signature's type (so PNG
    bytes sent as `text/plain`, or a PDF sent as `image/png`, is a 415). Anything the signature
    table does not know must at least decode as UTF-8 when it claims to be text-ish, which rejects
    a binary smuggled in under a text type. This is a sanity check, not a full MIME detector.
    """
    for signature, declared in _ATTACHMENT_SIGNATURES:
        if data.startswith(signature):
            return declared == content_type
    if content_type.startswith("text/") or content_type in {
        "application/json",
        "application/x-ndjson",
        "application/xml",
    }:
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            return False
    return True


def _find_attachment(case: Case, attachment_id: str) -> Attachment | None:
    """An attachment reached *through* its case, so a foreign case id cannot address it."""
    pk = _as_uuid(attachment_id)
    if pk is None:
        return None
    return Attachment.objects.filter(pk=pk, case=case).first()


@api_view(["POST"])
@renderer_classes([JSONRenderer])
def case_attachment_list(request: Request, case_id: str) -> Response:
    """`POST /api/v1/case/{idOrNumber}/attachments` — multipart upload (TheHive 5.8).

    Accepts one or more files under the repeated `attachments` field and answers with TheHive's
    wrapper `{"attachments": [...]}`, not a bare list. Every file is size-checked and
    content-checked **before** anything is written to storage, so a rejected upload leaves neither a
    blob nor a row (AC6.1-P3-a). The client's filename is stored as `name` only; the blob name is
    generated server-side with a canonical MIME-derived extension.
    """
    case = _case_access(request, case_id, write=True)
    if case is None:
        return _not_found("Case")
    uploads = request.FILES.getlist("attachments")
    if not uploads:
        return _bad("attachments is required", {"attachments": ["required"]})

    max_bytes = int(getattr(settings, "ATTACHMENT_MAX_BYTES", 25 * 1024 * 1024))
    max_files_per_request = int(getattr(settings, "ATTACHMENT_MAX_FILES_PER_REQUEST", 20))
    max_bytes_per_request = int(
        getattr(settings, "ATTACHMENT_MAX_BYTES_PER_REQUEST", 100 * 1024 * 1024)
    )
    max_files_per_case = int(getattr(settings, "ATTACHMENT_MAX_FILES_PER_CASE", 200))
    max_bytes_per_case = int(getattr(settings, "ATTACHMENT_MAX_BYTES_PER_CASE", 1024**3))

    if len(uploads) > max_files_per_request:
        return _bad(
            f"too many attachments: {len(uploads)} exceeds limit {max_files_per_request}",
            {"attachments": [f"max {max_files_per_request} files per request"]},
        )

    # Phase 1 — validate all of them before a single byte hits permanent storage.
    prepared: list[tuple[str, str, bytes]] = []
    total_bytes = 0
    for upload in uploads:
        content_type = (upload.content_type or "").split(";")[0].strip().lower()
        if content_type not in _ATTACHMENT_ALLOWED_TYPES:
            return _unsupported(f"content type {content_type or 'unknown'} is not allowed")
        if upload.size is None or upload.size > max_bytes:
            return _too_large(f"attachment exceeds {max_bytes} bytes")
        data = upload.read()
        if len(data) > max_bytes:
            return _too_large(f"attachment exceeds {max_bytes} bytes")
        if not data:
            return _bad("an empty file is not an attachment", {"attachments": ["empty"]})
        if not _sniff_attachment(content_type, data):
            return _unsupported(f"content does not match declared type {content_type}")
        total_bytes += len(data)
        if total_bytes > max_bytes_per_request:
            return _too_large(f"attachments exceed request limit of {max_bytes_per_request} bytes")
        prepared.append((_safe_attachment_name(upload.name or ""), content_type, data))

    # Phase 2 — re-check aggregate limits under lock, then write blobs and rows atomically.
    stored: list[str] = []
    attachments: list[Attachment] = []
    try:
        with transaction.atomic():
            locked_case = Case.objects.select_for_update().get(pk=case.pk)
            existing = Attachment.objects.filter(case=locked_case).aggregate(
                count=Count("pk"),
                total=Coalesce(Sum("size"), 0),
            )
            existing_count = int(existing["count"] or 0)
            existing_bytes = int(existing["total"] or 0)
            if existing_count + len(prepared) > max_files_per_case:
                return _bad(
                    f"case attachment count would exceed limit {max_files_per_case}",
                    {"attachments": [f"max {max_files_per_case} files per case"]},
                )
            if existing_bytes + total_bytes > max_bytes_per_case:
                return _too_large(
                    f"case attachments would exceed limit of {max_bytes_per_case} bytes"
                )

            for name, content_type, data in prepared:
                stored.append(
                    default_storage.save(_attachment_storage_path(content_type), ContentFile(data))
                )
                attachments.append(
                    Attachment.objects.create(
                        case=locked_case,
                        name=name,
                        content_type=content_type,
                        size=len(data),
                        sha256=hashlib.sha256(data).hexdigest(),
                        path=stored[-1],
                        created_by=_actor(request),
                    )
                )
    except Exception:
        for path in stored:
            default_storage.delete(path)
        raise
    return Response(
        {"attachments": [attachment_json(item) for item in attachments]},
        status=status.HTTP_201_CREATED,
    )


@api_view(["GET"])
@renderer_classes([JSONRenderer])
def case_attachment_download(request: Request, case_id: str, attachment_id: str) -> Response:
    """`GET .../attachment/{id}/download` — stream the blob under its original name (TheHive 5.8).

    Read access is enough. The response carries the stored `name` and `content_type`; the recorded
    `sha256` is what a caller (or a test) compares the body against to prove the same bytes came
    back (AC6.1-P3-b).
    """
    case = _case_access(request, case_id, write=False)
    if case is None:
        return _not_found("Case")
    attachment = _find_attachment(case, attachment_id)
    if attachment is None or not default_storage.exists(attachment.path):
        return _not_found("Attachment")
    return FileResponse(
        default_storage.open(attachment.path, "rb"),
        as_attachment=True,
        filename=attachment.name,
        content_type=attachment.content_type,
    )


@api_view(["DELETE"])
@renderer_classes([JSONRenderer])
def case_attachment_detail(request: Request, case_id: str, attachment_id: str) -> Response:
    """`DELETE /api/v1/case/{idOrNumber}/attachment/{id}` — remove a case attachment (TheHive 5.8).

    The row goes first: a missing blob must not turn a delete into a 500, and a row without a blob
    is a broken download while a blob without a row is only wasted bytes.
    """
    case = _case_access(request, case_id, write=True)
    if case is None:
        return _not_found("Case")
    attachment = _find_attachment(case, attachment_id)
    if attachment is None:
        return _not_found("Attachment")
    path = attachment.path
    attachment.delete()
    default_storage.delete(path)
    return Response(status=status.HTTP_204_NO_CONTENT)
