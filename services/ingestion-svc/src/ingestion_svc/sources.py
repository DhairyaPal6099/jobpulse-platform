"""Job sources. Each one turns an API response into RawJobPosting events, untouched: parsing
belongs to parser-worker, so a parser fix can be replayed over the raw topic."""

import json
import logging
from collections.abc import Iterator
from importlib import resources
from typing import Annotated, Protocol

import httpx
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from jobpulse_common.events import RawJobPosting

log = logging.getLogger(__name__)


class IngestSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="INGEST_", extra="ignore")

    # Comma-separated in the environment: INGEST_SOURCES=hn,adzuna
    sources: Annotated[list[str], NoDecode] = Field(default=["sample"])
    keywords: str = "devops kubernetes"
    max_per_source: int = 100

    adzuna_app_id: str | None = None
    adzuna_app_key: SecretStr | None = None
    adzuna_country: str = "us"

    usajobs_api_key: SecretStr | None = None
    usajobs_user_agent: str | None = None  # USAJobs wants the email you registered with

    @field_validator("sources", mode="before")
    @classmethod
    def split_csv(cls, value: object) -> object:
        if isinstance(value, str):
            return [s.strip() for s in value.split(",") if s.strip()]
        return value


class Source(Protocol):
    name: str

    def fetch(self) -> Iterator[RawJobPosting]: ...


class SampleSource:
    """Bundled postings, so the local demo works offline and without API keys."""

    name = "sample"

    def __init__(self, settings: IngestSettings) -> None:
        self.limit = settings.max_per_source

    def fetch(self) -> Iterator[RawJobPosting]:
        data = resources.files("ingestion_svc.data").joinpath("sample_postings.json").read_text()
        for item in json.loads(data)[: self.limit]:
            yield RawJobPosting(source=self.name, source_id=str(item["id"]), payload=item)


class HackerNewsSource:
    """Top-level comments on the latest "Ask HN: Who is hiring?" thread, via the Algolia API."""

    name = "hn"
    api = "https://hn.algolia.com/api/v1"

    def __init__(self, settings: IngestSettings, client: httpx.Client) -> None:
        self.client = client
        self.limit = settings.max_per_source

    def fetch(self) -> Iterator[RawJobPosting]:
        stories = self.client.get(
            f"{self.api}/search_by_date",
            params={"tags": "story,author_whoishiring", "hitsPerPage": 10},
        )
        stories.raise_for_status()
        thread = next(
            (h for h in stories.json()["hits"] if "who is hiring" in h["title"].lower()), None
        )
        if thread is None:
            log.warning("no Who is hiring thread found")
            return

        item = self.client.get(f"{self.api}/items/{thread['objectID']}")
        item.raise_for_status()
        comments = [c for c in item.json().get("children", []) if c.get("text")]
        for comment in comments[: self.limit]:
            yield RawJobPosting(
                source=self.name,
                source_id=str(comment["id"]),
                payload={
                    "text": comment["text"],
                    "author": comment.get("author"),
                    "created_at": comment.get("created_at"),
                    "thread_title": thread["title"],
                },
            )


class AdzunaSource:
    name = "adzuna"

    def __init__(self, settings: IngestSettings, client: httpx.Client) -> None:
        if not (settings.adzuna_app_id and settings.adzuna_app_key):
            raise ValueError("INGEST_ADZUNA_APP_ID and INGEST_ADZUNA_APP_KEY are required")
        self.settings = settings
        self.client = client

    def fetch(self) -> Iterator[RawJobPosting]:
        s = self.settings
        resp = self.client.get(
            f"https://api.adzuna.com/v1/api/jobs/{s.adzuna_country}/search/1",
            params={
                "app_id": s.adzuna_app_id,
                "app_key": s.adzuna_app_key.get_secret_value(),
                "what": s.keywords,
                "results_per_page": min(s.max_per_source, 50),
                "content-type": "application/json",
            },
        )
        resp.raise_for_status()
        for job in resp.json().get("results", []):
            yield RawJobPosting(source=self.name, source_id=str(job["id"]), payload=job)


class USAJobsSource:
    name = "usajobs"

    def __init__(self, settings: IngestSettings, client: httpx.Client) -> None:
        if not (settings.usajobs_api_key and settings.usajobs_user_agent):
            raise ValueError("INGEST_USAJOBS_API_KEY and INGEST_USAJOBS_USER_AGENT are required")
        self.settings = settings
        self.client = client

    def fetch(self) -> Iterator[RawJobPosting]:
        s = self.settings
        resp = self.client.get(
            "https://data.usajobs.gov/api/search",
            params={"Keyword": s.keywords, "ResultsPerPage": min(s.max_per_source, 500)},
            headers={
                "Host": "data.usajobs.gov",
                "User-Agent": s.usajobs_user_agent,
                "Authorization-Key": s.usajobs_api_key.get_secret_value(),
            },
        )
        resp.raise_for_status()
        for item in resp.json()["SearchResult"]["SearchResultItems"]:
            yield RawJobPosting(
                source=self.name,
                source_id=str(item["MatchedObjectId"]),
                payload=item["MatchedObjectDescriptor"],
            )


def build_sources(settings: IngestSettings, client: httpx.Client) -> list[Source]:
    """Enabled, configured sources. A source missing its API key is skipped, not fatal."""
    factories = {
        "sample": lambda: SampleSource(settings),
        "hn": lambda: HackerNewsSource(settings, client),
        "adzuna": lambda: AdzunaSource(settings, client),
        "usajobs": lambda: USAJobsSource(settings, client),
    }
    sources: list[Source] = []
    for name in settings.sources:
        if name not in factories:
            raise ValueError(f"unknown source {name!r}, expected one of {sorted(factories)}")
        try:
            sources.append(factories[name]())
        except ValueError as exc:
            log.warning("source disabled", extra={"source": name, "reason": str(exc)})
    return sources
