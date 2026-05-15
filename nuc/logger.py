import logging
import os
from pathlib import Path


def setup_logger(config: dict) -> logging.Logger:
    log_file = config.get("log_file", "/var/log/vm_manager.log")
    Path(log_file).parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("vm_manager")
    logger.setLevel(logging.DEBUG)

    if not logger.handlers:
        handler = logging.FileHandler(log_file)
        handler.setLevel(logging.DEBUG)
        fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
        handler.setFormatter(fmt)
        logger.addHandler(handler)

    return logger


def get_recent_logs(n: int, config: dict) -> list[str]:
    log_file = config.get("log_file", "/var/log/vm_manager.log")
    try:
        with open(log_file) as f:
            lines = f.readlines()
        return [line.rstrip() for line in lines[-n:]]
    except FileNotFoundError:
        return []
