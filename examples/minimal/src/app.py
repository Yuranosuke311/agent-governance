import logging

logger = logging.getLogger(__name__)


def greet(name: str) -> str:
    logger.info("greet %s", name)
    return f"Hello, {name}"
