"""Meta WhatsApp Cloud API: signature check, media download, sending replies."""
from __future__ import annotations

import hashlib
import hmac
import logging

import httpx

from app.channel.whatsapp import build_outbound

log = logging.getLogger("gharsetu.meta")
GRAPH = "https://graph.facebook.com/v21.0"


def verify_signature(app_secret: str, raw: bytes, header: str | None) -> bool:
    if not app_secret or not header or not header.startswith("sha256="):
        return False
    good = hmac.new(app_secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(good, header[len("sha256="):])


class MetaClient:
    def __init__(self, token: str, phone_number_id: str, http=None):
        self._h = {"Authorization": f"Bearer {token}"}
        self._pnid = phone_number_id
        self._http = http or httpx.Client()

    def download_media(self, media_id: str) -> tuple[bytes, str]:
        meta = self._http.get(f"{GRAPH}/{media_id}", headers=self._h, timeout=15)
        meta.raise_for_status()
        info = meta.json()
        blob = self._http.get(info["url"], headers=self._h, timeout=30)
        blob.raise_for_status()
        return blob.content, info.get("mime_type", "application/octet-stream")

    def send(self, to: str, reply: dict) -> None:
        r = self._http.post(f"{GRAPH}/{self._pnid}/messages", json=build_outbound(to, reply), headers=self._h, timeout=15)
        try:
            r.raise_for_status()
        except Exception as exc:  # never log the number or token
            log.warning("whatsapp send failed: %s", type(exc).__name__)
