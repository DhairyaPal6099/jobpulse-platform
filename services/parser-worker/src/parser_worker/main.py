"""Consumes job-postings-raw, stores each posting, and publishes it to job-postings-parsed."""

import logging

from prometheus_client import Counter, start_http_server
from pydantic import ValidationError

from jobpulse_common.config import kafka_settings, postgres_settings, service_settings
from jobpulse_common.db import make_engine, make_session_factory, session_scope, upsert_job
from jobpulse_common.events import RawJobPosting
from jobpulse_common.kafka import (
    PoisonMessage,
    make_consumer,
    make_producer,
    on_delivery,
    run_consumer,
    stop_on_signals,
)
from jobpulse_common.logging import configure_logging
from parser_worker.normalize import NormalizationError, normalize

log = logging.getLogger("parser_worker")

POSTINGS = Counter(
    "jobpulse_parser_postings_total", "Postings stored, new or updated.", ["source", "result"]
)

CONSUMER_GROUP = "parser-worker"  # matches the Event Hubs consumer group in Terraform


class Handler:
    def __init__(self, session_factory, producer, topic_parsed: str) -> None:
        self.session_factory = session_factory
        self.producer = producer
        self.topic_parsed = topic_parsed

    def __call__(self, value: bytes, key: bytes | None) -> None:
        try:
            raw = RawJobPosting.model_validate_json(value)
            parsed = normalize(raw)
        except (ValidationError, NormalizationError) as exc:
            raise PoisonMessage(str(exc)) from exc

        # Store first, then publish. If publishing fails the offset isn't committed, the message
        # comes back, and the upsert makes the second attempt harmless.
        with session_scope(self.session_factory) as session:
            is_new = upsert_job(session, parsed)

        self.producer.produce(
            self.topic_parsed,
            key=parsed.key.encode(),
            value=parsed.model_dump_json().encode(),
            on_delivery=on_delivery,
        )
        if self.producer.flush(10) != 0:
            raise RuntimeError("timed out publishing parsed posting")

        POSTINGS.labels(source=parsed.source, result="new" if is_new else "updated").inc()
        log.info(
            "posting stored",
            extra={"job_id": str(parsed.id), "source": parsed.source, "new": is_new},
        )


def main() -> None:
    svc = service_settings()
    configure_logging("parser-worker", svc.environment, svc.log_level)
    start_http_server(svc.metrics_port)  # /metrics, also used as the liveness probe

    kafka = kafka_settings()
    engine = make_engine(postgres_settings())
    handler = Handler(make_session_factory(engine), make_producer(kafka), kafka.topic_parsed)
    try:
        run_consumer(
            make_consumer(kafka, CONSUMER_GROUP), kafka.topic_raw, handler, stop_on_signals()
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
