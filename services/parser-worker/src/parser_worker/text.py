"""Text extraction shared by every source: HTML cleanup, skills, salary, remote."""

import html
import re

# Canonical skill name -> pattern. Matched on word boundaries, case-insensitive.
SKILLS: dict[str, str] = {
    "kubernetes": r"kubernetes|k8s",
    "terraform": r"terraform",
    "helm": r"helm",
    "argo cd": r"argo\s?cd",
    "docker": r"docker",
    "azure": r"azure|aks",
    "aws": r"aws|amazon web services",
    "gcp": r"gcp|google cloud",
    "kafka": r"kafka",
    "postgresql": r"postgres(?:ql)?",
    "prometheus": r"prometheus",
    "grafana": r"grafana",
    "loki": r"loki",
    "opentelemetry": r"opentelemetry|otel",
    "github actions": r"github actions",
    "ci/cd": r"ci/cd",
    "python": r"python",
    "go": r"golang|go(?=\s*(?:,|/|\)|and\b|or\b))",
    "rust": r"rust",
    "java": r"java(?!script)",
    "typescript": r"typescript",
    "linux": r"linux",
    "bash": r"bash",
    "ansible": r"ansible",
    "cilium": r"cilium",
    "fastapi": r"fastapi",
    "airflow": r"airflow",
}
_SKILL_RE = {name: re.compile(rf"\b(?:{p})\b", re.IGNORECASE) for name, p in SKILLS.items()}

_TAG = re.compile(r"<[^>]+>")
_BREAK = re.compile(r"<\s*(?:p|br)\s*/?>", re.IGNORECASE)


def strip_html(text: str) -> str:
    text = _BREAK.sub("\n", text)
    text = _TAG.sub("", text)
    text = html.unescape(text)
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def extract_skills(*texts: str | None) -> list[str]:
    blob = " ".join(t for t in texts if t)
    return sorted(name for name, pattern in _SKILL_RE.items() if pattern.search(blob))


_NOT_REMOTE = re.compile(r"\b(?:no|not)\s+remote\b|\bon-?site only\b", re.IGNORECASE)
_REMOTE = re.compile(r"\bremote\b|\banywhere\b", re.IGNORECASE)


def is_remote(*texts: str | None) -> bool:
    blob = " ".join(t for t in texts if t)
    return bool(_REMOTE.search(blob)) and not _NOT_REMOTE.search(blob)


_CURRENCY = {"$": "USD", "£": "GBP", "€": "EUR"}
# "$150k - $200k", "$150,000–$200,000", "€80k-100k", "$120K"
_SALARY = re.compile(
    r"(?P<cur>[$£€])\s?(?P<lo>\d{2,3}(?:,\d{3})?)(?P<lok>k)?"
    r"(?:\s*(?:-|–|—|to)\s*[$£€]?\s?(?P<hi>\d{2,3}(?:,\d{3})?)(?P<hik>k)?)?",
    re.IGNORECASE,
)


def _amount(digits: str, k: bool) -> int:
    value = int(digits.replace(",", ""))
    return value * 1000 if k else value


def extract_salary(text: str | None) -> tuple[int | None, int | None, str | None]:
    """First yearly-looking salary range in free text, as (min, max, currency)."""
    if not text:
        return None, None, None
    for m in _SALARY.finditer(text):
        k = bool(m["lok"] or m["hik"])
        lo = _amount(m["lo"], k)
        hi = _amount(m["hi"], k) if m["hi"] else lo
        if 20_000 <= lo <= hi <= 1_000_000:  # skip hourly rates, funding amounts and noise
            return lo, hi, _CURRENCY[m["cur"]]
    return None, None, None


def truncate(text: str | None, limit: int = 4000) -> str | None:
    if text is None or len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"
