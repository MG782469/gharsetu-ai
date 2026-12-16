"""Keep a single unconfirmed web scan per family, without writing a rejected photo to storage."""
from __future__ import annotations

import io
import secrets
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass

from PIL import Image, ImageFilter

from app.domain.models import DocFields


def quality_issue(data: bytes) -> str | None:
    """Conservative capture checks. Neither a legibility guarantee nor an authenticity test."""
    try:
        with Image.open(io.BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as im:
            if im.width * im.height > 16_000_000 or min(im.size) < 120:
                return "size"
            im.thumbnail((1400, 1400))
            gray = im.convert("L")
            lo, hi = gray.getextrema()
            if hi - lo < 40:
                return "contrast"
            # Ignore the frame itself. A flat, defocused page has almost no sharp edges.
            edge = gray.filter(ImageFilter.FIND_EDGES).crop((2, 2, gray.width - 2, gray.height - 2))
            if sum(edge.histogram()[45:]) < max(16, edge.width * edge.height // 10000):
                return "blur"
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return "format"
    return None


@dataclass
class Scan:
    token: str
    version: int
    expires: float
    fields: DocFields
    image: bytes
    mime: str


class ScanReviews:
    def __init__(self, clock=time.monotonic, limit=24 * 1024 * 1024):
        self.clock = clock
        self.limit = limit
        self.items: OrderedDict[str, Scan] = OrderedDict()
        self.lock = threading.Lock()

    def _sweep(self):
        now = self.clock()
        while self.items and next(iter(self.items.values())).expires <= now:
            self.items.popitem(last=False)

    def replace_pending(self, case, image, mime):
        """Only reuse an identical unconfirmed page in this case and version.
        Consume the old token even on a miss. Never keep a second image cache.
        """
        with self.lock:
            self._sweep()
            prev = self.items.pop(case.id, None)
            if prev and prev.version == case.version and prev.mime == mime and prev.image == image:
                return prev.fields
        return None

    def discard(self, case_id):
        with self.lock:
            self._sweep()
            self.items.pop(case_id, None)

    def offer(self, case, fields, image, mime):
        with self.lock:
            self._sweep()
            self.items.pop(case.id, None)
            scan = Scan(secrets.token_hex(8), case.version, self.clock() + 300, fields, image, mime)
            self.items[case.id] = scan
            while sum(len(x.image) for x in self.items.values()) > self.limit:
                self.items.popitem(last=False)
            return scan.token

    def take(self, case, token):
        with self.lock:
            self._sweep()
            item = self.items.get(case.id)
            if not item or item.token != token:
                return None
            self.items.pop(case.id)
            return item if item.version == case.version else None
