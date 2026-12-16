"""Meta WhatsApp Cloud API: signature check, media download, sending replies."""
from __future__ import annotations

import hashlib
import hmac
import logging
import re

import httpx

from app.channel.whatsapp import outbound_parts

log = logging.getLogger("gharsetu.meta")
def graph_base(version):
    if not re.fullmatch(r"v[0-9]{1,3}\.[0-9]{1,2}", version):
        raise ValueError("WHATSAPP_GRAPH_VERSION must be a Graph version like v23.0")
    return f"https://graph.facebook.com/{version}"


def verify_signature(app_secret: str, raw: bytes, header: str | None) -> bool:
    if not app_secret or not header or not header.startswith("sha256="):
        return False
    good = hmac.new(app_secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(good, header[len("sha256="):])


class MetaClient:
    def __init__(self, token: str, phone_number_id: str, http=None, version="v21.0"):
        self.graph = graph_base(version)
        self._h = {"Authorization": f"Bearer {token}"}
        self._pnid = phone_number_id
        self._http = http or httpx.Client()

    def download_media(self, media_id: str) -> tuple[bytes, str]:
        meta = self._http.get(f"{self.graph}/{media_id}", headers=self._h, timeout=15)
        meta.raise_for_status()
        info = meta.json()
        blob = self._http.get(info["url"], headers=self._h, timeout=30)
        blob.raise_for_status()
        return blob.content, info.get("mime_type", "application/octet-stream")

    def send(self, to: str, reply: dict) -> bool:
        for body in outbound_parts(to, reply):
            try:
                r = self._http.post(f"{self.graph}/{self._pnid}/messages", json=body, headers=self._h, timeout=15)
                r.raise_for_status()
            except Exception as exc:
                log.warning("whatsapp send failed: %s", type(exc).__name__)
                return False
        return True
