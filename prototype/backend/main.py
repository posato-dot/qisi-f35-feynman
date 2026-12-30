"""Qisi FastAPI entrypoint (baseline routes untouched + F31 Quiz Rush routes)."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import uuid
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from storage import (
    create_rush_run,
    finalize_rush_run,
    get_conn,
    get_rush_event_by_client_id,
    get_rush_run,
    init_baseline_db,
    init_f31_db,
    list_learner_wrongs,
    record_rush_answer_atomic,
    seed_learner_wrongs,
)
from wrong_rush import (
    build_quiz_rush_stages,
    compute_risk_score,
    evaluate_answer_transition,
    get_bank_map,
    load_wrong_bank,
)

app = FastAPI(title="Qisi Baseline + F31 Quiz Rush")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

init_baseline_db()
init_f31_db()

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
        cur = conn.execute(
            "SELECT client_id FROM baseline_events WHERE client_id = ?", (body.client_id,)
        )
        if cur.fetchone():
            return {"status": "duplicate_ignored", "client_id": body.client_id}
        conn.execute(
            "INSERT INTO baseline_events (client_id, learner_id, payload_json, created_at) VALUES (?, ?, ?, ?)",
            (
                body.client_id,
                body.learner_id,
                json.dumps(body.model_dump(), ensure_ascii=False),
                now,
            ),
        )
        conn.commit()
    return {"status": "accepted", "client_id": body.client_id}


# =============================================================================
# F31 Quiz Rush Routes (Incremental extension)
# =============================================================================


class RushAnswerRequest(BaseModel):
    client_id: str = Field(..., min_length=1)
    run_id: str = Field(..., min_length=1)
    stage_index: int = Field(..., ge=0)
    item_id: str = Field(..., min_length=1)
    selected_answer: str = Field(..., min_length=1)


class RushCompleteRequest(BaseModel):
    run_id: str = Field(..., min_length=1)


class ResetWrongsRequest(BaseModel):
    limit: Optional[int] = Field(default=12, ge=1, le=30)


def _ensure_seeded_if_empty(learner_id: str, default_limit: int = 12) -> None:
    existing = list_learner_wrongs(learner_id, status="all")
    if not existing:
        bank = load_wrong_bank()
        seed_learner_wrongs(learner_id, bank["items"], limit=default_limit, reset=False)


@app.get("/api/wrong/{lid}")
def api_list_wrongs(
    lid: str,
    status: str = Query(default="all", pattern="^(all|unmastered|mastered)$"),
    auto_seed: bool = Query(default=True),
    seed_limit: int = Query(default=12, ge=1, le=30),
):
    if auto_seed:
        _ensure_seeded_if_empty(lid, default_limit=seed_limit)
    rows = list_learner_wrongs(lid, status=status)
    bank_map = get_bank_map()
    enriched = []
    for r in rows:
        b = bank_map.get(r["item_id"], {})
        enriched.append(
            {
                **r,
                "stem": b.get("stem", ""),
                "options": b.get("options", []),
                "explanation": b.get("explanation", ""),
                "risk_score": compute_risk_score(r),
            }
        )
    enriched.sort(key=lambda x: (0 if x["status"] == "unmastered" else 1, -x["risk_score"], x["item_id"]))
    unmastered_count = sum(1 for x in enriched if x["status"] == "unmastered")
    mastered_count = sum(1 for x in enriched if x["status"] == "mastered")
    return {
        "learner_id": lid,
        "total": len(enriched),
        "unmastered_count": unmastered_count,
        "mastered_count": mastered_count,
        "items": enriched,
    }


@app.post("/api/wrong/{lid}/reset")
def api_reset_wrongs(lid: str, body: ResetWrongsRequest = ResetWrongsRequest()):
    bank = load_wrong_bank()
    inserted = seed_learner_wrongs(lid, bank["items"], limit=body.limit, reset=True)
    return {"learner_id": lid, "reset": True, "seeded_count": inserted}


@app.get("/api/game/from-wrongs/{lid}")
def api_game_from_wrongs(
    lid: str,
    stage_size: int = Query(default=3, ge=1, le=6),
    streak_target: int = Query(default=3, ge=1, le=5),
    sort_by_risk: bool = Query(default=True),
    auto_seed: bool = Query(default=True),
    seed_limit: int = Query(default=12, ge=1, le=30),
):
    if auto_seed:
        _ensure_seeded_if_empty(lid, default_limit=seed_limit)
    unmastered = list_learner_wrongs(lid, status="unmastered")
    bank_map = get_bank_map()
    stages = build_quiz_rush_stages(
        unmastered,
        bank_map,
        stage_size=stage_size,
        streak_target=streak_target,
        sort_by_risk=sort_by_risk,
    )
    run_id = f"rush_{uuid.uuid4().hex[:12]}"
    run = create_rush_run(run_id, lid, stages)
    return {
        "run_id": run["run_id"],
        "learner_id": lid,
        "mode": "quiz_rush",
        "streak_target": streak_target,
        "sort_by_risk": sort_by_risk,
        "unmastered_total": len(unmastered),
        "total_stages": len(stages),
        "all_mastered": len(stages) == 0,
        "unlocked_stages": run["unlocked_stages"],
        "cleared_stages": run["cleared_stages"],
        "stages": stages,
    }


@app.post("/api/game/rush/answer")
def api_rush_answer(body: RushAnswerRequest):
    existing_event = get_rush_event_by_client_id(body.client_id)
    if existing_event:
        cached = dict(existing_event["response"])
        cached["duplicate_ignored"] = True
        return cached

    run = get_rush_run(body.run_id)
    if not run:
        raise HTTPException(status_code=404, detail="rush_run_not_found")

    bank_map = get_bank_map()
    try:
        transition = evaluate_answer_transition(
            run=run,
            bank_map=bank_map,
            stage_index=body.stage_index,
            item_id=body.item_id,
            selected_answer=body.selected_answer,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    response_payload = {
        "run_id": body.run_id,
        "learner_id": run["learner_id"],
        "client_id": body.client_id,
        "duplicate_ignored": False,
        **transition,
    }

    written = record_rush_answer_atomic(
        client_id=body.client_id,
        run_id=body.run_id,
        learner_id=run["learner_id"],
        stage_index=body.stage_index,
        item_id=body.item_id,
        selected_answer=body.selected_answer.strip().upper()[:1],
        is_correct=transition["is_correct"],
        new_current_stage=transition["new_current_stage"],
        new_streak=transition["streak_after"],
        new_max_streak=transition["max_streak"],
        new_total_answered=transition["total_answered"],
        new_total_correct=transition["total_correct"],
        unlocked_stages=transition["unlocked_stages"],
        cleared_stages=transition["cleared_stages"],
        new_run_status=transition["run_status"],
        mastered_item_ids=transition["mastered_item_ids"],
        response_payload=response_payload,
    )
    if not written:
        cached_evt = get_rush_event_by_client_id(body.client_id)
        if cached_evt:
            cached = dict(cached_evt["response"])
            cached["duplicate_ignored"] = True
            return cached

    return response_payload


@app.post("/api/game/rush/complete")
def api_rush_complete(body: RushCompleteRequest):
    run = finalize_rush_run(body.run_id)
    if not run:
        raise HTTPException(status_code=404, detail="rush_run_not_found")

    all_wrongs = list_learner_wrongs(run["learner_id"], status="all")
    mastered_ids = sorted(r["item_id"] for r in all_wrongs if r["status"] == "mastered")
    unmastered_ids = sorted(r["item_id"] for r in all_wrongs if r["status"] == "unmastered")

    expected_cleared_items: set[str] = set()
    for idx in run["cleared_stages"]:
        if 0 <= idx < len(run["stages"]):
            expected_cleared_items.update(run["stages"][idx]["item_ids"])

    reconciled = expected_cleared_items.issubset(set(mastered_ids))

    return {
        "run_id": run["run_id"],
        "learner_id": run["learner_id"],
        "status": run["status"],
        "total_stages": run["total_stages"],
        "cleared_stages": run["cleared_stages"],
        "total_answered": run["total_answered"],
        "total_correct": run["total_correct"],
        "accuracy": round(run["total_correct"] / max(1, run["total_answered"]), 4),
        "max_streak": run["max_streak"],
        "mastered_count": len(mastered_ids),
        "unmastered_count": len(unmastered_ids),
        "db_reconciled": reconciled,
    }
