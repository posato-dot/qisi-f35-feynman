"""F35 FeynmanStudent 3-round state machine, 4-dimension Rubric validator, rule fallback, and streak/badge engine."""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from llm_gateway import LLMCallResult, LLMGateway, extract_json_object

PACKS_DIR = Path(__file__).resolve().parent / "data" / "packs"
PACK_FILE_MAP = {
    "game_design_v1": PACKS_DIR / "game_design_pack.json",
}

STAGE_TAGS = {
    1: "R1_补前提",
    2: "R2_问边界与反例",
    3: "R3_通俗类比检验",
    4: "DONE_四维评分完成",
}

RUBRIC_DIM_KEYS = ("accuracy", "causality_and_boundary", "player_grounding", "clarity")
RUBRIC_TEXT_KEYS = ("top_flaw", "evidence_quote", "next_action")


def load_pack(pack_id: str = "game_design_v1") -> Dict[str, Any]:
    path = PACK_FILE_MAP.get(pack_id)
    if path is None or not path.exists():
        raise FileNotFoundError(f"Unknown or missing pack_id: {pack_id}")
    return json.loads(path.read_text(encoding="utf-8"))


def get_node(pack: Dict[str, Any], node_id: str) -> Dict[str, Any]:
    for node in pack["nodes"]:
        if node["node_id"] == node_id:
            return node
    raise KeyError(f"Node not found: {node_id}")


def list_sources(pack_id: str = "game_design_v1", module: Optional[str] = None) -> Dict[str, Any]:
    pack = load_pack(pack_id)
    sources = pack.get("sources", [])
    if module:
        mod = module.strip().upper()
        sources = [s for s in sources if mod in [m.upper() for m in s.get("modules", [])]]
    return {"total": len(sources), "sources": sources}


def get_related_sources(pack: Dict[str, Any], node: Dict[str, Any]) -> List[Dict[str, Any]]:
    wanted = set(node.get("source_ids", []))
    return [s for s in pack.get("sources", []) if s["id"] in wanted]


def validate_rubric_report(candidate: Any) -> Tuple[bool, Optional[Dict[str, Any]], str]:
    """Validate strict 4-dimension Rubric JSON contract."""
    if not isinstance(candidate, dict):
        return False, None, "Report is not a JSON object"
    cleaned: Dict[str, Any] = {}
    dim_sum = 0
    for key in RUBRIC_DIM_KEYS:
        val = candidate.get(key)
        if not isinstance(val, (int, float)) or isinstance(val, bool):
            return False, None, f"Invalid score type for {key}"
        iv = int(round(val))
        if iv < 0 or iv > 25:
            return False, None, f"Score out of range [0,25] for {key}: {iv}"
        cleaned[key] = iv
        dim_sum += iv

    cleaned["total_score"] = dim_sum
    for key in RUBRIC_TEXT_KEYS:
        val = candidate.get(key)
        if not isinstance(val, str) or not val.strip():
            return False, None, f"Missing or empty text field: {key}"
        cleaned[key] = val.strip()

    return True, cleaned, ""


def _pick_evidence_quote(user_messages: List[str]) -> str:
    joined = " ".join(m.strip() for m in user_messages if m.strip())
    if not joined:
        return "用户原话：（空作答）"
    sentences = [s.strip() for s in re.split(r"[。！？\n]+", joined) if s.strip()]
    snippet = sentences[0] if sentences else joined
    if len(snippet) > 48:
        snippet = snippet[:48] + "..."
    return f"用户原话：「{snippet}」"


def rule_based_rubric(node: Dict[str, Any], user_messages: List[str]) -> Dict[str, Any]:
    """Deterministic local rule-based fallback rubric scorer."""
    full_text = " ".join(m.strip() for m in user_messages if m.strip())
    lower_text = full_text.lower()
    keywords = node.get("keywords", [])
    matched_kw = [kw for kw in keywords if kw.lower() in lower_text]
    kw_ratio = len(matched_kw) / max(len(keywords), 1)

    boundary_cues = ("前提", "边界", "如果", "否则", "但是", "反例", "副作用", "风险", "通胀", "流失", "保底", "上限", "异常")
    grounding_cues = ("玩家", "体验", "留存", "机制", "指标", "关卡", "数值", "反馈", "副本", "抽卡", "按钮", "新手")
    analogy_cues = ("就像", "比如", "比作", "相当于", "好比", "举个例子", "类比", "日常")

    b_hits = sum(1 for c in boundary_cues if c in full_text)
    g_hits = sum(1 for c in grounding_cues if c in full_text)
    a_hits = sum(1 for c in analogy_cues if c in full_text)
    char_len = len(full_text)

    accuracy = min(25, max(5, int(round(7 + 16 * kw_ratio + (2 if char_len >= 80 else 0)))))
    causality = min(25, max(4, 6 + b_hits * 4))
    grounding = min(25, max(5, 7 + g_hits * 3))
    clarity = min(25, max(6, 9 + a_hits * 4 + (4 if 40 <= char_len <= 450 else 1)))

    # Penalize very short answers
    if char_len < 25:
        accuracy = min(accuracy, 8)
        causality = min(causality, 6)
        grounding = min(grounding, 7)
        clarity = min(clarity, 9)

    total = accuracy + causality + grounding + clarity
    missing_kw = [kw for kw in keywords if kw.lower() not in lower_text][:3]
    if missing_kw:
        top_flaw = f"未充分展开关键要点（如：{'、'.join(missing_kw)}），且对典型误区「{node['pitfalls'][:36]}」缺少边界说明。"
    else:
        top_flaw = f"已覆盖核心概念，但可进一步结合极端场景验证边界条件：{node['pitfalls'][:40]}。"

    next_action = f"建议围绕「{node['title']}」补充 1 个具体反例或极端玩家场景，并用日常类比复述核心因果。"
    return {
        "accuracy": accuracy,
        "causality_and_boundary": causality,
        "player_grounding": grounding,
        "clarity": clarity,
        "total_score": total,
        "top_flaw": top_flaw,
        "evidence_quote": _pick_evidence_quote(user_messages),
        "next_action": next_action,
    }


def rule_based_probe_reply(node: Dict[str, Any], next_round: int, last_user_msg: str) -> str:
    """Deterministic fallback reply for FeynmanStudent rounds 1 -> 2 and 2 -> 3."""
    snippet = last_user_msg.strip().replace("\n", " ")[:24]
    if next_round == 2:
        probe = node["probes"][1]
        return f"我听懂了你提到的「{snippet}」这部分。不过我有点好奇：{probe}"
    probe = node["probes"][2]
    return f"这个边界解释挺清楚的！最后我想确认自己真懂了：{probe}"


def build_opening_prompt(node: Dict[str, Any]) -> str:
    return (
        f"嗨！我是刚入行的策划新人。今天想请你用费曼学习法给我讲讲「{node['title']}」——"
        f"请先用你自己的话介绍它的核心原理，顺便帮我解答一个疑惑：{node['probes'][0]}"
    )


def update_user_streak(
    last_checkin_date: Optional[str],
    current_streak: int,
    daily_completed_count: int,
    today_date: Optional[str] = None,
) -> Tuple[int, str, int]:
    """Unit-testable daily streak updater supporting explicit date injection (inspired by NirajDN/Duolingo-Clone)."""
    today = date.fromisoformat(today_date) if today_date else date.today()
    today_str = today.isoformat()

    if not last_checkin_date:
        return 1, today_str, 1

    last_d = date.fromisoformat(last_checkin_date)
    delta = (today - last_d).days
    if delta <= 0:
        # Same day (or clock skew): keep streak, increment daily count
        return max(1, current_streak), today_str, daily_completed_count + 1
    if delta == 1:
        return max(1, current_streak) + 1, today_str, 1
    # Missed 1+ days: reset streak to 1
    return 1, today_str, 1


def score_to_stars(total_score: int) -> int:
    if total_score >= 85:
        return 3
    if total_score >= 70:
        return 2
    if total_score >= 60:
        return 1
    return 0


def evaluate_badges(
    pack: Dict[str, Any],
    completed_nodes: List[str],
    node_stars: Dict[str, int],
    streak_days: int,
    latest_score: int,
    existing_badges: List[str],
) -> List[str]:
    """Return newly unlocked badge IDs based on pack badge definitions."""
    completed_set = set(completed_nodes)
    existing_set = set(existing_badges)
    newly: List[str] = []

    chapter_nodes = {ch["chapter_id"]: set(ch["node_ids"]) for ch in pack["chapters"]}
    module_nodes: Dict[str, set] = {}
    for n in pack["nodes"]:
        prefix = n["node_id"].split("-")[0]
        module_nodes.setdefault(prefix, set()).add(n["node_id"])

    for badge in pack.get("badges", []):
        bid = badge["badge_id"]
        if bid in existing_set:
            continue
        cond = badge.get("condition", {})
        ctype = cond.get("type")
        unlocked = False
        if ctype == "min_completed_with_score":
            unlocked = len(completed_set) >= int(cond.get("count", 1)) and latest_score >= int(cond.get("score", 60))
        elif ctype == "single_score":
            unlocked = latest_score >= int(cond.get("score", 80))
        elif ctype == "module_completed":
            mod = cond.get("module", "")
            req = module_nodes.get(mod, set())
            unlocked = bool(req) and req.issubset(completed_set)
        elif ctype == "chapter_completed":
            cid = cond.get("chapter_id", "")
            req = chapter_nodes.get(cid, set())
            unlocked = bool(req) and req.issubset(completed_set)
        elif ctype == "streak_days":
            unlocked = streak_days >= int(cond.get("days", 3))
        if unlocked:
            newly.append(bid)

    return newly


class FeynmanAgent:
    """3-round FeynmanStudent state machine and structured 4-dimension scorer."""

    def __init__(self, gateway: Optional[LLMGateway] = None) -> None:
        self.gateway = gateway or LLMGateway()

    def _build_followup_messages(
        self, node: Dict[str, Any], history: List[Dict[str, Any]], next_round: int
    ) -> List[Dict[str, str]]:
        stage_instruction = (
            f"当前进入第 2 轮（问边界/反例）：先用 1 句话复述你听懂的部分，然后结合锚点「{node['probes'][1]}」，"
            "提出一个极端场景或反例考验用户是否考虑了副作用或例外情况。严禁直接给出标准答案，总字数严格控制在 120 字以内。"
            if next_round == 2
            else f"当前进入第 3 轮（通俗类比检验）：先简短肯定用户的边界分析，然后结合锚点「{node['probes'][2]}」，"
            "请用户抛开专业黑话，用日常生活里的类比再讲一遍。严禁直接给出答案，总字数严格控制在 120 字以内。"
        )
        system_prompt = (
            "你是一名刚入行、好奇心强但容易抓不住重点的游戏策划初学者（FeynmanStudent）。"
            f"用户正在用费曼学习法给你讲解知识点「{node['title']}」。\n"
            f"知识点核心定义（仅作内部锚点，不可直接背给用户）：{node['definition']}\n"
            f"{stage_instruction}"
        )
        msgs = [{"role": "system", "content": system_prompt}]
        for item in history:
            role = "assistant" if item["role"] == "assistant" else "user"
            msgs.append({"role": role, "content": item["content"]})
        return msgs

    def _build_rubric_messages(
        self, node: Dict[str, Any], history: List[Dict[str, Any]]
    ) -> List[Dict[str, str]]:
        transcript_lines = []
        for h in history:
            who = "学习者" if h["role"] == "user" else "FeynmanStudent"
            transcript_lines.append(f"[R{h.get('round', 0)} {who}] {h['content']}")
        transcript = "\n".join(transcript_lines)
        system_prompt = (
            "你是严谨且评分尺度校准的游戏策划教学评审员。请严格根据以下四维 Rubric 对学习者的费曼讲解对话打分，"
            "并且只输出合法的 JSON 对象（不要输出 Markdown 或任何多余解释）。\n"
            "四维评分标准（每项 0~25 整数，总分 total_score 为四项之和）：\n"
            "1. accuracy: 核心概念、机制与因果关系是否准确无硬伤\n"
            "2. causality_and_boundary: 是否说清前提条件、副作用与极端/反例情况\n"
            "3. player_grounding: 是否落到具体游戏机制、指标或玩家体验，而非空洞背名词\n"
            "4. clarity: 初学者能否听懂，类比是否恰当、有无堆砌黑话\n"
            "单维分档锚点（0~25 分）：\n"
            "- 20~25 分（优秀）：核心准确、有具体机制/玩家案例或恰当类比，仅缺次要边界细节（总分约 80~95）；\n"
            "- 15~19 分（良好/边界）：主干概念正确，但缺少关键边界条件、反例或落地案例（总分约 60~79）；\n"
            "- 8~14 分（薄弱/含误区）：仅罗列术语、逻辑跳跃或包含典型设计误区（总分约 35~55）；\n"
            "- 0~7 分（严重错误/空泛）：完全跑题、概念颠倒或落入严重陷阱。\n"
            "评审原则：综合学习者在全部轮次中对目标知识点的实际理解程度打分，不要因口语化表达或局部措辞未逐字对应追问而过度扣分，同时精准指出最核心的 1 个知识漏洞（top_flaw）。\n"
            "必填字段：accuracy, causality_and_boundary, player_grounding, clarity, total_score, "
            "top_flaw（最该补的 1 个核心漏洞）, evidence_quote（直接引用学习者原话）, next_action（1 句可执行改进建议）。"
        )
        user_prompt = (
            f"知识点：{node['title']}\n"
            f"标准定义：{node['definition']}\n"
            f"典型误区：{node['pitfalls']}\n\n"
            f"完整对话记录：\n{transcript}"
        )
        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

    def process_turn(
        self,
        node: Dict[str, Any],
        history: List[Dict[str, Any]],
        current_round: int,
        user_message: str,
        *,
        seed: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Advance state machine by 1 user turn. Returns reply, next_round, status, optional report, and meta."""
        user_msgs = [h["content"] for h in history if h["role"] == "user"] + [user_message]

        if current_round in (1, 2):
            next_round = current_round + 1
            msgs = self._build_followup_messages(
                node,
                history + [{"role": "user", "content": user_message, "round": current_round}],
                next_round,
            )
            res: LLMCallResult = self.gateway.chat(msgs, temperature=0.4, max_tokens=2048, seed=seed)
            if res.ok and res.content:
                reply = res.content
                fallback_used = False
            else:
                reply = rule_based_probe_reply(node, next_round, user_message)
                fallback_used = True
            meta = res.to_meta()
            meta["fallback_used"] = fallback_used
            return {
                "next_round": next_round,
                "status": "active",
                "stage_tag": STAGE_TAGS[next_round],
                "ai_reply": reply,
                "report": None,
                "meta": meta,
            }

        # Round 3 -> evaluate with strict 4-dim Rubric JSON (up to 2 JSON repair retries)
        full_history = history + [{"role": "user", "content": user_message, "round": 3}]
        rubric_msgs = self._build_rubric_messages(node, full_history)
        report: Optional[Dict[str, Any]] = None
        fallback_used = False
        total_latency = 0
        total_tokens = 0
        prompt_tokens = 0
        completion_tokens = 0
        retries = 0
        model_name = self.gateway.model

        if self.gateway.is_configured:
            for attempt in range(2):
                res = self.gateway.chat(
                    rubric_msgs, temperature=0.1, max_tokens=2048, seed=seed, json_mode=True
                )
                total_latency += res.latency_ms
                total_tokens += res.total_tokens
                prompt_tokens += res.prompt_tokens
                completion_tokens += res.completion_tokens
                retries = attempt + res.retries
                model_name = res.model
                if res.ok:
                    parsed = extract_json_object(res.content)
                    ok, validated, _ = validate_rubric_report(parsed)
                    if ok and validated is not None:
                        report = validated
                        break

        if report is None:
            report = rule_based_rubric(node, user_msgs)
            fallback_used = True

        reply = (
            f"感谢你的三轮讲解！我整理了一份四维费曼反馈报告（总分 {report['total_score']}/100）："
            f"最值得补强的一点是——{report['top_flaw']}"
        )
        return {
            "next_round": 4,
            "status": "completed",
            "stage_tag": STAGE_TAGS[4],
            "ai_reply": reply,
            "report": report,
            "meta": {
                "latency_ms": total_latency,
                "tokens": total_tokens,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "retries": retries,
                "fallback_used": fallback_used,
                "model": model_name,
            },
        }
