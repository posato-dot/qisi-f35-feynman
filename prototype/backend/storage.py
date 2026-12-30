"""SQLite storage layer for Qisi baseline + F31 Quiz Rush tables."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import sqlite3
from pathlib import Path
from typing import Any, Iterator, Optional

DEFAULT_DB_PATH = Path(__file__).parent / "qisi.db"


def _resolve_db_path(db_path: Optional[Path] = None) -> Path:
    return db_path if db_path is not None else DEFAULT_DB_PATH


@contextmanager
def get_conn(db_path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    """Open SQLite connection and deterministically close it on exit (prevents Windows locks)."""
    conn = sqlite3.connect(str(_resolve_db_path(db_path)), timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


# =============================================================================
# Baseline Table (DO NOT MODIFY schema)
# =============================================================================


def init_baseline_db(db_path: Optional[Path] = None) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS baseline_events ("
            "client_id TEXT PRIMARY KEY, learner_id TEXT NOT NULL, payload_json TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        conn.commit()


# =============================================================================
# F31 Quiz Rush Tables (Independent incremental tables)
# =============================================================================


def init_f31_db(db_path: Optional[Path] = None) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS wrong_items (
                learner_id TEXT NOT NULL,
                item_id TEXT NOT NULL,
                topic TEXT NOT NULL,
                category TEXT NOT NULL,
                difficulty INTEGER NOT NULL,
                wrong_count INTEGER NOT NULL DEFAULT 1,
                days_since_wrong INTEGER NOT NULL DEFAULT 1,
                status TEXT NOT NULL DEFAULT 'unmastered',
                consecutive_correct INTEGER NOT NULL DEFAULT 0,
                mastered_at TEXT,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (learner_id, item_id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS rush_runs (
                run_id TEXT PRIMARY KEY,
                learner_id TEXT NOT NULL,
                total_stages INTEGER NOT NULL,
                current_stage INTEGER NOT NULL DEFAULT 0,
                current_streak INTEGER NOT NULL DEFAULT 0,
                max_streak INTEGER NOT NULL DEFAULT 0,
                total_answered INTEGER NOT NULL DEFAULT 0,
                total_correct INTEGER NOT NULL DEFAULT 0,
                unlocked_stages_json TEXT NOT NULL,
                cleared_stages_json TEXT NOT NULL,
                stages_json TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'in_progress',
                started_at TEXT NOT NULL,
                completed_at TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS rush_events (
                client_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                learner_id TEXT NOT NULL,
                stage_index INTEGER NOT NULL,
                item_id TEXT NOT NULL,
                selected_answer TEXT NOT NULL,
                is_correct INTEGER NOT NULL,
                streak_after INTEGER NOT NULL,
                stage_cleared INTEGER NOT NULL DEFAULT 0,
                response_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_wrong_items_learner_status "
            "ON wrong_items (learner_id, status)"
        )
        conn.commit()


def seed_learner_wrongs(
    learner_id: str,
    bank_items: list[dict[str, Any]],
    limit: Optional[int] = None,
    reset: bool = False,
    db_path: Optional[Path] = None,
) -> int:
    """Seed wrong items for a learner (idempotent unless reset=True)."""
    now = datetime.now(timezone.utc).isoformat()
    selected = bank_items[:limit] if limit is not None else bank_items
    inserted = 0
    with get_conn(db_path) as conn:
        if reset:
            conn.execute("DELETE FROM wrong_items WHERE learner_id = ?", (learner_id,))
            conn.execute("DELETE FROM rush_events WHERE learner_id = ?", (learner_id,))
            conn.execute("DELETE FROM rush_runs WHERE learner_id = ?", (learner_id,))
        for item in selected:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO wrong_items (
                    learner_id, item_id, topic, category, difficulty,
                    wrong_count, days_since_wrong, status, consecutive_correct,
                    mastered_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'unmastered', 0, NULL, ?)
                """,
                (
                    learner_id,
                    item["item_id"],
                    item["topic"],
                    item["category"],
                    int(item["difficulty"]),
                    int(item.get("wrong_count", 1)),
                    int(item.get("days_since_wrong", 1)),
                    now,
                ),
            )
            inserted += cur.rowcount
        conn.commit()
    return inserted


def list_learner_wrongs(
    learner_id: str,
    status: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        if status and status != "all":
            rows = conn.execute(
                "SELECT * FROM wrong_items WHERE learner_id = ? AND status = ? ORDER BY item_id ASC",
                (learner_id, status),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM wrong_items WHERE learner_id = ? ORDER BY item_id ASC",
                (learner_id,),
            ).fetchall()
    return [dict(r) for r in rows]


def create_rush_run(
    run_id: str,
    learner_id: str,
    stages: list[dict[str, Any]],
    db_path: Optional[Path] = None,
) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    unlocked = [0] if stages else []
    cleared: list[int] = []
    status = "in_progress" if stages else "completed"
    completed_at = None if stages else now
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO rush_runs (
                run_id, learner_id, total_stages, current_stage,
                current_streak, max_streak, total_answered, total_correct,
                unlocked_stages_json, cleared_stages_json, stages_json,
                status, started_at, completed_at
            ) VALUES (?, ?, ?, 0, 0, 0, 0, 0, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                learner_id,
                len(stages),
                json.dumps(unlocked),
                json.dumps(cleared),
                json.dumps(stages, ensure_ascii=False),
                status,
                now,
                completed_at,
            ),
        )
        conn.commit()
    return get_rush_run(run_id, db_path=db_path)  # type: ignore[return-value]


def get_rush_run(run_id: str, db_path: Optional[Path] = None) -> Optional[dict[str, Any]]:
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM rush_runs WHERE run_id = ?", (run_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["unlocked_stages"] = json.loads(d.pop("unlocked_stages_json"))
    d["cleared_stages"] = json.loads(d.pop("cleared_stages_json"))
    d["stages"] = json.loads(d.pop("stages_json"))
    return d


def get_rush_event_by_client_id(
    client_id: str, db_path: Optional[Path] = None
) -> Optional[dict[str, Any]]:
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM rush_events WHERE client_id = ?", (client_id,)
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    d["response"] = json.loads(d.pop("response_json"))
    return d


def record_rush_answer_atomic(
    *,
    client_id: str,
    run_id: str,
    learner_id: str,
    stage_index: int,
    item_id: str,
    selected_answer: str,
    is_correct: bool,
    new_current_stage: int,
    new_streak: int,
    new_max_streak: int,
    new_total_answered: int,
    new_total_correct: int,
    unlocked_stages: list[int],
    cleared_stages: list[int],
    new_run_status: str,
    mastered_item_ids: list[str],
    response_payload: dict[str, Any],
    db_path: Optional[Path] = None,
) -> bool:
    """Atomically record answer event, update run state, and write back wrong_items status."""
    now = datetime.now(timezone.utc).isoformat()
    completed_at = now if new_run_status == "completed" else None
    with get_conn(db_path) as conn:
        existing = conn.execute(
            "SELECT client_id FROM rush_events WHERE client_id = ?", (client_id,)
        ).fetchone()
        if existing:
            return False

        conn.execute(
            """
            INSERT INTO rush_events (
                client_id, run_id, learner_id, stage_index, item_id,
                selected_answer, is_correct, streak_after, stage_cleared,
                response_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                client_id,
                run_id,
                learner_id,
                stage_index,
                item_id,
                selected_answer,
                1 if is_correct else 0,
                new_streak,
                1 if mastered_item_ids else 0,
                json.dumps(response_payload, ensure_ascii=False),
                now,
            ),
        )

        conn.execute(
            """
            UPDATE rush_runs
            SET current_stage = ?,
                current_streak = ?,
                max_streak = ?,
                total_answered = ?,
                total_correct = ?,
                unlocked_stages_json = ?,
                cleared_stages_json = ?,
                status = ?,
                completed_at = COALESCE(completed_at, ?)
            WHERE run_id = ?
            """,
            (
                new_current_stage,
                new_streak,
                new_max_streak,
                new_total_answered,
                new_total_correct,
                json.dumps(unlocked_stages),
                json.dumps(cleared_stages),
                new_run_status,
                completed_at,
                run_id,
            ),
        )

        if not is_correct:
            conn.execute(
                """
                UPDATE wrong_items
                SET wrong_count = wrong_count + 1,
                    consecutive_correct = 0,
                    days_since_wrong = 0,
                    updated_at = ?
                WHERE learner_id = ? AND item_id = ?
                """,
                (now, learner_id, item_id),
            )
        else:
            conn.execute(
                """
                UPDATE wrong_items
                SET consecutive_correct = consecutive_correct + 1,
                    updated_at = ?
                WHERE learner_id = ? AND item_id = ?
                """,
                (now, learner_id, item_id),
            )

        for mid in mastered_item_ids:
            conn.execute(
                """
                UPDATE wrong_items
                SET status = 'mastered',
                    mastered_at = COALESCE(mastered_at, ?),
                    updated_at = ?
                WHERE learner_id = ? AND item_id = ?
                """,
                (now, now, learner_id, mid),
            )

        conn.commit()
    return True


def finalize_rush_run(run_id: str, db_path: Optional[Path] = None) -> Optional[dict[str, Any]]:
    now = datetime.now(timezone.utc).isoformat()
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM rush_runs WHERE run_id = ?", (run_id,)).fetchone()
        if not row:
            return None
        conn.execute(
            """
            UPDATE rush_runs
            SET status = 'completed',
                completed_at = COALESCE(completed_at, ?)
            WHERE run_id = ?
            """,
            (now, run_id),
        )
        conn.commit()
    return get_rush_run(run_id, db_path=db_path)
