"""Application entry point."""

import logging

from .config import configure_logging, settings

log = logging.getLogger(__name__)


def main() -> int:
    configure_logging()
    log.info("Starting chess-coach (env=%s)", settings.app_env)
    return 0
