"""SQLite storage layer for Qisi baseline + isolated F35 Feynman tables."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

DEFAULT_DB_PATH = Path(__file__).parent / "qisi.db"


@contextmanager
def get_conn(db_path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection and always close it on exit (prevents Windows WinError 32 & ResourceWarning)."""
    target = db_path if db_path is not None else DEFAULT_DB_PATH
    conn = sqlite3.connect(str(target), timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_baseline_db(db_path: Optional[Path] = None) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS baseline_events ("
            "client_id TEXT PRIMARY KEY, learner_id TEXT NOT NULL, payload_json TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        conn.commit()


def init_feynman_db(db_path: Optional[Path] = None) -> None:
    """Create isolated F35 tables without modifying any baseline table."""
    with get_conn(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS feynman_sessions (
                session_id TEXT PRIMARY KEY,
                learner_id TEXT NOT NULL,
                pack_id TEXT NOT NULL DEFAULT 'game_design_v1',
                node_id TEXT NOT NULL,
                current_round INTEGER DEFAULT 1,
                status TEXT DEFAULT 'active',
                history_json TEXT NOT NULL,
                report_json TEXT,
                total_score INTEGER DEFAULT 0,
                fallback_used INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS feynman_progress (
                learner_id TEXT PRIMARY KEY,
                completed_nodes_json TEXT NOT NULL DEFAULT '[]',
                node_stars_json TEXT NOT NULL DEFAULT '{}',
                streak_days INTEGER DEFAULT 0,
                last_checkin_date TEXT,
                daily_completed_count INTEGER DEFAULT 0,
                unlocked_badges_json TEXT NOT NULL DEFAULT '[]'
            )
            """
        )
        conn.commit()


def create_feynman_session(
    session_id: str,
    learner_id: str,
    pack_id: str,
    node_id: str,
    history: List[Dict[str, Any]],
    now_iso: str,
    db_path: Optional[Path] = None,
) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO feynman_sessions (
                session_id, learner_id, pack_id, node_id, current_round, status,
                history_json, report_json, total_score, fallback_used, created_at, updated_at
            ) VALUES (?, ?, ?, ?, 1, 'active', ?, NULL, 0, 0, ?, ?)
            """,
            (
                session_id,
                learner_id,
                pack_id,
                node_id,
                json.dumps(history, ensure_ascii=False),
                now_iso,
                now_iso,
            ),
        )
        conn.commit()


def get_feynman_session(
    session_id: str, db_path: Optional[Path] = None
) -> Optional[Dict[str, Any]]:
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM feynman_sessions WHERE session_id = ?", (session_id,)
        ).fetchone()
    if row is None:
        return None
    d = dict(row)
    d["history"] = json.loads(d["history_json"])
    d["report"] = json.loads(d["report_json"]) if d["report_json"] else None
    return d


def update_feynman_session(
    session_id: str,
    *,
    current_round: int,
    status: str,
    history: List[Dict[str, Any]],
    report: Optional[Dict[str, Any]],
    total_score: int,
    fallback_used: bool,
    updated_at: str,
    db_path: Optional[Path] = None,
) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            """
            UPDATE feynman_sessions
            SET current_round = ?, status = ?, history_json = ?, report_json = ?,
                total_score = ?, fallback_used = ?, updated_at = ?
            WHERE session_id = ?
            """,
            (
                current_round,
                status,
                json.dumps(history, ensure_ascii=False),
                json.dumps(report, ensure_ascii=False) if report is not None else None,
                int(total_score),
                1 if fallback_used else 0,
                updated_at,
                session_id,
            ),
        )
        conn.commit()


def get_feynman_progress(
    learner_id: str, db_path: Optional[Path] = None
) -> Dict[str, Any]:
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM feynman_progress WHERE learner_id = ?", (learner_id,)
        ).fetchone()
    if row is None:
        return {
            "learner_id": learner_id,
            "completed_nodes": [],
            "node_stars": {},
            "streak_days": 0,
            "last_checkin_date": None,
            "daily_quota": 2,
            "daily_completed_count": 0,
            "unlocked_badges": [],
        }
    return {
        "learner_id": row["learner_id"],
        "completed_nodes": json.loads(row["completed_nodes_json"]),
        "node_stars": json.loads(row["node_stars_json"]),
        "streak_days": int(row["streak_days"]),
        "last_checkin_date": row["last_checkin_date"],
        "daily_quota": 2,
        "daily_completed_count": int(row["daily_completed_count"]),
        "unlocked_badges": json.loads(row["unlocked_badges_json"]),
    }


def save_feynman_progress(
    learner_id: str,
    *,
    completed_nodes: List[str],
    node_stars: Dict[str, int],
    streak_days: int,
    last_checkin_date: Optional[str],
    daily_completed_count: int,
    unlocked_badges: List[str],
    db_path: Optional[Path] = None,
) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO feynman_progress (
                learner_id, completed_nodes_json, node_stars_json, streak_days,
                last_checkin_date, daily_completed_count, unlocked_badges_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(learner_id) DO UPDATE SET
                completed_nodes_json = excluded.completed_nodes_json,
                node_stars_json = excluded.node_stars_json,
                streak_days = excluded.streak_days,
                last_checkin_date = excluded.last_checkin_date,
                daily_completed_count = excluded.daily_completed_count,
                unlocked_badges_json = excluded.unlocked_badges_json
            """,
            (
                learner_id,
                json.dumps(completed_nodes, ensure_ascii=False),
                json.dumps(node_stars, ensure_ascii=False),
                int(streak_days),
                last_checkin_date,
                int(daily_completed_count),
                json.dumps(unlocked_badges, ensure_ascii=False),
            ),
        )
        conn.commit()
