import argparse
import os
import sqlite3
from pathlib import Path


def database_path() -> Path:
    return Path(os.getenv("TICKET_DB_PATH", "data/tickets.sqlite3"))


def initialize(path: Path | None = None) -> None:
    path = path or database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE IF NOT EXISTS tickets (id TEXT PRIMARY KEY, subject TEXT NOT NULL, status TEXT NOT NULL)")
        connection.executemany(
            "INSERT OR IGNORE INTO tickets VALUES (?, ?, ?)",
            [("TKT-1001", "Example: API access request", "open"),
             ("TKT-1002", "Example: documentation update", "closed")],
        )


def lookup(ticket_id: str, path: Path | None = None) -> dict | None:
    path = (path or database_path()).resolve()
    with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as connection:
        connection.execute("PRAGMA query_only = ON")
        row = connection.execute("SELECT id, subject, status FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    return dict(zip(("id", "subject", "status"), row, strict=True)) if row else None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Initialize example tickets")
    parser.add_argument("action", choices=["init"])
    parser.parse_args()
    initialize()
