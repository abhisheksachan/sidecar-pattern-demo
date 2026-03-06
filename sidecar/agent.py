import os
import re
import time
import json
import urllib.request
import urllib.error
from datetime import datetime, timezone

LOG_FILE     = os.environ.get("LOG_FILE",     "/logs/service.log")
INGEST_URL   = os.environ.get("INGEST_URL",   "http://ingest:8000/logs")
SERVICE_NAME = os.environ.get("SERVICE_NAME", "unknown")
POLL_INTERVAL = float(os.environ.get("POLL_INTERVAL", "1.0"))
BATCH_SIZE    = int(os.environ.get("BATCH_SIZE", "50"))

# Offset tracked alongside the log file so it survives container restarts
OFFSET_FILE = LOG_FILE + ".offset"

LOG_RE = re.compile(
    r"^(?P<timestamp>\S+)\s+"
    r"(?P<level>DEBUG|INFO|WARNING|ERROR|CRITICAL)\s+"
    r"\[(?P<service>[^\]]+)\]\s+"
    r"(?P<message>.+)$"
)


# --------------------------------------------------------------------------- #
# Offset persistence
# --------------------------------------------------------------------------- #
def read_offset() -> int:
    try:
        with open(OFFSET_FILE) as f:
            return int(f.read().strip())
    except (FileNotFoundError, ValueError):
        return 0


def save_offset(offset: int):
    with open(OFFSET_FILE, "w") as f:
        f.write(str(offset))


# --------------------------------------------------------------------------- #
# HTTP send with simple retry
# --------------------------------------------------------------------------- #
def send_batch(batch: list, retries: int = 3) -> bool:
    payload = json.dumps(batch).encode()
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(
                INGEST_URL,
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                if resp.status == 200:
                    return True
        except urllib.error.URLError as e:
            print(
                f"[sidecar:{SERVICE_NAME}] Send failed (attempt {attempt}/{retries}): {e}",
                flush=True,
            )
            time.sleep(attempt * 1.5)  # back-off: 1.5s, 3s, 4.5s
    return False


# --------------------------------------------------------------------------- #
# Main poll loop
# --------------------------------------------------------------------------- #
def poll() -> int:
    offset = read_offset()

    if not os.path.exists(LOG_FILE):
        return offset

    with open(LOG_FILE, "r") as fh:
        # Detect log rotation: file shrank since last read
        fh.seek(0, 2)
        file_size = fh.tell()
        if file_size < offset:
            print(f"[sidecar:{SERVICE_NAME}] Log rotation detected — resetting offset", flush=True)
            offset = 0

        fh.seek(offset)
        lines = fh.readlines()
        new_offset = fh.tell()

    if not lines:
        return offset

    batch = []
    for line in lines:
        m = LOG_RE.match(line.strip())
        if m:
            batch.append(m.groupdict())

        if len(batch) >= BATCH_SIZE:
            if not send_batch(batch):
                # Don't advance offset — retry next poll
                return offset
            batch = []

    if batch:
        if not send_batch(batch):
            return offset

    if new_offset != offset:
        print(
            f"[sidecar:{SERVICE_NAME}] Shipped {len(lines)} lines → {INGEST_URL}",
            flush=True,
        )

    return new_offset


def main():
    print(
        f"[sidecar:{SERVICE_NAME}] Started  |  watching: {LOG_FILE}  |  target: {INGEST_URL}",
        flush=True,
    )
    while True:
        try:
            new_offset = poll()
            save_offset(new_offset)
        except Exception as e:
            print(f"[sidecar:{SERVICE_NAME}] Unexpected error: {e}", flush=True)
        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    main()
