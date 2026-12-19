import httpx
import pytest
import respx
from ingestion_svc.main import publish
from ingestion_svc.sources import (
    HackerNewsSource,
    IngestSettings,
    SampleSource,
    USAJobsSource,
    build_sources,
)

from jobpulse_common.events import RawJobPosting


class FakeProducer:
    def __init__(self) -> None:
        self.sent: list[tuple[str, bytes, bytes]] = []

    def produce(self, topic, key, value, on_delivery=None):
        self.sent.append((topic, key, value))

    def poll(self, timeout):
        return 0


def test_sources_parse_from_comma_separated_env(monkeypatch):
    monkeypatch.setenv("INGEST_SOURCES", "hn, sample")
    assert IngestSettings().sources == ["hn", "sample"]


def test_sample_source_reads_bundled_postings():
    postings = list(SampleSource(IngestSettings(max_per_source=3)).fetch())
    assert len(postings) == 3
    assert postings[0].source == "sample"
    assert "title" in postings[0].payload


def test_sources_missing_keys_are_skipped():
    with httpx.Client() as client:
        sources = build_sources(IngestSettings(sources=["sample", "adzuna", "usajobs"]), client)
    assert [s.name for s in sources] == ["sample"]


def test_unknown_source_is_an_error():
    with httpx.Client() as client, pytest.raises(ValueError, match="unknown source"):
        build_sources(IngestSettings(sources=["linkedin"]), client)


@respx.mock
def test_hackernews_reads_top_level_comments_of_latest_thread():
    respx.get("https://hn.algolia.com/api/v1/search_by_date").respond(
        json={
            "hits": [
                {"objectID": "1", "title": "Ask HN: Who wants to be hired? (December 2026)"},
                {"objectID": "2", "title": "Ask HN: Who is hiring? (December 2026)"},
            ]
        }
    )
    respx.get("https://hn.algolia.com/api/v1/items/2").respond(
        json={"children": [{"id": 10, "text": "Acme | SRE | Remote"}, {"id": 11, "text": None}]}
    )
    with httpx.Client() as client:
        postings = list(HackerNewsSource(IngestSettings(), client).fetch())
    assert [p.source_id for p in postings] == ["10"]
    assert postings[0].payload["thread_title"].startswith("Ask HN: Who is hiring")


@respx.mock
def test_usajobs_sends_auth_headers():
    route = respx.get("https://data.usajobs.gov/api/search").respond(
        json={
            "SearchResult": {
                "SearchResultItems": [
                    {"MatchedObjectId": "77", "MatchedObjectDescriptor": {"PositionTitle": "IT"}}
                ]
            }
        }
    )
    settings = IngestSettings(usajobs_api_key="k", usajobs_user_agent="me@example.com")
    with httpx.Client() as client:
        postings = list(USAJobsSource(settings, client).fetch())
    assert postings[0].payload == {"PositionTitle": "IT"}
    assert route.calls.last.request.headers["Authorization-Key"] == "k"


def test_one_failing_source_does_not_stop_the_others():
    class Broken:
        name = "broken"

        def fetch(self):
            raise httpx.ConnectError("down")

    producer = FakeProducer()
    counts = publish([Broken(), SampleSource(IngestSettings(max_per_source=2))], producer, "raw")
    assert counts == {"sample": 2}
    topic, key, value = producer.sent[0]
    assert topic == "raw"
    assert key == b"sample:1001"
    assert RawJobPosting.model_validate_json(value).source_id == "1001"
