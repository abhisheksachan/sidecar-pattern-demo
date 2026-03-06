import os
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

DB_PATH = os.environ.get("DB_PATH", "/data/logs.db")


def get_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    # WAL mode: allows concurrent reads while writing, much better throughput
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS logs (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            service     TEXT    NOT NULL,
            level       TEXT    NOT NULL,
            message     TEXT    NOT NULL,
            timestamp   TEXT    NOT NULL,
            ingested_at TEXT    NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_service   ON logs(service)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_level     ON logs(level)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_timestamp ON logs(timestamp)")
    conn.commit()
    conn.close()
    print("[ingest] Database initialised with WAL mode")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Log Ingest Service", lifespan=lifespan)


class LogEntry(BaseModel):
    service: str
    level: str
    message: str
    timestamp: str


@app.post("/logs", status_code=200)
def ingest_logs(entries: List[LogEntry]):
    if not entries:
        return {"inserted": 0}

    ingested_at = datetime.now(timezone.utc).isoformat()
    rows = [
        (e.service, e.level, e.message, e.timestamp, ingested_at)
        for e in entries
    ]
    conn = get_db()
    try:
        conn.executemany(
            "INSERT INTO logs (service, level, message, timestamp, ingested_at) VALUES (?,?,?,?,?)",
            rows,
        )
        conn.commit()
    finally:
        conn.close()

    print(f"[ingest] Inserted {len(rows)} rows")
    return {"inserted": len(rows)}


@app.get("/logs")
def query_logs(
    service: Optional[str] = None,
    level: Optional[str] = None,
    limit: int = 50,
):
    conditions, params = [], []
    if service:
        conditions.append("service = ?")
        params.append(service)
    if level:
        conditions.append("level = ?")
        params.append(level.upper())

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    params.append(min(limit, 500))  # hard cap

    conn = get_db()
    try:
        rows = conn.execute(
            f"SELECT id, service, level, message, timestamp, ingested_at "
            f"FROM logs {where} ORDER BY id DESC LIMIT ?",
            params,
        ).fetchall()
    finally:
        conn.close()

    return [
        {
            "id": r[0],
            "service": r[1],
            "level": r[2],
            "message": r[3],
            "timestamp": r[4],
            "ingested_at": r[5],
        }
        for r in rows
    ]


@app.get("/stats")
def stats():
    conn = get_db()
    try:
        total = conn.execute("SELECT COUNT(*) FROM logs").fetchone()[0]
        by_service = conn.execute(
            "SELECT service, COUNT(*) FROM logs GROUP BY service"
        ).fetchall()
        by_level = conn.execute(
            "SELECT level, COUNT(*) FROM logs GROUP BY level"
        ).fetchall()
    finally:
        conn.close()

    return {
        "total": total,
        "by_service": dict(by_service),
        "by_level": dict(by_level),
    }


@app.get("/health")
def health():
    return {"status": "ok"}
