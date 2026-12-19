"""Entry point: `tracker-api` starts uvicorn with settings from the environment."""

import uvicorn
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from jobpulse_common.config import CsvList, postgres_settings, service_settings
from jobpulse_common.db import make_engine, make_session_factory
from jobpulse_common.logging import configure_logging
from tracker_api.app import create_app


class ApiSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="API_", extra="ignore")

    host: str = "0.0.0.0"  # noqa: S104 - inside a container, bind every interface
    port: int = 8000
    cors_origins: CsvList = Field(default_factory=list)  # API_CORS_ORIGINS=http://localhost:8080


def build_app():
    svc = service_settings()
    configure_logging("tracker-api", svc.environment, svc.log_level)
    engine = make_engine(postgres_settings())
    return create_app(make_session_factory(engine), ApiSettings().cors_origins)


def main() -> None:
    settings = ApiSettings()
    uvicorn.run(
        "tracker_api.main:build_app",
        factory=True,
        host=settings.host,
        port=settings.port,
        log_config=None,  # keep our JSON logging
        access_log=False,  # request metrics replace access logs
        proxy_headers=True,
    )


if __name__ == "__main__":
    main()
