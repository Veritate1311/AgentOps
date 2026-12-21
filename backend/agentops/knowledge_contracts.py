"""Bounded JSON transport for UTF-8 text uploads; no file paths or executable parsers."""

import base64
import binascii
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator

from .agents import StrictModel

DOCUMENT_BYTES = 256 * 1024
SOURCE_BYTES = 5 * 1024 * 1024
MAX_DOCUMENTS = 100
MAX_SOURCE_REVISIONS = 1000
MAX_DOCUMENT_REVISIONS = 100
CHUNK_CHARS = 2000


def safe_text(value):
    try:
        value.encode("utf-8")
    except UnicodeError:
        raise ValueError("Use valid UTF-8 text")
    if "\x00" in value:
        raise ValueError("NUL characters are not supported")
    return value


class SourceFields(StrictModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=1000)
    enabled: bool = Field(default=True, strict=True)
    _text = field_validator("name", "description")(safe_text)


class CreateSource(SourceFields):
    request_id: UUID


class UpdateSource(SourceFields):
    expected_revision: int = Field(ge=1, strict=True)


class GrantSource(StrictModel):
    access: Literal["reader", "contributor"] = "reader"
    enabled: bool = Field(default=True, strict=True)
    expected_revision: int | None = Field(default=None, ge=1, strict=True)


class UploadDocument(StrictModel):
    filename: str = Field(min_length=1, max_length=180)
    content_base64: str = Field(min_length=1, max_length=349528)
    request_id: UUID

    @field_validator("filename")
    @classmethod
    def filename_only(cls, value):
        safe_text(value)
        if (
            not value.lower().endswith((".txt", ".md"))
            or any(c in value for c in "/\\")
            or any(ord(c) < 32 or ord(c) == 127 for c in value)
            or value.startswith(".")
        ):
            raise ValueError("Use a plain .txt or .md filename")
        return value


class ReindexDocument(StrictModel):
    request_id: UUID
    expected_revision: int = Field(ge=0, strict=True)
    content_base64: str | None = Field(default=None, min_length=1, max_length=349528)


class SearchKnowledge(StrictModel):
    query: str = Field(min_length=1, max_length=200)
    limit: int = Field(default=5, ge=1, le=20, strict=True)
    _query = field_validator("query")(safe_text)


def decode_document(encoded):
    try:
        raw = base64.b64decode(encoded, validate=True)
        if not raw or len(raw) > DOCUMENT_BYTES:
            raise ValueError()
        content = raw.decode("utf-8")
        safe_text(content)
        if not content.strip() or any(ord(c) < 32 and c not in "\n\r\t" for c in content):
            raise ValueError()
    except (ValueError, UnicodeError, binascii.Error):
        raise ValueError("Provide nonempty UTF-8 text up to 256 KiB, encoded as base64")
    return content


def chunk_document(content):
    chunks, start = [], 0
    while start < len(content):
        end = min(start + CHUNK_CHARS, len(content))
        if end < len(content) and content[end - 1].isalnum() and content[end].isalnum():
            boundary = max(content.rfind(space, start, end) for space in (" ", "\n", "\t", "\r"))
            if boundary > start:
                end = boundary + 1
        chunks.append((start, end, content[start:end]))
        start = end
    return chunks
