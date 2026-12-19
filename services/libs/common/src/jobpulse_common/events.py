"""Event contracts for the two Kafka topics.

Every message carries a schema_version so consumers can reject (or adapt to) payloads they don't
understand instead of failing on them.
"""

import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, HttpUrl

SCHEMA_VERSION = 1

# Fixed namespace, so the same posting always gets the same id, in every environment.
_JOB_NAMESPACE = uuid.UUID("6f6b6f0e-8f5b-4c8e-9a3a-6a6f6270756c")


def job_id(source: str, source_id: str) -> uuid.UUID:
    """Deterministic id for a posting: re-ingesting it updates the row instead of duplicating it."""
    return uuid.uuid5(_JOB_NAMESPACE, f"{source}:{source_id}")


def _now() -> datetime:
    return datetime.now(UTC)


class RawJobPosting(BaseModel):
    """job-postings-raw: a posting exactly as the source API returned it."""

    schema_version: Literal[1] = SCHEMA_VERSION
    source: str
    source_id: str
    fetched_at: datetime = Field(default_factory=_now)
    payload: dict[str, Any]

    @property
    def key(self) -> str:
        return f"{self.source}:{self.source_id}"


class ParsedJobPosting(BaseModel):
    """job-postings-parsed: a posting normalized into one shape, whatever its source."""

    schema_version: Literal[1] = SCHEMA_VERSION
    id: uuid.UUID
    source: str
    source_id: str
    title: str
    company: str | None = None
    location: str | None = None
    remote: bool = False
    salary_min: int | None = None
    salary_max: int | None = None
    salary_currency: str | None = None
    skills: list[str] = Field(default_factory=list)
    url: HttpUrl | None = None
    description: str | None = None
    posted_at: datetime | None = None
    parsed_at: datetime = Field(default_factory=_now)

    @property
    def key(self) -> str:
        return str(self.id)
