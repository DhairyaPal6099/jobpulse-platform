import threading

import pytest

from jobpulse_common.config import KafkaAuth, KafkaSettings
from jobpulse_common.kafka import PoisonMessage, client_config, run_consumer


class FakeMessage:
    def __init__(self, value: bytes, offset: int) -> None:
        self._value, self._offset = value, offset

    def error(self):
        return None

    def value(self) -> bytes:
        return self._value

    def key(self) -> bytes | None:
        return None

    def offset(self) -> int:
        return self._offset


class FakeConsumer:
    """Serves the given messages, then sets `stop` so the loop ends."""

    def __init__(self, values: list[bytes], stop: threading.Event) -> None:
        self.queue = [FakeMessage(v, i) for i, v in enumerate(values)]
        self.stop = stop
        self.committed: list[int] = []
        self.closed = False

    def subscribe(self, topics):
        self.topics = topics

    def poll(self, timeout):
        if not self.queue:
            self.stop.set()
            return None
        return self.queue.pop(0)

    def commit(self, message=None, asynchronous=True):
        self.committed.append(message.offset())

    def close(self):
        self.closed = True


def test_plaintext_config_has_no_sasl():
    config = client_config(KafkaSettings(bootstrap_servers="redpanda:9092"))
    assert config == {"bootstrap.servers": "redpanda:9092"}


def test_eventhubs_config_uses_oauth(monkeypatch):
    settings = KafkaSettings(
        bootstrap_servers="evhns-jobpulse-dev.servicebus.windows.net:9093",
        auth=KafkaAuth.EVENTHUBS_OAUTH,
    )
    config = client_config(settings)
    assert config["security.protocol"] == "SASL_SSL"
    assert config["sasl.mechanisms"] == "OAUTHBEARER"
    assert callable(config["oauth_cb"])


def test_commits_after_each_handled_message():
    stop = threading.Event()
    consumer = FakeConsumer([b"a", b"b"], stop)
    seen = []
    run_consumer(consumer, "t", lambda v, k: seen.append(v), stop, poll_timeout=0)
    assert seen == [b"a", b"b"]
    assert consumer.committed == [0, 1]
    assert consumer.closed


def test_poison_messages_are_committed_and_skipped():
    stop = threading.Event()
    consumer = FakeConsumer([b"bad", b"good"], stop)

    def handler(value, key):
        if value == b"bad":
            raise PoisonMessage("nope")

    run_consumer(consumer, "t", handler, stop, poll_timeout=0)
    assert consumer.committed == [0, 1]


def test_other_errors_stop_without_committing():
    stop = threading.Event()
    consumer = FakeConsumer([b"a"], stop)

    def handler(value, key):
        raise ConnectionError("database down")

    with pytest.raises(ConnectionError):
        run_consumer(consumer, "t", handler, stop, poll_timeout=0)
    assert consumer.committed == []
    assert consumer.closed
