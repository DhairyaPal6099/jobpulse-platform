"""Kafka clients that work against both local Redpanda and the Azure Event Hubs Kafka endpoint.

On Azure there are no connection strings: the client asks Entra ID for a token with the pod's
Workload Identity (AZURE_CLIENT_ID and AZURE_FEDERATED_TOKEN_FILE are injected by the webhook),
and Event Hubs RBAC decides which topics it may read or write.
"""

import logging
import signal
import threading
import time
from collections.abc import Callable
from typing import Any, Protocol

from prometheus_client import Counter, Histogram

from jobpulse_common.config import KafkaAuth, KafkaSettings

log = logging.getLogger(__name__)

MESSAGES = Counter(
    "jobpulse_kafka_messages_total",
    "Messages handled by a consumer, by outcome.",
    ["topic", "outcome"],
)
PRODUCED = Counter(
    "jobpulse_kafka_produced_total",
    "Messages produced, by delivery result.",
    ["topic", "result"],
)
PROCESSING = Histogram(
    "jobpulse_kafka_processing_seconds",
    "Time spent handling one message.",
    ["topic"],
)


class PoisonMessage(Exception):
    """The message can never be processed (bad JSON, unknown schema). Log it and move on."""


def _eventhubs_token_callback(bootstrap_servers: str) -> Callable[[str], tuple[str, float]]:
    from azure.identity import DefaultAzureCredential

    namespace = bootstrap_servers.split(",")[0].rsplit(":", 1)[0]
    scope = f"https://{namespace}/.default"
    credential = DefaultAzureCredential()

    def callback(_config: str) -> tuple[str, float]:
        token = credential.get_token(scope)
        return token.token, float(token.expires_on)

    return callback


def client_config(settings: KafkaSettings) -> dict[str, Any]:
    config: dict[str, Any] = {"bootstrap.servers": settings.bootstrap_servers}
    if settings.auth is KafkaAuth.EVENTHUBS_OAUTH:
        config |= {
            "security.protocol": "SASL_SSL",
            "sasl.mechanisms": "OAUTHBEARER",
            "oauth_cb": _eventhubs_token_callback(settings.bootstrap_servers),
            # Event Hubs closes idle connections after 240 s; stay under it.
            "socket.keepalive.enable": True,
            "metadata.max.age.ms": 180000,
            "connections.max.idle.ms": 180000,
        }
    return config


def make_producer(settings: KafkaSettings):
    from confluent_kafka import Producer

    return Producer(
        client_config(settings)
        | {
            "acks": "all",
            "linger.ms": 50,
            "compression.type": "gzip",  # the codec Event Hubs supports
        }
    )


def make_consumer(settings: KafkaSettings, group_id: str):
    from confluent_kafka import Consumer

    return Consumer(
        client_config(settings)
        | {
            "group.id": group_id,
            "auto.offset.reset": "earliest",
            # Offsets are committed only after a message is fully handled: at-least-once.
            "enable.auto.commit": False,
        }
    )


def on_delivery(err, msg) -> None:
    if err is not None:
        PRODUCED.labels(topic=msg.topic(), result="error").inc()
        log.error("delivery failed", extra={"topic": msg.topic(), "error": str(err)})
    else:
        PRODUCED.labels(topic=msg.topic(), result="ok").inc()


class ConsumerLike(Protocol):
    def subscribe(self, topics: list[str]) -> None: ...
    def poll(self, timeout: float): ...
    def commit(self, message: Any = ..., asynchronous: bool = ...) -> Any: ...
    def close(self) -> None: ...


def stop_on_signals() -> threading.Event:
    """An event that is set on SIGTERM/SIGINT, so Kubernetes can stop a pod cleanly."""
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    return stop


def run_consumer(
    consumer: ConsumerLike,
    topic: str,
    handler: Callable[[bytes, bytes | None], None],
    stop: threading.Event,
    poll_timeout: float = 1.0,
) -> None:
    """Poll `topic` and call `handler(value, key)` for each message until `stop` is set.

    - handler returns: the offset is committed.
    - handler raises PoisonMessage: logged, counted, committed (retrying would never succeed).
    - handler raises anything else: the exception propagates and the pod restarts without
      committing, so the message is delivered again.
    """
    consumer.subscribe([topic])
    log.info("consuming", extra={"topic": topic})
    try:
        while not stop.is_set():
            msg = consumer.poll(poll_timeout)
            if msg is None:
                continue
            if msg.error():
                log.warning("consumer error", extra={"topic": topic, "error": str(msg.error())})
                continue

            started = time.perf_counter()
            try:
                handler(msg.value(), msg.key())
                outcome = "ok"
            except PoisonMessage as exc:
                outcome = "poison"
                log.warning(
                    "skipping unprocessable message",
                    extra={"topic": topic, "offset": msg.offset(), "error": str(exc)},
                )
            finally:
                PROCESSING.labels(topic=topic).observe(time.perf_counter() - started)

            MESSAGES.labels(topic=topic, outcome=outcome).inc()
            consumer.commit(message=msg, asynchronous=False)
    finally:
        consumer.close()
        log.info("consumer closed", extra={"topic": topic})
