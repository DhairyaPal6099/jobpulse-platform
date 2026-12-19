"""One normalizer per source: raw API payload in, ParsedJobPosting out."""

import re
from collections.abc import Callable
from datetime import datetime
from typing import Any

from jobpulse_common.events import ParsedJobPosting, RawJobPosting, job_id
from parser_worker.text import extract_salary, extract_skills, is_remote, strip_html, truncate


class NormalizationError(ValueError):
    """The payload doesn't have what a posting needs (e.g. no title)."""


def _base(raw: RawJobPosting, **fields: Any) -> ParsedJobPosting:
    if not fields.get("title"):
        raise NormalizationError(f"{raw.key}: no title")
    description = fields.get("description")
    fields.setdefault("skills", extract_skills(fields["title"], description))
    fields["description"] = truncate(description)
    return ParsedJobPosting(
        id=job_id(raw.source, raw.source_id), source=raw.source, source_id=raw.source_id, **fields
    )


def _date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _int(value: Any) -> int | None:
    try:
        return int(float(value)) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def sample(raw: RawJobPosting) -> ParsedJobPosting:
    p = raw.payload
    return _base(
        raw,
        title=p.get("title"),
        company=p.get("company"),
        location=p.get("location"),
        remote=bool(p.get("remote")),
        salary_min=p.get("salary_min"),
        salary_max=p.get("salary_max"),
        salary_currency=p.get("currency"),
        url=p.get("url"),
        description=p.get("description"),
        posted_at=_date(p.get("posted_at")),
    )


_ADZUNA_CURRENCY = {"us": "USD", "gb": "GBP", "uk": "GBP", "ca": "CAD", "au": "AUD", "in": "INR"}


def adzuna(raw: RawJobPosting) -> ParsedJobPosting:
    p = raw.payload
    location = (p.get("location") or {}).get("display_name")
    description = p.get("description")
    country = (p.get("location") or {}).get("area", ["US"])[0].lower()[:2]
    salary_min = _int(p.get("salary_min"))
    return _base(
        raw,
        title=p.get("title"),
        company=(p.get("company") or {}).get("display_name"),
        location=location,
        remote=is_remote(p.get("title"), location, description),
        salary_min=salary_min,
        salary_max=_int(p.get("salary_max")),
        salary_currency=_ADZUNA_CURRENCY.get(country, "USD") if salary_min else None,
        url=p.get("redirect_url"),
        description=description,
        posted_at=_date(p.get("created")),
    )


def usajobs(raw: RawJobPosting) -> ParsedJobPosting:
    p = raw.payload
    pay = next(
        (r for r in p.get("PositionRemuneration", []) if r.get("RateIntervalCode") == "PA"), {}
    )
    location = p.get("PositionLocationDisplay")
    description = ((p.get("UserArea") or {}).get("Details") or {}).get("JobSummary")
    salary_min = _int(pay.get("MinimumRange"))
    return _base(
        raw,
        title=p.get("PositionTitle"),
        company=p.get("OrganizationName"),
        location=location,
        remote=is_remote(location),
        salary_min=salary_min,
        salary_max=_int(pay.get("MaximumRange")),
        salary_currency="USD" if salary_min else None,
        url=p.get("PositionURI"),
        description=description,
        posted_at=_date(p.get("PublicationStartDate")),
    )


_ROLE = re.compile(
    r"engineer|developer|\bsre\b|devops|architect|admin|scientist|manager|\blead\b|designer"
    r"|analyst|roles?\b|intern\b|head of|founding",
    re.IGNORECASE,
)
# Case-sensitive on purpose: "TX" is a state code, "to" is not.
_LOCATION = re.compile(r"(?i:remote|onsite|on-site|hybrid)|\b[A-Z]{2,3}\b|,")
_NOT_TITLE = re.compile(r"full[- ]time|part[- ]time|contract|visa|equity|[$£€]\d", re.IGNORECASE)
_URL = re.compile(r"^(?:https?://|www\.)|^\S+\.(?:com|io|ai|tech|dev|co|org)\S*$", re.IGNORECASE)


def hackernews(raw: RawJobPosting) -> ParsedJobPosting:
    """HN posts are free text. By convention the first line is "Company | Role | Location | ..."."""
    text = strip_html(raw.payload.get("text") or "")
    header = text.splitlines()[0] if text else ""
    parts = [p.strip(" *") for p in header.split("|") if p.strip(" *")]
    if len(parts) < 2:
        raise NormalizationError(f"{raw.key}: no 'Company | Role' header")

    rest = [p for p in parts[1:] if not _URL.search(p)]
    title = (
        next((p for p in rest if _ROLE.search(p)), None)
        or next((p for p in rest if not (_LOCATION.search(p) or _NOT_TITLE.search(p))), None)
        or "Multiple roles"
    )
    location = next((p for p in rest if p != title and _LOCATION.search(p)), None)
    salary_min, salary_max, currency = extract_salary(text)
    return _base(
        raw,
        title=title[:300],
        company=parts[0][:200],
        location=location[:200] if location else None,
        remote=is_remote(header),
        salary_min=salary_min,
        salary_max=salary_max,
        salary_currency=currency,
        url=f"https://news.ycombinator.com/item?id={raw.source_id}",
        description=text,
        posted_at=_date(raw.payload.get("created_at")),
    )


NORMALIZERS: dict[str, Callable[[RawJobPosting], ParsedJobPosting]] = {
    "sample": sample,
    "adzuna": adzuna,
    "usajobs": usajobs,
    "hn": hackernews,
}


def normalize(raw: RawJobPosting) -> ParsedJobPosting:
    try:
        normalizer = NORMALIZERS[raw.source]
    except KeyError:
        raise NormalizationError(f"no normalizer for source {raw.source!r}") from None
    return normalizer(raw)
