"""Opt-in smoke test. Sends a short recording and synthetic pages to the selected app."""
import argparse
import io
import re
import time
import uuid
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont


def page(text):
    img = Image.new("RGB", (1200, 600), "white")
    draw = ImageDraw.Draw(img)
    if text:
        draw.multiline_text((50, 50), text + "\nSYNTHETIC TEST ONLY\nRef " + uuid.uuid4().hex[:8],
                            font=ImageFont.load_default(size=46), fill="black", spacing=20)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def clean(s):
    return re.sub(r"[^\w\s]", "", s.casefold()).strip()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("url")
    p.add_argument("recording", type=Path, help="WAV of your own voice saying 'my status'")
    p.add_argument("--expected", default="my status")
    p.add_argument("--send-test-data", action="store_true", required=True)
    a = p.parse_args()
    url = httpx.URL(a.url)
    if url.scheme != "https" and url.host not in {"localhost", "127.0.0.1"}:
        p.error("HTTPS required outside localhost")
    audio = a.recording.read_bytes()
    if audio[:4] != b"RIFF" or audio[8:12] != b"WAVE" or not clean(a.expected):
        p.error("Supply a WAV and non-empty expected transcript")
    with httpx.Client(base_url=a.url, headers={"X-Session-Id": uuid.uuid4().hex}, timeout=90, trust_env=url.host not in {"localhost", "127.0.0.1"}) as client:
        def send(label, **kwargs):
            start = time.monotonic()
            resp = client.post("/api/channel/inbound", **kwargs)
            resp.raise_for_status()
            rows = resp.json()["replies"]
            print(label, round((time.monotonic() - start) * 1000), "ms", [r["kind"] for r in rows])
            return rows

        start = time.monotonic()
        client.get("/chat").raise_for_status()
        print("Chat page", round((time.monotonic() - start) * 1000), "ms")
        send("start", json={"text": "hello"})
        send("consent", json={"button_id": "consent:yes"})
        rows = send("voice", data={"preview": "1"}, files={"file": ("voice.wav", audio, "audio/wav")})
        heard = next((r["data"]["heard"] for r in rows if (r.get("data") or {}).get("heard")), "")
        print("Transcript:", repr(heard))
        good = clean(heard) == clean(a.expected) and any(r["kind"] == "voice_preview" for r in rows)
        print("Voice preview and transcript:", "PASS" if good else "FAIL")
        for title, text in [("land_record", "LAND RECORD\nName: Anita Roy\nVillage: Sundarpur\nPlot: 37"),
                            ("blank", "")]:
            rows = send(title, files={"file": ("page.png", page(text), "image/png")})
            kinds = {r["kind"] for r in rows}
            if text:
                ok = any(r["kind"] == "scan_review" and r["data"].get("doc_type") == title
                         and "anita roy" in r["text"].lower() for r in rows)
            else:
                ok = "retake" in kinds and "document" not in kinds
            ok = ok and "sample_match" not in kinds
            print(title, "PASS" if ok else "FAIL")
            good = good and ok
        if not good:
            raise SystemExit("Review required: transcript, document extraction or blank-page handling failed.")
        print("Expected transcript, name, document type and blank-page rejection observed.")


if __name__ == "__main__":
    main()
