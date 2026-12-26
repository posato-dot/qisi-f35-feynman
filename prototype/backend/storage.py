"""SQLite storage layer for Qisi baseline + F35 tables."""
import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).parent / 'qisi.db'

def get_conn(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn

def init_baseline_db(db_path: Path = DEFAULT_DB_PATH) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            'CREATE TABLE IF NOT EXISTS baseline_events ('
            'client_id TEXT PRIMARY KEY, learner_id TEXT NOT NULL, payload_json TEXT NOT NULL, created_at TEXT NOT NULL)'
        )
        conn.commit()
