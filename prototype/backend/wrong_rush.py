"""Core F31 Quiz Rush engine: risk scoring, stage builder, 3-streak state machine, and writeback."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Optional

DEFAULT_BANK_PATH = Path(__file__).parent / "data" / "f31_wrong_bank.json"

CATEGORY_WEIGHT = {
    "trap": 1.35,
    "boundary": 1.15,
    "normal": 1.00,
}

STAGE_THEMES = [
    ("第一关 · 止血突围", "优先清理最高危顽固错题"),
    ("第二关 · 边界破冰", "攻克高频边界与条件盲区"),
    ("第三关 · 陷阱排雷", "拆解典型直觉误区与反例"),
    ("第四关 · 稳态巩固", "强化核心概念与工程闭环"),
    ("第五关 · 终极清零", "清空剩余错题达成全掌握"),
]


def load_wrong_bank(bank_path: Optional[Path] = None) -> dict[str, Any]:
    path = bank_path if bank_path is not None else DEFAULT_BANK_PATH
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_bank_map(bank_path: Optional[Path] = None) -> dict[str, dict[str, Any]]:
    bank = load_wrong_bank(bank_path)
    return {item["item_id"]: item for item in bank["items"]}


def compute_risk_score(item: dict[str, Any]) -> float:
    """Compute deterministic priority risk score for an unmastered wrong item."""
    wrong_count = max(1, int(item.get("wrong_count", 1)))
    days = max(0, int(item.get("days_since_wrong", 1)))
    difficulty = max(1, int(item.get("difficulty", 1)))
    cat_w = CATEGORY_WEIGHT.get(str(item.get("category", "normal")), 1.0)
    raw = (wrong_count * 2.0 + math.log1p(days) * 1.8 + difficulty * 1.2) * cat_w
    return round(raw, 3)


def build_quiz_rush_stages(
    unmastered_rows: list[dict[str, Any]],
    bank_map: dict[str, dict[str, Any]],
    *,
    stage_size: int = 3,
    streak_target: int = 3,
    sort_by_risk: bool = True,
) -> list[dict[str, Any]]:
    """Build ordered quiz_rush stages from unmastered wrong items with anti-deadlock mini-stage."""
    if not unmastered_rows:
        return []

    stage_size = max(1, int(stage_size))
    streak_target = max(1, int(streak_target))

    enriched: list[dict[str, Any]] = []
    for row in unmastered_rows:
        item_id = row["item_id"]
        bank_item = bank_map.get(item_id)
        if not bank_item:
            continue
        merged = {
            "item_id": item_id,
            "topic": row.get("topic", bank_item["topic"]),
            "category": row.get("category", bank_item["category"]),
            "difficulty": int(row.get("difficulty", bank_item["difficulty"])),
            "wrong_count": int(row.get("wrong_count", bank_item.get("wrong_count", 1))),
            "days_since_wrong": int(row.get("days_since_wrong", bank_item.get("days_since_wrong", 1))),
            "stem": bank_item["stem"],
            "options": bank_item["options"],
            "explanation": bank_item["explanation"],
            "is_self_error": bool(bank_item.get("is_self_error", False)),
        }
        merged["risk_score"] = compute_risk_score(merged)
        enriched.append(merged)

    if sort_by_risk:
        enriched.sort(key=lambda x: (-x["risk_score"], -x["wrong_count"], x["item_id"]))
    else:
        enriched.sort(key=lambda x: x["item_id"])

    stages: list[dict[str, Any]] = []
    for idx in range(0, len(enriched), stage_size):
        chunk = enriched[idx : idx + stage_size]
        stage_idx = len(stages)
        mini_stage = len(chunk) < streak_target
        unlock_streak = min(streak_target, len(chunk))
        theme_title, theme_desc = (
            STAGE_THEMES[stage_idx]
            if stage_idx < len(STAGE_THEMES)
            else (f"第 {stage_idx + 1} 关 · 进阶冲刺", "持续清零未掌握错题")
        )
        stages.append(
            {
                "stage_index": stage_idx,
                "title": f"{theme_title}（迷你冲刺）" if mini_stage else theme_title,
                "subtitle": (
                    f"剩余不足 {streak_target} 题，连对 {unlock_streak} 题即可通关回写"
                    if mini_stage
                    else theme_desc
                ),
                "unlock_streak": unlock_streak,
                "mini_stage": mini_stage,
                "avg_risk_score": round(
                    sum(i["risk_score"] for i in chunk) / max(1, len(chunk)), 3
                ),
                "item_ids": [i["item_id"] for i in chunk],
                "items": chunk,
            }
        )
    return stages


def evaluate_answer_transition(
    *,
    run: dict[str, Any],
    bank_map: dict[str, dict[str, Any]],
    stage_index: int,
    item_id: str,
    selected_answer: str,
) -> dict[str, Any]:
    """Pure state-machine transition for a single quiz_rush answer submission."""
    stages = run["stages"]
    if stage_index < 0 or stage_index >= len(stages):
        raise ValueError(f"invalid_stage_index: {stage_index}")

    unlocked = list(run["unlocked_stages"])
    cleared = list(run["cleared_stages"])
    if stage_index not in unlocked:
        raise PermissionError(f"stage_locked: stage {stage_index} is not unlocked yet")

    stage = stages[stage_index]
    if item_id not in stage["item_ids"]:
        raise ValueError(f"item_not_in_stage: {item_id} not in stage {stage_index}")

    bank_item = bank_map.get(item_id)
    if not bank_item:
        raise ValueError(f"unknown_item_id: {item_id}")

    normalized_selected = selected_answer.strip().upper()[:1]
    correct_answer = bank_item["answer"].strip().upper()[:1]
    is_correct = normalized_selected == correct_answer

    prev_streak = int(run["current_streak"])
    new_streak = prev_streak + 1 if is_correct else 0
    new_max_streak = max(int(run["max_streak"]), new_streak)
    new_total_answered = int(run["total_answered"]) + 1
    new_total_correct = int(run["total_correct"]) + (1 if is_correct else 0)

    unlock_streak = int(stage["unlock_streak"])
    stage_cleared_now = False
    next_stage_unlocked: Optional[int] = None
    mastered_item_ids: list[str] = []
    new_current_stage = stage_index

    if is_correct and new_streak >= unlock_streak:
        if stage_index not in cleared:
            cleared.append(stage_index)
            stage_cleared_now = True
            mastered_item_ids = list(stage["item_ids"])
        if stage_index + 1 < len(stages):
            if (stage_index + 1) not in unlocked:
                unlocked.append(stage_index + 1)
                next_stage_unlocked = stage_index + 1
            new_current_stage = stage_index + 1
        # Reset streak for the next stage after clearing current stage
        new_streak = 0

    all_cleared = len(cleared) >= len(stages) and len(stages) > 0
    new_run_status = "completed" if all_cleared else "in_progress"

    return {
        "is_correct": is_correct,
        "correct_answer": correct_answer,
        "explanation": bank_item["explanation"],
        "streak_before": prev_streak,
        "streak_after": new_streak,
        "unlock_streak": unlock_streak,
        "max_streak": new_max_streak,
        "total_answered": new_total_answered,
        "total_correct": new_total_correct,
        "stage_index": stage_index,
        "stage_cleared": stage_cleared_now,
        "next_stage_unlocked": next_stage_unlocked,
        "new_current_stage": new_current_stage,
        "unlocked_stages": sorted(set(unlocked)),
        "cleared_stages": sorted(set(cleared)),
        "mastered_item_ids": mastered_item_ids,
        "run_status": new_run_status,
        "all_cleared": all_cleared,
    }
