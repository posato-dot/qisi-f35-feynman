"""Qisi FastAPI entrypoint (baseline routes untouched + 6 new /api/feynman/* routes)."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from feynman_agent import (
    FeynmanAgent,
    build_opening_prompt,
    evaluate_badges,
    get_node,
    get_related_sources,
    list_sources,
    load_pack,
    score_to_stars,
    update_user_streak,
)
from storage import (
    DEFAULT_DB_PATH,
    create_feynman_session,
    get_conn,
    get_feynman_progress,
    get_feynman_session,
    init_baseline_db,
    init_feynman_db,
    save_feynman_progress,
    update_feynman_session,
)

app = FastAPI(title="Qisi Baseline + F35")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

init_baseline_db()
init_feynman_db()

feynman_agent = FeynmanAgent()

# Mount built frontend if present (aligns with http://127.0.0.1:8000/app/)
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend"
if FRONTEND_DIST.exists() and (FRONTEND_DIST / "index.html").exists():
    app.mount("/app", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")


# =============================================================================
# Baseline Routes (DO NOT MODIFY path, method, request, or response schema)
# =============================================================================
class AnswerPayload(BaseModel):
    client_id: str
    learner_id: str
    item_id: str
    answer: str


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "qisi-baseline"}


@app.post("/api/answer")
def submit_answer(body: AnswerPayload):
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        cur = conn.execute("SELECT client_id FROM baseline_events WHERE client_id = ?", (body.client_id,))
        if cur.fetchone():
            return {"status": "duplicate_ignored", "client_id": body.client_id}
        conn.execute(
            "INSERT INTO baseline_events (client_id, learner_id, payload_json, created_at) VALUES (?, ?, ?, ?)",
            (body.client_id, body.learner_id, json.dumps(body.model_dump(), ensure_ascii=False), now),
        )
        conn.commit()
    return {"status": "accepted", "client_id": body.client_id}


# =============================================================================
# F35 Feynman Challenge Routes (6 new routes under /api/feynman/*)
# =============================================================================
class StartChallengeRequest(BaseModel):
    learner_id: str = Field(..., min_length=1)
    node_id: str = Field(..., min_length=1)
    pack_id: str = Field(default="game_design_v1", min_length=1)


class TurnRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    user_message: str = Field(..., min_length=1)


@app.get("/api/feynman/packs")
def api_get_pack(pack_id: str = Query(default="game_design_v1")):
    try:
        pack = load_pack(pack_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "pack_id": pack["pack_id"],
        "title": pack["title"],
        "version": pack.get("version", "1.0.0"),
        "chapters": pack["chapters"],
        "nodes": pack["nodes"],
        "badges": pack["badges"],
        "sources": pack["sources"],
    }


@app.get("/api/feynman/sources")
def api_get_sources(
    module: Optional[str] = Query(default=None),
    pack_id: str = Query(default="game_design_v1"),
):
    try:
        return list_sources(pack_id=pack_id, module=module)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/feynman/progress/{learner_id}")
def api_get_progress(learner_id: str):
    return get_feynman_progress(learner_id, db_path=DEFAULT_DB_PATH)


@app.post("/api/feynman/start")
def api_start_challenge(body: StartChallengeRequest):
    try:
        pack = load_pack(body.pack_id)
        node = get_node(pack, body.node_id)
    except (FileNotFoundError, KeyError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    now = datetime.now(timezone.utc).isoformat()
    session_id = f"feyn_{uuid.uuid4().hex[:12]}"
    opening = build_opening_prompt(node)
    history = [{"role": "assistant", "content": opening, "round": 1, "ts": now}]

    create_feynman_session(
        session_id=session_id,
        learner_id=body.learner_id,
        pack_id=body.pack_id,
        node_id=body.node_id,
        history=history,
        now_iso=now,
        db_path=DEFAULT_DB_PATH,
    )
    return {
        "session_id": session_id,
        "node": node,
        "warmup_questions": node.get("warmup_questions", []),
        "opening_prompt": opening,
        "current_round": 1,
    }


@app.post("/api/feynman/turn")
def api_feynman_turn(body: TurnRequest):
    session = get_feynman_session(body.session_id, db_path=DEFAULT_DB_PATH)
    if session is None:
        raise HTTPException(status_code=404, detail=f"Session not found: {body.session_id}")
    if session["status"] != "active":
        raise HTTPException(status_code=400, detail=f"Session is already {session['status']}")

    pack = load_pack(session["pack_id"])
    node = get_node(pack, session["node_id"])
    now = datetime.now(timezone.utc).isoformat()
    current_round = int(session["current_round"])

    result = feynman_agent.process_turn(
        node=node,
        history=session["history"],
        current_round=current_round,
        user_message=body.user_message.strip(),
    )

    updated_history = session["history"] + [
        {"role": "user", "content": body.user_message.strip(), "round": current_round, "ts": now},
        {"role": "assistant", "content": result["ai_reply"], "round": result["next_round"], "ts": now},
    ]

    report = result["report"]
    total_score = int(report["total_score"]) if report else 0
    fallback_used = bool(result["meta"].get("fallback_used", False))

    update_feynman_session(
        body.session_id,
        current_round=result["next_round"],
        status=result["status"],
        history=updated_history,
        report=report,
        total_score=total_score,
        fallback_used=fallback_used or bool(session["fallback_used"]),
        updated_at=now,
        db_path=DEFAULT_DB_PATH,
    )

    newly_unlocked_badges = []
    if result["status"] == "completed" and report is not None:
        prog = get_feynman_progress(session["learner_id"], db_path=DEFAULT_DB_PATH)
        completed_nodes = list(prog["completed_nodes"])
        if session["node_id"] not in completed_nodes and total_score >= 60:
            completed_nodes.append(session["node_id"])

        node_stars = dict(prog["node_stars"])
        earned_stars = score_to_stars(total_score)
        node_stars[session["node_id"]] = max(int(node_stars.get(session["node_id"], 0)), earned_stars)

        new_streak, new_date, new_daily = update_user_streak(
            prog["last_checkin_date"],
            prog["streak_days"],
            prog["daily_completed_count"],
        )

        newly_unlocked_badges = evaluate_badges(
            pack=pack,
            completed_nodes=completed_nodes,
            node_stars=node_stars,
            streak_days=new_streak,
            latest_score=total_score,
            existing_badges=prog["unlocked_badges"],
        )
        all_badges = list(prog["unlocked_badges"]) + newly_unlocked_badges

        save_feynman_progress(
            session["learner_id"],
            completed_nodes=completed_nodes,
            node_stars=node_stars,
            streak_days=new_streak,
            last_checkin_date=new_date,
            daily_completed_count=new_daily,
            unlocked_badges=all_badges,
            db_path=DEFAULT_DB_PATH,
        )

    return {
        "session_id": body.session_id,
        "current_round": result["next_round"],
        "status": result["status"],
        "ai_reply": result["ai_reply"],
        "stage_tag": result["stage_tag"],
        "report": report,
        "newly_unlocked_badges": newly_unlocked_badges,
        "meta": result["meta"],
    }


@app.get("/api/feynman/report/{session_id}")
def api_get_report(session_id: str):
    session = get_feynman_session(session_id, db_path=DEFAULT_DB_PATH)
    if session is None:
        raise HTTPException(status_code=404, detail=f"Session not found: {session_id}")
    if session["report"] is None:
        raise HTTPException(status_code=409, detail="Session report not ready yet")

    pack = load_pack(session["pack_id"])
    node = get_node(pack, session["node_id"])
    return {
        "session_id": session_id,
        "node_id": session["node_id"],
        "node_title": node["title"],
        "fallback_used": bool(session["fallback_used"]),
        "report": session["report"],
        "related_sources": get_related_sources(pack, node),
    }
