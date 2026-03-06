# Sidecar Pattern Demo

A minimal, runnable demonstration of the **sidecar pattern** for log collection.

---

## What is the Sidecar Pattern?

A sidecar is a helper process that runs **co-located** with a service — sharing its local filesystem — without the service knowing anything about it. The service writes logs to a local file; the sidecar independently reads those logs and ships them somewhere else.

This mirrors how Kubernetes sidecars work: two containers in the same Pod share the same local volume.

---

## Architecture

```
Region A                          Region B                          Region C
┌──────────────┐                  ┌──────────────┐                  ┌──────────────┐
│ order-service│                  │payment-service                  │  user-service│
│  writes logs │                  │  writes logs │                  │  writes logs │
│              │                  │              │                  │              │
│  [sidecar_a] │                  │  [sidecar_b] │                  │  [sidecar_c] │
│  reads local │                  │  reads local │                  │  reads local │
│  ships logs  │                  │  ships logs  │                  │  ships logs  │
└──────┬───────┘                  └──────┬───────┘                  └──────┬───────┘
       │                                 │                                 │
       └─────────────────────────────────▼─────────────────────────────────┘
                                  ┌──────────────┐
                                  │ ingest service│
                                  │  (FastAPI)    │
                                  │  SQLite WAL   │
                                  └──────────────┘
```

**Key point:** each service and its sidecar share an **isolated, private volume** (`logs_a`, `logs_b`, `logs_c`). No service can see another service's logs. The sidecars ship independently to a central ingest endpoint.

---

## Components

| Component | Description |
|---|---|
| `service/service.py` | Generates realistic domain-specific dummy logs for order, payment, and user services |
| `sidecar/agent.py` | Polls the local log file, tracks read offset, batches and POSTs new lines to the ingest service |
| `ingest_service/main.py` | FastAPI app — receives log batches, writes to SQLite with WAL mode enabled |
| `viewer.py` | Local CLI tool to query and tail logs from the ingest service |

---

## Design Decisions

### WAL mode on SQLite
Three sidecars write concurrently. SQLite's default journal mode uses file-level locking and would cause `database is locked` errors. WAL (Write-Ahead Log) mode allows concurrent writes without blocking reads.

### HTTP ingest endpoint
Rather than sidecars writing directly to the database file, they POST to a FastAPI endpoint. This:
- Serialises writes cleanly
- Makes it trivial to swap the backend (ClickHouse, Loki, etc.)
- Works correctly even if the DB is on a remote host

### Offset file
Each sidecar stores its last-read byte position in a `.offset` file alongside the log file. On restart it seeks to that position — no duplicate inserts.

### Known gaps (acceptable for demo)
- **Log rotation** — tracked by filename, not inode. File rotation would reset the offset.
- **No persistent retry queue** — if ingest is down, in-flight logs are retried 3x then dropped.
- **SQLite is single-node** — for production use Loki, ClickHouse, or Elasticsearch.

---

## Quick Start

**Prerequisites:** Docker + Docker Compose

```bash
# Build images
docker-compose build

# Start everything
docker-compose up

# Stop
docker-compose down
```

---

## Viewing Logs

The `viewer.py` script queries the ingest service at `http://localhost:8000`.

```bash
# Last 30 logs (default)
python viewer.py

# Live tail — polls every 2s
python viewer.py --watch

# Aggregated stats
python viewer.py --stats

# Filter by service
python viewer.py --service order-service

# Filter by level
python viewer.py --level ERROR

# Combine filters
python viewer.py --service payment-service --level WARNING --limit 50
```

### Example output

```
2026-03-06T10:41:02.123  INFO      order-service       Order #4821 created for user user_42
2026-03-06T10:41:03.456  WARNING   payment-service     Payment #7193 gateway timeout, retrying
2026-03-06T10:41:04.789  ERROR     user-service        User user_91 account locked after too many failed attempts
```

---

## REST API

The ingest service exposes a few endpoints directly:

| Endpoint | Description |
|---|---|
| `GET /health` | Health check |
| `POST /logs` | Ingest a batch of log entries (used by sidecars) |
| `GET /logs?service=X&level=Y&limit=N` | Query logs |
| `GET /stats` | Aggregated counts by service and level |

---

## Project Structure

```
sidecar-pattern-demo/
├── docker-compose.yml
├── viewer.py
├── ingest_service/
│   ├── Dockerfile
│   ├── main.py
│   └── requirements.txt
├── service/
│   ├── Dockerfile
│   └── service.py
└── sidecar/
    ├── Dockerfile
    └── agent.py
```
