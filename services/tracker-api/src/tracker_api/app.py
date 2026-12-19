"""FastAPI application. `create_app` takes a session factory, so tests can use their own DB."""

import time
import uuid
from collections import Counter as Tally
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import Counter, Histogram, make_asgi_app
from sqlalchemy import String, cast, func, or_, select, text
from sqlalchemy.orm import Session, joinedload, sessionmaker

from jobpulse_common.db import Application, ApplicationStatus, JobPosting
from tracker_api.schemas import (
    ApplicationIn,
    ApplicationOut,
    ApplicationPatch,
    JobDetail,
    JobOut,
    Page,
    SkillCount,
    Stats,
)

REQUESTS = Counter("jobpulse_http_requests_total", "HTTP requests.", ["method", "route", "status"])
LATENCY = Histogram(
    "jobpulse_http_request_duration_seconds",
    "HTTP request latency.",
    ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)
_UNTRACKED = {"/metrics", "/healthz", "/readyz"}


def create_app(session_factory: sessionmaker[Session], cors_origins: list[str] | None = None):
    app = FastAPI(title="JobPulse tracker-api", version="0.1.0")
    app.mount("/metrics", make_asgi_app())
    if cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["Content-Type"],
        )

    @app.middleware("http")
    async def record_metrics(request: Request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        # Label by route template (/jobs/{job_id}), not the raw path, to keep cardinality bounded.
        route = getattr(request.scope.get("route"), "path", "unmatched")
        if route not in _UNTRACKED:
            LATENCY.labels(request.method, route).observe(time.perf_counter() - started)
            REQUESTS.labels(request.method, route, str(response.status_code)).inc()
        return response

    def get_session() -> Iterator[Session]:
        with session_factory() as session:
            yield session

    SessionDep = Annotated[Session, Depends(get_session)]

    # Probes

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict[str, str]:
        """Liveness: the process is up. Deliberately doesn't touch the database."""
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    def readyz(session: SessionDep, response: Response) -> dict[str, str]:
        """Readiness: take traffic only while the database answers."""
        try:
            session.execute(text("SELECT 1"))
        except Exception:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return {"status": "database unavailable"}
        return {"status": "ready"}

    # Jobs

    @app.get("/api/v1/jobs", response_model=Page[JobOut])
    def list_jobs(
        session: SessionDep,
        q: Annotated[str | None, Query(max_length=100)] = None,
        skill: Annotated[list[str] | None, Query()] = None,
        remote: bool | None = None,
        min_salary: Annotated[int | None, Query(ge=0)] = None,
        source: str | None = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0)] = 0,
    ):
        stmt = select(JobPosting)
        if q:
            pattern = f"%{q}%"
            stmt = stmt.where(
                or_(
                    JobPosting.title.ilike(pattern),
                    JobPosting.company.ilike(pattern),
                    JobPosting.description.ilike(pattern),
                )
            )
        # skills is a JSON array; matching its text form works on PostgreSQL and SQLite alike.
        for s in skill or []:
            stmt = stmt.where(cast(JobPosting.skills, String).like(f'%"{s.lower()}"%'))
        if remote is not None:
            stmt = stmt.where(JobPosting.remote.is_(remote))
        if min_salary is not None:
            stmt = stmt.where(
                func.coalesce(JobPosting.salary_max, JobPosting.salary_min) >= min_salary
            )
        if source:
            stmt = stmt.where(JobPosting.source == source)

        total = session.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = session.scalars(
            stmt.order_by(JobPosting.posted_at.desc().nulls_last(), JobPosting.first_seen_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
        return Page[JobOut](items=rows, total=total, limit=limit, offset=offset)

    @app.get("/api/v1/jobs/{job_id}", response_model=JobDetail)
    def get_job(job_id: uuid.UUID, session: SessionDep):
        job = session.get(JobPosting, job_id)
        if job is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "job not found")
        return job

    @app.get("/api/v1/skills", response_model=list[SkillCount])
    def top_skills(session: SessionDep, limit: Annotated[int, Query(ge=1, le=50)] = 15):
        """Most requested skills across the 2,000 most recent postings."""
        recent = session.scalars(
            select(JobPosting.skills).order_by(JobPosting.first_seen_at.desc()).limit(2000)
        )
        tally = Tally(skill for skills in recent for skill in skills)
        return [SkillCount(skill=s, count=n) for s, n in tally.most_common(limit)]

    # Applications

    def _load_application(session: Session, app_id: uuid.UUID) -> Application:
        application = session.get(Application, app_id, options=[joinedload(Application.job)])
        if application is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "application not found")
        return application

    @app.get("/api/v1/applications", response_model=list[ApplicationOut])
    def list_applications(
        session: SessionDep,
        status_: Annotated[ApplicationStatus | None, Query(alias="status")] = None,
    ):
        stmt = select(Application).options(joinedload(Application.job))
        if status_:
            stmt = stmt.where(Application.status == status_)
        return session.scalars(stmt.order_by(Application.updated_at.desc())).all()

    @app.post(
        "/api/v1/applications", response_model=ApplicationOut, status_code=status.HTTP_201_CREATED
    )
    def create_application(body: ApplicationIn, session: SessionDep):
        if session.get(JobPosting, body.job_id) is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "job not found")
        existing = session.scalar(select(Application).where(Application.job_id == body.job_id))
        if existing is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "already tracking this job")

        application = Application(job_id=body.job_id, status=body.status, notes=body.notes)
        if body.status is ApplicationStatus.APPLIED:
            application.applied_at = datetime.now(UTC)
        session.add(application)
        session.commit()
        return _load_application(session, application.id)

    @app.patch("/api/v1/applications/{app_id}", response_model=ApplicationOut)
    def update_application(app_id: uuid.UUID, body: ApplicationPatch, session: SessionDep):
        application = _load_application(session, app_id)
        if body.status is not None:
            if body.status is ApplicationStatus.APPLIED and application.applied_at is None:
                application.applied_at = datetime.now(UTC)
            application.status = body.status
        if body.notes is not None:
            application.notes = body.notes
        session.commit()
        return _load_application(session, app_id)

    @app.delete("/api/v1/applications/{app_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_application(app_id: uuid.UUID, session: SessionDep) -> None:
        session.delete(_load_application(session, app_id))
        session.commit()

    @app.get("/api/v1/stats", response_model=Stats)
    def stats(session: SessionDep):
        by_status = dict(
            session.execute(
                select(Application.status, func.count()).group_by(Application.status)
            ).all()
        )
        return Stats(
            jobs_total=session.scalar(select(func.count()).select_from(JobPosting)),
            jobs_remote=session.scalar(
                select(func.count()).select_from(JobPosting).where(JobPosting.remote.is_(True))
            ),
            applications_by_status={s: by_status.get(s, 0) for s in ApplicationStatus},
        )

    return app
