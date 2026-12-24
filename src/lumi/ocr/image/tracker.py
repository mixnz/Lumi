"""Change detection for an OCR region: read only after the content has settled."""

import numpy as np
from PIL import Image

from lumi.ocr.image.imaging import whitest_channel

SIGNATURE_SIZE = (128, 32)  # width, height of the fingerprint
CELL_DELTA = 24  # brightness change (0-255) that counts for one cell
SETTLE_DELTA = 8  # finer change that still means "not settled yet": a slow fade-in moves this little per look
CHANGED_CELLS = 4  # cells that must change for the region to count as changed


def signature(pixels: np.ndarray) -> np.ndarray:
    """A small fingerprint of a crop: brightness of the whitest channel per cell.

    Subtitle text is light, so the minimum over R, G and B keeps text and drops coloured
    scenery (the channel order does not matter); averaging cells makes the fingerprint independent of the crop size.
    """
    whitest = whitest_channel(pixels)
    small = Image.fromarray(whitest).resize(SIGNATURE_SIZE, Image.BOX)
    return np.asarray(small, dtype=np.int16)


def _differs(a: np.ndarray, b: np.ndarray, delta: int = CELL_DELTA) -> bool:
    return int((np.abs(a - b) > delta).sum()) >= CHANGED_CELLS


class RegionTracker:
    """Tells when a region should be read: its content changed, then stayed the same for
    ``stable_s`` (text that is still being typed out or fading in is not read half way). Scenery that
    never settles is read anyway every ``max_wait_s``; the dedupe step drops repeats."""

    def __init__(self, stable_s: float = 0.3, max_wait_s: float = 1.5) -> None:
        self.stable_s = stable_s
        self.max_wait_s = max_wait_s
        self._anchor: np.ndarray | None = None  # the picture the current still period started with
        self._read: np.ndarray | None = None
        self._changed_at = 0.0
        self._busy_since: float | None = None
        self._read_moving = False  # the last read was forced: the picture had not settled

    def update(self, crop: np.ndarray, now: float) -> bool:
        """Feed the latest crop; True means "read it now"."""
        sig = signature(crop)
        if self._anchor is None:
            self._anchor, self._changed_at = sig, now
            return False
        # compared with the start of the still period, not the last look, so slow changes add up
        if _differs(sig, self._anchor, SETTLE_DELTA):
            self._anchor, self._changed_at = sig, now
            if self._busy_since is None:
                self._busy_since = now
            if now - self._busy_since >= self.max_wait_s and self._is_new(sig):
                return self._mark_read(sig, moving=True)
            return False
        if now - self._changed_at < self.stable_s:
            return False
        # after a forced read, even a small difference may be the rest of the text
        if not self._is_new(sig, SETTLE_DELTA if self._read_moving else CELL_DELTA):
            self._busy_since, self._read_moving = None, False
            return False
        return self._mark_read(sig)

    def reset(self) -> None:
        """Forget what was seen and read: the next settled picture is read even if it never changes."""
        self._anchor = self._read = self._busy_since = None
        self._read_moving = False

    def _is_new(self, sig: np.ndarray, delta: int = CELL_DELTA) -> bool:
        return self._read is None or _differs(sig, self._read, delta)

    def _mark_read(self, sig: np.ndarray, moving: bool = False) -> bool:
        self._read, self._busy_since, self._read_moving = sig, None, moving
        return True
