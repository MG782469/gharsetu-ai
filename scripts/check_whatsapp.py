"""Read WhatsApp configuration without printing values. Optional read-only Meta check."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.channel.meta import graph_base
from app.config import Settings


def check(settings, *, online=False, get=httpx.get):
    required = ("WHATSAPP_TOKEN", "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_VERIFY_TOKEN", "WHATSAPP_APP_SECRET")
    missing = [name for name in required if not getattr(settings, name).strip()]
    if missing:
        print("Missing configuration:", ", ".join(missing))
        return 1
    phone = settings.WHATSAPP_PHONE_NUMBER_ID
    if not phone.isascii() or not phone.isdigit():
        print("Use the numeric phone number ID from Meta.")
        return 1
    try:
        base = graph_base(settings.WHATSAPP_GRAPH_VERSION)
    except ValueError as error:
        print(error)
        return 1
    print("Configuration present. Live mode enabled:", settings.WHATSAPP_MODE == "live")
    if online:
        try:
            result = get(f"{base}/{phone}", params={"fields": "id"}, timeout=12,
                         headers={"Authorization": "Bearer " + settings.WHATSAPP_TOKEN})
            if result.status_code != 200 or str(result.json().get("id")) != phone:
                print("Phone ID read failed. Check Graph version, phone ID and token permissions.")
                return 1
        except (httpx.HTTPError, ValueError, AttributeError):
            print("Meta check unavailable. No message sent.")
            return 1
        print("Meta returned the matching phone ID. Delivery and webhook subscription still need a test.")
    else:
        print("Offline check only. No Meta request sent.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--online", action="store_true", help="Read the configured phone ID directly from Meta")
    raise SystemExit(check(Settings.from_env(), online=parser.parse_args().online))
