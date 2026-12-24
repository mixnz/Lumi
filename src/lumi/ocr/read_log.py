"""A record of every OCR read (time, confidence, quality, what became of it), for tracing wrong lines."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

READS = logging.getLogger("lumi.ocr.reads")
MAX_BYTES = 1_000_000  # one older file is kept beside the current one
_current: logging.Handler | None = None


def write_reads_to(path: Path | None) -> None:
    """Switch the log file on (``path``) or off (None: reads are not logged at all)."""
    global _current
    if _current is not None:
        READS.removeHandler(_current)
        _current.close()
        _current = None
    if path is None:
        READS.setLevel(logging.WARNING)
    else:
        _current = log_reads_to(path)


def log_reads_to(path: Path) -> logging.Handler:
    """Also write the reads to ``path``; returns the handler."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(path, maxBytes=MAX_BYTES, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    READS.addHandler(handler)
    READS.setLevel(logging.INFO)
    return handler
