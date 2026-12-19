"""`jobpulse-migrate`: bring the database schema up to date. Runs as a Helm pre-upgrade Job."""

import argparse
from pathlib import Path

from alembic import command
from alembic.config import Config


def alembic_config() -> Config:
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    return config


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision", nargs="?", default="head")
    parser.add_argument("--sql", action="store_true", help="print SQL instead of running it")
    args = parser.parse_args()
    command.upgrade(alembic_config(), args.revision, sql=args.sql)


if __name__ == "__main__":
    main()
