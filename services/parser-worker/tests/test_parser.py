import json

import pytest
from parser_worker.main import Handler
from parser_worker.normalize import NormalizationError, normalize
from parser_worker.text import extract_salary, extract_skills, is_remote, strip_html
from sqlalchemy import create_engine, select

from jobpulse_common.db import Base, JobPosting, make_session_factory, session_scope
from jobpulse_common.events import ParsedJobPosting, RawJobPosting
from jobpulse_common.kafka import PoisonMessage


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("$150k - $200k", (150_000, 200_000, "USD")),
        ("Pay: $150,000–$185,000 + equity", (150_000, 185_000, "USD")),
        ("€80k-100k", (80_000, 100_000, "EUR")),
        ("£95K", (95_000, 95_000, "GBP")),
        ("$60/hr", (None, None, None)),
        ("we raised $25M", (None, None, None)),
        ("no salary listed", (None, None, None)),
    ],
)
def test_extract_salary(text, expected):
    assert extract_salary(text) == expected


def test_extract_skills_uses_word_boundaries_and_aliases():
    skills = extract_skills("Senior SRE", "K8s, Terraform, ArgoCD. JavaScript only. Go, Rust")
    assert skills == ["argo cd", "go", "kubernetes", "rust", "terraform"]
    assert "helm" not in extract_skills("helmet design")


def test_is_remote():
    assert is_remote("REMOTE (US)")
    assert not is_remote("NYC, no remote")
    assert not is_remote("Austin, TX")


def test_strip_html():
    assert strip_html("Acme | SRE<p>We use &amp; love <a href='x'>k8s</a>") == (
        "Acme | SRE\nWe use & love k8s"
    )


def raw(source: str, payload: dict, source_id: str = "1") -> RawJobPosting:
    return RawJobPosting(source=source, source_id=source_id, payload=payload)


def test_hackernews_header_is_split_into_fields():
    parsed = normalize(
        raw(
            "hn",
            {
                "text": "Lumen Freight | Senior Platform Engineer | Remote (US) | $170k-$210k"
                "<p>We run Kubernetes on Azure with Terraform.",
                "created_at": "2026-12-01T15:00:00Z",
            },
        )
    )
    assert parsed.company == "Lumen Freight"
    assert parsed.title == "Senior Platform Engineer"
    assert parsed.location == "Remote (US)"
    assert parsed.remote is True
    assert (parsed.salary_min, parsed.salary_max) == (170_000, 210_000)
    assert parsed.skills == ["azure", "kubernetes", "terraform"]
    assert str(parsed.url) == "https://news.ycombinator.com/item?id=1"


@pytest.mark.parametrize(
    ("header", "title", "location"),
    [
        ("Shepherd | ONSITE | San Francisco, CA", "Multiple roles", "ONSITE"),
        (
            "FUTO | https://futo.tech/ | Austin, TX | Backend Developer",
            "Backend Developer",
            "Austin, TX",
        ),
        (
            "PlantingSpace | Full-time | Remote (EU) | Making ML easier",
            "Multiple roles",  # a tagline, not a role
            "Remote (EU)",
        ),
        ("*Thinkwell | Remote (US)*", "Multiple roles", "Remote (US)"),
    ],
)
def test_hackernews_header_heuristics(header, title, location):
    parsed = normalize(raw("hn", {"text": header}))
    assert (parsed.title, parsed.location) == (title, location)


def test_hackernews_without_header_is_rejected():
    with pytest.raises(NormalizationError):
        normalize(raw("hn", {"text": "Looking for work, DM me"}))


def test_adzuna():
    parsed = normalize(
        raw(
            "adzuna",
            {
                "title": "DevOps Engineer",
                "company": {"display_name": "Quarry Analytics"},
                "location": {"display_name": "Seattle, WA", "area": ["US", "Washington"]},
                "salary_min": 140000.0,
                "salary_max": 180000.0,
                "redirect_url": "https://example.com/a/1",
                "created": "2026-12-10T08:00:00Z",
                "description": "Helm charts and Prometheus alerting",
            },
        )
    )
    assert (parsed.company, parsed.salary_min, parsed.salary_currency) == (
        "Quarry Analytics",
        140000,
        "USD",
    )
    assert parsed.skills == ["helm", "prometheus"]


def test_usajobs_uses_yearly_pay_only():
    parsed = normalize(
        raw(
            "usajobs",
            {
                "PositionTitle": "IT Specialist (Cloud)",
                "OrganizationName": "Department of Examples",
                "PositionLocationDisplay": "Anywhere in the U.S. (remote job)",
                "PositionURI": "https://example.com/u/1",
                "PublicationStartDate": "2026-12-05T00:00:00.0000",
                "PositionRemuneration": [
                    {"MinimumRange": "40", "MaximumRange": "60", "RateIntervalCode": "PH"},
                    {"MinimumRange": "99000", "MaximumRange": "129000", "RateIntervalCode": "PA"},
                ],
                "UserArea": {"Details": {"JobSummary": "Azure and Linux administration"}},
            },
        )
    )
    assert parsed.remote is True
    assert (parsed.salary_min, parsed.salary_max) == (99000, 129000)


def test_unknown_source_is_rejected():
    with pytest.raises(NormalizationError):
        normalize(raw("monster", {"title": "x"}))


class FakeProducer:
    def __init__(self, flush_result: int = 0) -> None:
        self.sent: list[bytes] = []
        self.flush_result = flush_result

    def produce(self, topic, key, value, on_delivery=None):
        self.sent.append(value)

    def flush(self, timeout):
        return self.flush_result


@pytest.fixture
def session_factory():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    yield make_session_factory(engine)
    engine.dispose()


def sample_message(**payload) -> bytes:
    fields = {"title": "Platform Engineer", "company": "Fernhill Labs"} | payload
    return raw("sample", fields).model_dump_json().encode()


def test_handler_stores_then_publishes(session_factory):
    producer = FakeProducer()
    handler = Handler(session_factory, producer, "parsed")
    handler(sample_message(), None)
    handler(sample_message(title="Staff Platform Engineer"), None)  # redelivery / update

    with session_scope(session_factory) as session:
        titles = session.scalars(select(JobPosting.title)).all()
    assert titles == ["Staff Platform Engineer"]
    assert ParsedJobPosting.model_validate_json(producer.sent[-1]).company == "Fernhill Labs"


@pytest.mark.parametrize(
    "value",
    [b"not json", json.dumps({"source": "sample"}).encode(), sample_message(title="")],
)
def test_handler_turns_bad_input_into_poison(session_factory, value):
    with pytest.raises(PoisonMessage):
        Handler(session_factory, FakeProducer(), "parsed")(value, None)


def test_handler_raises_when_publish_times_out(session_factory):
    with pytest.raises(RuntimeError):
        Handler(session_factory, FakeProducer(flush_result=1), "parsed")(sample_message(), None)
