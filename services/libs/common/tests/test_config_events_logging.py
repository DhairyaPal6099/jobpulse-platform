import json
import logging

from pydantic import SecretStr

from jobpulse_common.config import PostgresSettings
from jobpulse_common.events import ParsedJobPosting, RawJobPosting, job_id
from jobpulse_common.logging import JsonFormatter


def test_postgres_url_escapes_password():
    settings = PostgresSettings(host="db", password=SecretStr("p@ss/word"), sslmode="require")
    assert settings.sqlalchemy_url() == (
        "postgresql+psycopg://jobpulse:p%40ss%2Fword@db:5432/jobpulse?sslmode=require"
    )


def test_postgres_url_override_wins():
    assert PostgresSettings(url="sqlite://").sqlalchemy_url() == "sqlite://"


def test_job_id_is_deterministic():
    assert job_id("adzuna", "123") == job_id("adzuna", "123")
    assert job_id("adzuna", "123") != job_id("usajobs", "123")


def test_events_round_trip_through_json():
    raw = RawJobPosting(source="hn", source_id="42", payload={"text": "hi"})
    assert RawJobPosting.model_validate_json(raw.model_dump_json()) == raw
    assert raw.key == "hn:42"

    parsed = ParsedJobPosting(id=job_id("hn", "42"), source="hn", source_id="42", title="SRE")
    assert ParsedJobPosting.model_validate_json(parsed.model_dump_json()) == parsed


def test_json_formatter_includes_extra_fields():
    record = logging.makeLogRecord(
        {"name": "x", "levelname": "INFO", "msg": "hello", "topic": "job-postings-raw"}
    )
    entry = json.loads(JsonFormatter("parser-worker", "dev").format(record))
    assert entry["msg"] == "hello"
    assert entry["service"] == "parser-worker"
    assert entry["topic"] == "job-postings-raw"


def test_csv_list_reads_comma_separated_env(monkeypatch):
    from pydantic_settings import BaseSettings, SettingsConfigDict

    from jobpulse_common.config import CsvList

    class _Settings(BaseSettings):
        model_config = SettingsConfigDict(env_prefix="T_")
        items: CsvList = []

    monkeypatch.setenv("T_ITEMS", " a, b ,,c ")
    assert _Settings().items == ["a", "b", "c"]
    assert _Settings(items=["x"]).items == ["x"]
