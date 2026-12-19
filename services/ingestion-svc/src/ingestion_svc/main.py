"""Runs once per CronJob schedule: fetch every source, publish, flush, exit."""

import logging
import sys

import httpx
from prometheus_client import CollectorRegistry, Counter, push_to_gateway
from pydantic_settings import BaseSettings, SettingsConfigDict

from ingestion_svc.sources import IngestSettings, Source, build_sources
from jobpulse_common.config import kafka_settings, service_settings
from jobpulse_common.kafka import make_producer, on_delivery
from jobpulse_common.logging import configure_logging

log = logging.getLogger("ingestion_svc")

# A CronJob exits before Prometheus could scrape it, so its metrics go to a Pushgateway instead.
registry = CollectorRegistry()
FETCHED = Counter(
    "jobpulse_ingestion_postings_total", "Postings published.", ["source"], registry=registry
)
FAILED = Counter(
    "jobpulse_ingestion_source_failures_total",
    "Sources that failed.",
    ["source"],
    registry=registry,
)


class PushSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")
    pushgateway_url: str | None = None


def publish(sources: list[Source], producer, topic: str) -> dict[str, int]:
    """Publish every posting from every source. One failing source doesn't stop the others."""
    counts: dict[str, int] = {}
    for source in sources:
        try:
            n = 0
            for posting in source.fetch():
                producer.produce(
                    topic,
                    key=posting.key.encode(),
                    value=posting.model_dump_json().encode(),
                    on_delivery=on_delivery,
                )
                producer.poll(0)  # serve delivery callbacks as we go
                n += 1
            counts[source.name] = n
            FETCHED.labels(source=source.name).inc(n)
            log.info("source done", extra={"source": source.name, "postings": n})
        except Exception:
            FAILED.labels(source=source.name).inc()
            log.exception("source failed", extra={"source": source.name})
    return counts


def main() -> None:
    svc = service_settings()
    configure_logging("ingestion-svc", svc.environment, svc.log_level)
    kafka = kafka_settings()

    with httpx.Client(timeout=30, transport=httpx.HTTPTransport(retries=3)) as client:
        sources = build_sources(IngestSettings(), client)
        if not sources:
            log.error("no sources enabled")
            sys.exit(1)

        producer = make_producer(kafka)
        counts = publish(sources, producer, kafka.topic_raw)
        undelivered = producer.flush(30)

    push = PushSettings().pushgateway_url
    if push:
        push_to_gateway(push, job="ingestion-svc", registry=registry)

    log.info("run finished", extra={"counts": counts, "undelivered": undelivered})
    # Fail the Job (so it shows up in alerts) if nothing worked or messages were lost.
    if not counts or undelivered:
        sys.exit(1)


if __name__ == "__main__":
    main()
