"""Database access shared by parser-worker (writes postings) and tracker-api (reads them)."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session, sessionmaker

from jobpulse_common.config import PostgresSettings
from jobpulse_common.db.models import Application, ApplicationStatus, Base, JobPosting
from jobpulse_common.events import ParsedJobPosting

__all__ = [
    "Application",
    "ApplicationStatus",
    "Base",
    "JobPosting",
    "make_engine",
    "make_session_factory",
    "session_scope",
    "upsert_job",
]


def make_engine(settings: PostgresSettings) -> Engine:
    url = settings.sqlalchemy_url()
    if url.startswith("sqlite"):
        return create_engine(url)
    # pool_pre_ping survives Postgres restarts and Azure's idle-connection cleanup.
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5, pool_recycle=1800)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)


@contextmanager
def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    with factory() as session, session.begin():
        yield session


_UPDATABLE = (
    "title",
    "company",
    "location",
    "remote",
    "salary_min",
    "salary_max",
    "salary_currency",
    "skills",
    "url",
    "description",
    "posted_at",
)


def upsert_job(session: Session, job: ParsedJobPosting) -> bool:
    """Insert the posting, or update it if the source sent it again.

    Kafka delivers at least once, so this must be idempotent. Returns True if the posting is new.
    """
    values = {
        "id": job.id,
        "source": job.source,
        "source_id": job.source_id,
        "title": job.title,
        "company": job.company,
        "location": job.location,
        "remote": job.remote,
        "salary_min": job.salary_min,
        "salary_max": job.salary_max,
        "salary_currency": job.salary_currency,
        "skills": job.skills,
        "url": str(job.url) if job.url else None,
        "description": job.description,
        "posted_at": job.posted_at,
    }
    existed = session.scalar(select(func.count()).where(JobPosting.id == job.id)) > 0

    insert = pg_insert if session.bind.dialect.name == "postgresql" else sqlite_insert
    stmt = insert(JobPosting).values(**values)
    stmt = stmt.on_conflict_do_update(
        index_elements=[JobPosting.id],
        set_={name: stmt.excluded[name] for name in _UPDATABLE} | {"updated_at": func.now()},
    )
    session.execute(stmt)
    return not existed
