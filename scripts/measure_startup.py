"""Measure first and repeat health requests. Run once after idle, without polling."""
import argparse
import json
import time
from urllib.error import URLError
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", nargs="?", default="https://gharsetu-ai.onrender.com")
    args = parser.parse_args()
    url = args.base.rstrip("/") + "/api/health"
    failed = False
    for label in ("first", "repeat_1", "repeat_2"):
        started = time.perf_counter()
        try:
            with urlopen(Request(url, headers={"Cache-Control": "no-cache"}), timeout=120) as r:
                data = json.load(r)
                if not isinstance(data, dict) or data.get("ok") is not True:
                    raise ValueError("unexpected health response")
                uptime = r.headers.get("X-App-Uptime-Seconds", "unknown")
                print(f"{label} {time.perf_counter() - started:.3f}s app_uptime_seconds={uptime}")
        except (URLError, OSError, ValueError) as exc:
            print(f"{label} failed after {time.perf_counter() - started:.3f}s ({exc})")
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
