"""Runs on SQLite by default. CI sets POSTGRES_URL to run the same tests on real PostgreSQL."""

import os

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, select

from jobpulse_common.db import (
    Application,
    ApplicationStatus,
    Base,
    JobPosting,
    make_session_factory,
    session_scope,
    upsert_job,
)
from jobpulse_common.db.migrate import alembic_config
from jobpulse_common.events import ParsedJobPosting, job_id

DB_URL = os.environ.get("POSTGRES_URL", "sqlite://")


@pytest.fixture
def engine():
    engine = create_engine(DB_URL)
    with engine.begin() as conn:
        Base.metadata.drop_all(conn)
        conn.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    yield engine
    engine.dispose()


@pytest.fixture
def migrated(engine):
    config = alembic_config()
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "head")
    return engine


def posting(**overrides) -> ParsedJobPosting:
    fields = {
        "id": job_id("hn", "1"),
        "source": "hn",
        "source_id": "1",
        "title": "Platform Engineer",
        "skills": ["kubernetes"],
    }
    return ParsedJobPosting(**(fields | overrides))


def test_migrations_match_models(migrated):
    with migrated.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


def test_upsert_inserts_then_updates(migrated):
    factory = make_session_factory(migrated)

    with session_scope(factory) as session:
        assert upsert_job(session, posting()) is True
    with session_scope(factory) as session:
        assert upsert_job(session, posting(title="Senior Platform Engineer")) is False

    with session_scope(factory) as session:
        rows = session.scalars(select(JobPosting)).all()
        assert len(rows) == 1
        assert rows[0].title == "Senior Platform Engineer"
        assert rows[0].skills == ["kubernetes"]


def test_application_belongs_to_job(migrated):
    factory = make_session_factory(migrated)
    with session_scope(factory) as session:
        upsert_job(session, posting())
        session.add(Application(job_id=job_id("hn", "1"), status=ApplicationStatus.APPLIED))

    with session_scope(factory) as session:
        app = session.scalars(select(Application)).one()
        assert app.job.title == "Platform Engineer"
        assert app.status is ApplicationStatus.APPLIED
