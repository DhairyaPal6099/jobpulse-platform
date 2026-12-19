from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from tracker_api.app import create_app
from tracker_api.main import ApiSettings

from jobpulse_common.db import Base, make_session_factory, session_scope, upsert_job
from jobpulse_common.events import ParsedJobPosting, job_id


def posting(n: int, **fields) -> ParsedJobPosting:
    defaults = {
        "id": job_id("sample", str(n)),
        "source": "sample",
        "source_id": str(n),
        "title": f"Job {n}",
        "posted_at": datetime(2026, 12, n, tzinfo=UTC),
    }
    return ParsedJobPosting(**(defaults | fields))


@pytest.fixture
def client():
    # One shared in-memory database across the test client's threads.
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    with session_scope(factory) as session:
        upsert_job(
            session,
            posting(
                1,
                title="Platform Engineer",
                skills=["kubernetes", "terraform"],
                remote=True,
                salary_min=150_000,
                salary_max=190_000,
            ),
        )
        upsert_job(
            session,
            posting(
                2,
                title="Backend Developer",
                company="Fernhill Labs",
                skills=["python"],
                salary_min=120_000,
            ),
        )
        upsert_job(session, posting(3, title="SRE", skills=["kubernetes"], source="hn"))
    with TestClient(create_app(factory)) as c:
        yield c
    engine.dispose()


def titles(response) -> list[str]:
    return [j["title"] for j in response.json()["items"]]


def test_probes(client):
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").json() == {"status": "ready"}


def test_jobs_are_newest_first(client):
    body = client.get("/api/v1/jobs").json()
    assert body["total"] == 3
    assert [j["title"] for j in body["items"]] == ["SRE", "Backend Developer", "Platform Engineer"]


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"q": "fernhill"}, ["Backend Developer"]),
        ({"skill": "Kubernetes"}, ["SRE", "Platform Engineer"]),
        ({"skill": ["kubernetes", "terraform"]}, ["Platform Engineer"]),
        ({"remote": "true"}, ["Platform Engineer"]),
        ({"min_salary": 130_000}, ["Platform Engineer"]),
        ({"source": "hn"}, ["SRE"]),
    ],
)
def test_job_filters(client, params, expected):
    assert titles(client.get("/api/v1/jobs", params=params)) == expected


def test_pagination(client):
    body = client.get("/api/v1/jobs", params={"limit": 1, "offset": 1}).json()
    assert (body["total"], len(body["items"])) == (3, 1)
    assert body["items"][0]["title"] == "Backend Developer"


def test_get_job_and_404(client):
    jid = str(job_id("sample", "1"))
    assert client.get(f"/api/v1/jobs/{jid}").json()["title"] == "Platform Engineer"
    assert client.get(f"/api/v1/jobs/{job_id('x', 'y')}").status_code == 404


def test_top_skills(client):
    assert client.get("/api/v1/skills").json()[0] == {"skill": "kubernetes", "count": 2}


def test_application_lifecycle(client):
    jid = str(job_id("sample", "1"))
    created = client.post("/api/v1/applications", json={"job_id": jid})
    assert created.status_code == 201
    app = created.json()
    assert (app["status"], app["applied_at"], app["job"]["title"]) == (
        "saved",
        None,
        "Platform Engineer",
    )

    assert client.post("/api/v1/applications", json={"job_id": jid}).status_code == 409

    updated = client.patch(
        f"/api/v1/applications/{app['id']}", json={"status": "applied", "notes": "referral"}
    ).json()
    assert updated["status"] == "applied"
    assert updated["applied_at"] is not None
    assert updated["notes"] == "referral"

    assert [a["id"] for a in client.get("/api/v1/applications?status=applied").json()] == [
        app["id"]
    ]
    assert client.get("/api/v1/stats").json()["applications_by_status"]["applied"] == 1

    assert client.delete(f"/api/v1/applications/{app['id']}").status_code == 204
    assert client.get("/api/v1/applications").json() == []


def test_application_for_unknown_job_is_rejected(client):
    response = client.post("/api/v1/applications", json={"job_id": str(job_id("x", "y"))})
    assert response.status_code == 422


def test_stats(client):
    stats = client.get("/api/v1/stats").json()
    assert (stats["jobs_total"], stats["jobs_remote"]) == (3, 1)
    assert set(stats["applications_by_status"]) == {
        "saved",
        "applied",
        "interviewing",
        "offer",
        "rejected",
        "withdrawn",
    }


def test_metrics_use_route_templates(client):
    client.get(f"/api/v1/jobs/{job_id('sample', '1')}")
    metrics = client.get("/metrics/").text
    assert 'route="/api/v1/jobs/{job_id}"' in metrics


def test_cors_origins_from_env(monkeypatch):
    monkeypatch.setenv("API_CORS_ORIGINS", "http://localhost:8080, http://web")
    assert ApiSettings().cors_origins == ["http://localhost:8080", "http://web"]
