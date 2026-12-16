"""WhatsApp Cloud API shapes <-> internal Inbound / reply dicts. The web chat uses the same reply dicts."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class Inbound:
    msg_id: str
    from_id: str
    ts: datetime
    kind: str  # text | audio | image | button
    text: str | None = None
    media: bytes | None = None
    mime: str | None = None
    button_id: str | None = None
    channel: str = "whatsapp"
    media_id: str | None = None
    preview_voice: bool = False
    reviewed_voice: bool = False
    voice_profile: str = "auto"
    hindi_alternative: str = ""
    denoise: bool = False


def parse_inbound(payload: dict) -> list[Inbound]:
    out: list[Inbound] = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            for m in change.get("value", {}).get("messages", []) or []:
                ts = datetime.fromtimestamp(int(m.get("timestamp", "0")), tz=timezone.utc).replace(tzinfo=None)
                base = {"msg_id": m.get("id", ""), "from_id": m.get("from", ""), "ts": ts}
                t = m.get("type")
                if t == "text":
                    out.append(Inbound(kind="text", text=m.get("text", {}).get("body", ""), **base))
                elif t in ("audio", "image"):
                    media = m.get(t, {})
                    out.append(Inbound(kind=t, mime=media.get("mime_type"), media_id=media.get("id"),
                                       text=media.get("caption"), **base))
                elif t == "interactive":
                    interactive = m.get("interactive") or {}
                    br = interactive.get("button_reply") or interactive.get("list_reply") or {}
                    if not br.get("id"):
                        continue
                    out.append(Inbound(kind="button", button_id=br.get("id"), text=br.get("title"), **base))
                elif t == "button":  # quick-reply on a template
                    b = m.get("button", {})
                    out.append(Inbound(kind="button", button_id=b.get("payload"), text=b.get("text"), **base))
    return out


def build_outbound(to: str, reply: dict) -> dict:
    base = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to}
    kind = reply.get("type", "text")
    if kind == "audio":
        return {**base, "type": "audio", "audio": {"link": reply["url"]}}
    buttons = reply.get("buttons") or []
    if len(buttons) > 3:
        if len(buttons) > 10:
            raise ValueError("Use outbound_parts for longer menus")
        rows = [{"id": b["id"][:200], "title": b["title"][:24]} for b in buttons]
        return {**base, "type": "interactive", "interactive": {
            "type": "list", "body": {"text": reply.get("text", "")[:1024]},
            "action": {"button": "Choose / Chunein", "sections": [{"rows": rows}]}}}
    if buttons:
        return {**base, "type": "interactive", "interactive": {
            "type": "button", "body": {"text": reply.get("text", "")[:1024]},
            "action": {"buttons": [{"type": "reply", "reply": {"id": b["id"][:256], "title": b["title"][:20]}}
                                   for b in buttons[:3]]}}}
    return {**base, "type": "text", "text": {"body": reply.get("text", "")[:4096], "preview_url": False}}



def outbound_parts(to: str, reply: dict):
    """Keep the full explanation before any choices, and never drop a later choice."""
    if reply.get("type") == "audio":
        yield build_outbound(to, reply)
        return
    text, choices = reply.get("text", ""), reply.get("buttons") or []
    limit = 1024 if choices else 4096
    while len(text) > limit:
        cut = text.rfind("\n", 0, limit) + 1 or limit
        yield build_outbound(to, {"text": text[:cut]})
        text = text[cut:]
    if not choices:
        yield build_outbound(to, {"text": text})
        return
    for i in range(0, len(choices), 10):
        yield build_outbound(to, {"text": text if not i else "More options / Aur vikalp",
                                  "buttons": choices[i:i + 10]})
