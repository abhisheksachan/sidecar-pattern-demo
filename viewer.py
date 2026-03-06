#!/usr/bin/env python3
"""
viewer.py — tail and query logs from the ingest service.

Usage:
    python viewer.py                    # last 30 logs across all services
    python viewer.py --service order-service
    python viewer.py --level ERROR
    python viewer.py --limit 100
    python viewer.py --stats            # show aggregated counts
    python viewer.py --watch            # live tail (polls every 2s)
"""
import argparse
import json
import sys
import time
import urllib.request
import urllib.parse

BASE_URL = "http://localhost:8000"

LEVEL_COLORS = {
    "INFO":     "\033[32m",   # green
    "WARNING":  "\033[33m",   # yellow
    "ERROR":    "\033[31m",   # red
    "CRITICAL": "\033[35m",   # magenta
    "DEBUG":    "\033[36m",   # cyan
}
RESET = "\033[0m"
BOLD  = "\033[1m"


def fetch(path: str):
    with urllib.request.urlopen(BASE_URL + path, timeout=5) as r:
        return json.loads(r.read())


def print_logs(rows):
    if not rows:
        print("  (no logs found)")
        return
    for r in reversed(rows):  # oldest first
        color = LEVEL_COLORS.get(r["level"], "")
        print(
            f"{r['timestamp'][:23]}  "
            f"{color}{r['level']:8}{RESET}  "
            f"{BOLD}{r['service']:18}{RESET}  "
            f"{r['message']}"
        )


def build_url(args) -> str:
    params = {}
    if args.service:
        params["service"] = args.service
    if args.level:
        params["level"] = args.level.upper()
    params["limit"] = args.limit
    qs = urllib.parse.urlencode(params)
    return f"/logs?{qs}"


def main():
    parser = argparse.ArgumentParser(description="Sidecar demo log viewer")
    parser.add_argument("--service", help="Filter by service name")
    parser.add_argument("--level",   help="Filter by level (INFO/WARNING/ERROR)")
    parser.add_argument("--limit",   type=int, default=30, help="Number of rows (default 30)")
    parser.add_argument("--stats",   action="store_true", help="Show aggregated stats")
    parser.add_argument("--watch",   action="store_true", help="Live tail (polls every 2s)")
    args = parser.parse_args()

    if args.stats:
        data = fetch("/stats")
        print(f"\n{BOLD}Total logs:{RESET} {data['total']}\n")
        print(f"{BOLD}By service:{RESET}")
        for svc, cnt in sorted(data["by_service"].items()):
            print(f"  {svc:20} {cnt}")
        print(f"\n{BOLD}By level:{RESET}")
        for lvl, cnt in sorted(data["by_level"].items()):
            color = LEVEL_COLORS.get(lvl, "")
            print(f"  {color}{lvl:10}{RESET} {cnt}")
        return

    url = build_url(args)

    if args.watch:
        seen_ids = set()
        print(f"Watching logs… (Ctrl-C to stop)\n")
        while True:
            try:
                rows = fetch(url)
                new = [r for r in rows if r["id"] not in seen_ids]
                if new:
                    print_logs(new)
                    seen_ids.update(r["id"] for r in new)
            except Exception as e:
                print(f"[viewer] Error: {e}")
            time.sleep(2)
    else:
        rows = fetch(url)
        print_logs(rows)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
    except urllib.error.URLError:
        print("Cannot reach ingest service at http://localhost:8000")
        print("Make sure docker-compose is running: docker-compose up")
        sys.exit(1)
