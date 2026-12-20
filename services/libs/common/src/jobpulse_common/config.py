"""Settings shared by every service, read from environment variables.

The same image runs locally and on AKS; only the environment changes:

- locally, Kafka is Redpanda over plaintext and Postgres takes a password from a .env file;
- on AKS, Kafka is the Event Hubs Kafka endpoint with OAuth through Workload Identity, and the
  Postgres password comes from Key Vault through the Secrets Store CSI driver.
"""

from enum import StrEnum
from functools import lru_cache
from typing import Annotated
from urllib.parse import quote_plus

from pydantic import BeforeValidator, Field, SecretStr
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def _split_csv(value: object) -> object:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


# A list setting written as "a,b,c" in the environment instead of JSON.
CsvList = Annotated[list[str], NoDecode, BeforeValidator(_split_csv)]


class KafkaAuth(StrEnum):
    PLAINTEXT = "plaintext"  # local Redpanda
    EVENTHUBS_OAUTH = "eventhubs-oauth"  # Azure Event Hubs with Entra ID tokens


class KafkaSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="KAFKA_", extra="ignore")

    bootstrap_servers: str = "localhost:19092"
    auth: KafkaAuth = KafkaAuth.PLAINTEXT
    topic_raw: str = "job-postings-raw"
    topic_parsed: str = "job-postings-parsed"


class PostgresSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="POSTGRES_", extra="ignore")

    host: str = "localhost"
    port: int = 5432
    db: str = "jobpulse"
    user: str = "jobpulse"
    password: SecretStr = SecretStr("jobpulse")
    sslmode: str = "prefer"  # set to "require" on Azure
    # Overrides everything above when set, e.g. sqlite:// in tests.
    url: str | None = None

    def sqlalchemy_url(self) -> str:
        if self.url:
            return self.url
        password = quote_plus(self.password.get_secret_value())
        return (
            f"postgresql+psycopg://{quote_plus(self.user)}:{password}"
            f"@{self.host}:{self.port}/{self.db}?sslmode={self.sslmode}"
        )


class ServiceSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    service_name: str = Field(default="jobpulse", alias="SERVICE_NAME")
    environment: str = Field(default="local", alias="ENVIRONMENT")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    metrics_port: int = Field(default=9000, alias="METRICS_PORT")


@lru_cache
def service_settings() -> ServiceSettings:
    return ServiceSettings()


@lru_cache
def kafka_settings() -> KafkaSettings:
    return KafkaSettings()


@lru_cache
def postgres_settings() -> PostgresSettings:
    return PostgresSettings()
