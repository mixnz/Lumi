"""A record of every OCR read (time, confidence, quality, what became of it), for tracing wrong lines."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

READS = logging.getLogger("lumi.ocr.reads")
MAX_BYTES = 1_000_000  # one older file is kept beside the current one


def log_reads_to(path: Path) -> logging.Handler:
    """Also write the reads to ``path``; returns the handler."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(path, maxBytes=MAX_BYTES, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    READS.addHandler(handler)
    READS.setLevel(logging.INFO)
    return handler
