"""One baseline, optional idle window, then a first request and two repeats."""
import argparse
import json
import time
from urllib.error import URLError
from urllib.request import Request, urlopen


def measure(url, label):
    started = time.perf_counter()
    try:
        req = Request(url, headers={"Cache-Control": "no-cache", "Accept": "application/json"})
        with urlopen(req, timeout=120) as r:
            data = json.load(r)
            if not isinstance(data, dict) or data.get("ok") is not True:
                raise ValueError("unexpected health response")
            uptime = int(r.headers.get("X-App-Uptime-Seconds", "-1"))
            elapsed = time.perf_counter() - started
            print(f"{label} {elapsed:.3f}s app_uptime_seconds={uptime}", flush=True)
            return uptime, elapsed
    except (URLError, OSError, ValueError) as exc:
        print(f"{label} failed after {time.perf_counter() - started:.3f}s ({exc})", flush=True)
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", nargs="?", default="https://gharsetu-ai.onrender.com")
    parser.add_argument("--idle", type=int, default=0, help="Seconds to sleep with no requests, e.g. 1000")
    args = parser.parse_args()
    if args.idle < 0:
        parser.error("--idle must be non-negative")
    url = args.base.rstrip("/") + "/api/health"
    if args.idle:
        baseline = measure(url, "baseline")
        if baseline is None:
            return 1
        print(f"Waiting {args.idle}s without polling. Close other demo tabs.", flush=True)
        time.sleep(args.idle)
    first = measure(url, "first")
    repeats = [measure(url, f"repeat_{i}") for i in (1, 2)]
    if not first or not all(repeats):
        return 1
    if args.idle and first[0] >= 0 and baseline[0] >= 0:
        if first[0] <= first[1] + 2 and first[0] < baseline[0] + args.idle - 2:
            print("Fresh process during the first request. Check Render events for idle wake vs deployment.")
        elif first[0] < baseline[0] + args.idle - 2:
            print("Process changed earlier during the interval. Cold start unconfirmed.")
        else:
            print("Process stayed warm. No idle wake observed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
