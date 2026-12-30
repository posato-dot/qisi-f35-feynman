"""F35 Automated Evaluation Harness (Baseline, After, Ablations, Multi-Seed CI, P50/P95 Latency).

Usage:
  # 1) Verify your .env API key works (1 lightweight call):
  python prototype/backend/final_F35.py --check-api

  # 2) Quick dev-split check (6 items, 1 seed):
  python prototype/backend/final_F35.py --mode all --split dev --seeds 42 --workers 3

  # 3) Full official D5 evaluation on test split (24 items x 4 modes x 3 seeds + 5 latency runs):
  python prototype/backend/final_F35.py --mode all --split test --seeds 42,137,2026 --latency-runs 5 --workers 4

  # 4) Offline fallback smoke test (explicitly tagged fallback_smoke):
  python prototype/backend/final_F35.py --mode baseline --split test --seeds 42 --dry-run-fallback
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import math
import re
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from feynman_agent import (  # noqa: E402
    FeynmanAgent,
    build_opening_prompt,
    get_node,
    load_pack,
    rule_based_rubric,
    validate_rubric_report,
)
from llm_gateway import LLMGateway, extract_json_object  # noqa: E402

DATASET_PATH = BACKEND_DIR / "data" / "eval" / "f35_eval_dataset.json"
RESULTS_ROOT = BACKEND_DIR / "final_results" / "F35"

RUBRIC_DIMS = ("accuracy", "causality_and_boundary", "player_grounding", "clarity")
STOP_CHARS = set("的了是在和与及或把将被对从到给用为以也都很更最不没有一个这那如果因为所以但是而且可以需要应该如何什么为什么怎么吗呢吧啊，。！？；：、（）()《》“”\"' ")

# Student's t critical values (two-sided 95% CI) indexed by degrees of freedom (df = n - 1)
T_CRIT_95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262}


def _extract_semantic_ngrams(text: str) -> set[str]:
    """Extract Chinese character bigrams and ASCII alnum tokens for transparent flaw-overlap scoring."""
    cleaned = "".join(ch for ch in (text or "").lower() if ch not in STOP_CHARS)
    tokens: set[str] = set()
    for word in re.findall(r"[a-z0-9_+-]{2,}", (text or "").lower()):
        tokens.add(word)
    zh_chunks = re.findall(r"[\u4e00-\u9fff]+", cleaned)
    for chunk in zh_chunks:
        if len(chunk) == 1:
            tokens.add(chunk)
        else:
            for i in range(len(chunk) - 1):
                tokens.add(chunk[i : i + 2])
    return tokens


def evaluate_flaw_match(pred_flaw: str, gold_flaw: str, threshold: float = 0.14) -> Tuple[bool, float]:
    """Transparently check whether predicted top_flaw captures the core concepts in gold_flaw."""
    gold_grams = _extract_semantic_ngrams(gold_flaw)
    pred_grams = _extract_semantic_ngrams(pred_flaw)
    if not gold_grams:
        return (bool(pred_flaw.strip()), 1.0 if pred_flaw.strip() else 0.0)
    if not pred_grams:
        return (False, 0.0)
    overlap = len(gold_grams & pred_grams) / len(gold_grams)
    return (overlap >= threshold, round(overlap, 4))


def percentile(values: Sequence[float], p: float) -> float:
    """Linear-interpolated percentile (p in [0, 100])."""
    if not values:
        return 0.0
    xs = sorted(values)
    if len(xs) == 1:
        return xs[0]
    k = (len(xs) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return xs[int(k)]
    return xs[f] * (c - k) + xs[c] * (k - f)


def mean_std_ci95(values: Sequence[float]) -> Dict[str, Any]:
    """Compute mean, sample std, and 95% t-interval CI across seeds."""
    n = len(values)
    if n == 0:
        return {"n": 0, "mean": 0.0, "std": 0.0, "ci95_low": 0.0, "ci95_high": 0.0}
    avg = sum(values) / n
    if n == 1:
        return {"n": 1, "mean": round(avg, 4), "std": 0.0, "ci95_low": round(avg, 4), "ci95_high": round(avg, 4)}
    sd = statistics.stdev(values)
    t_val = T_CRIT_95.get(n - 1, 1.96)
    margin = t_val * (sd / math.sqrt(n))
    return {
        "n": n,
        "mean": round(avg, 4),
        "std": round(sd, 4),
        "ci95_low": round(avg - margin, 4),
        "ci95_high": round(avg + margin, 4),
    }


def pearson_r(xs: Sequence[float], ys: Sequence[float]) -> float:
    if len(xs) != len(ys) or len(xs) < 2:
        return 0.0
    mx = sum(xs) / len(xs)
    my = sum(ys) / len(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if dx < 1e-12 or dy < 1e-12:
        return 0.0
    return num / (dx * dy)


def _baseline_rule_fallback(node: Dict[str, Any], full_text: str) -> Dict[str, Any]:
    """Single-turn baseline rule fallback."""
    length = len(full_text.strip())
    base = 76 if length >= 50 else 66
    d_acc = min(25, max(10, round(base * 0.25)))
    d_cau = min(25, max(10, round(base * 0.25)))
    d_ply = min(25, max(10, round(base * 0.25)))
    d_cla = min(25, max(10, base - d_acc - d_cau - d_ply))
    total = d_acc + d_cau + d_ply + d_cla
    return {
        "accuracy": d_acc,
        "causality_and_boundary": d_cau,
        "player_grounding": d_ply,
        "clarity": d_cla,
        "total_score": total,
        "top_flaw": f"对「{node['title']}」的整体阐述可以更详细，建议补充具体游戏案例。",
        "evidence_quote": full_text[:60],
        "next_action": "继续完善表述细节并结合常见设计案例展开。",
    }


def run_single_item_baseline(
    gateway: LLMGateway, node: Dict[str, Any], item: Dict[str, Any], *, seed: int
) -> Dict[str, Any]:
    """Equal-information single-turn generic prompt critique (no 3-round probing state machine)."""
    full_text = item["full_explanation_for_baseline"]
    system_prompt = (
        "你是游戏策划助教。请阅读学习者对指定知识点的一段完整讲解，给出简明点评与 0-100 总分，"
        "并严格只输出一个 JSON 对象，包含字段：accuracy, causality_and_boundary, player_grounding, clarity"
        "（每项 0~25 整数）, total_score（四项之和）, top_flaw（最主要不足）, evidence_quote（引用原话）, next_action（改进建议）。"
    )
    user_prompt = (
        f"知识点：{node['title']}\n"
        f"标准定义：{node['definition']}\n"
        f"常见误区：{node['pitfalls']}\n\n"
        f"学习者讲解：\n{full_text}"
    )
    t0 = time.perf_counter()
    res = gateway.chat(
        [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
        temperature=0.2,
        max_tokens=2048,
        seed=seed,
        json_mode=True,
    )
    latency_s = time.perf_counter() - t0
    report = None
    rubric_valid = False
    fallback_used = False
    if res.ok and res.content:
        parsed = extract_json_object(res.content)
        ok, validated, _ = validate_rubric_report(parsed)
        if ok and validated:
            report = validated
            rubric_valid = True
    if report is None:
        report = _baseline_rule_fallback(node, full_text)
        fallback_used = True
    return {
        "report": report,
        "latency_s": round(latency_s, 4),
        "tokens": res.total_tokens,
        "fallback_used": fallback_used,
        "rubric_valid": rubric_valid,
        "model": res.model,
    }


def run_single_item_after(
    agent: FeynmanAgent, node: Dict[str, Any], item: Dict[str, Any], *, seed: int
) -> Dict[str, Any]:
    """Full 3-round FeynmanAgent state machine with progressive ZPD probes & 4-dim Rubric."""
    turns = item["student_explanation_turns"]
    opening = build_opening_prompt(node)
    history: List[Dict[str, Any]] = [{"role": "assistant", "content": opening, "round": 1}]
    total_latency_s = 0.0
    total_tokens = 0
    any_fallback = False
    final_report: Optional[Dict[str, Any]] = None
    rubric_valid = False

    for idx, user_msg in enumerate(turns[:3], start=1):
        t0 = time.perf_counter()
        out = agent.process_turn(node, history, idx, user_msg, seed=seed)
        total_latency_s += time.perf_counter() - t0
        meta = out.get("meta", {})
        total_tokens += int(meta.get("tokens", meta.get("total_tokens", 0)))
        if meta.get("fallback_used"):
            any_fallback = True
        history.append({"role": "user", "content": user_msg, "round": idx})
        history.append({"role": "assistant", "content": out["ai_reply"], "round": out["next_round"]})
        if idx == 3:
            final_report = out["report"]
            rubric_valid = not bool(meta.get("fallback_used"))

    if final_report is None:
        final_report = rule_based_rubric(node, turns)
        any_fallback = True

    return {
        "report": final_report,
        "latency_s": round(total_latency_s, 4),
        "tokens": total_tokens,
        "fallback_used": any_fallback,
        "rubric_valid": rubric_valid,
        "model": agent.gateway.model,
    }


def run_single_item_ablation_no_probes(
    agent: FeynmanAgent, node: Dict[str, Any], item: Dict[str, Any], *, seed: int
) -> Dict[str, Any]:
    """Ablation 1: Remove 3-round progressive probes; keep strict 4-dim Rubric + pitfalls."""
    full_text = item["full_explanation_for_baseline"]
    history = [{"role": "user", "content": full_text, "round": 3}]
    t0 = time.perf_counter()
    out = agent.process_turn(node, history[:-1], 3, full_text, seed=seed)
    latency_s = time.perf_counter() - t0
    meta = out.get("meta", {})
    return {
        "report": out["report"],
        "latency_s": round(latency_s, 4),
        "tokens": int(meta.get("tokens", meta.get("total_tokens", 0))),
        "fallback_used": bool(meta.get("fallback_used")),
        "rubric_valid": not bool(meta.get("fallback_used")),
        "model": agent.gateway.model,
    }


def run_single_item_ablation_no_rubric(
    agent: FeynmanAgent, node: Dict[str, Any], item: Dict[str, Any], *, seed: int
) -> Dict[str, Any]:
    """Ablation 2: Keep 3-round progressive probes, replace 4-dim Rubric with holistic 0-100 scoring."""
    turns = item["student_explanation_turns"]
    opening = build_opening_prompt(node)
    history: List[Dict[str, Any]] = [{"role": "assistant", "content": opening, "round": 1}]
    total_latency_s = 0.0
    total_tokens = 0
    any_fallback = False

    for idx in (1, 2):
        t0 = time.perf_counter()
        out = agent.process_turn(node, history, idx, turns[idx - 1], seed=seed)
        total_latency_s += time.perf_counter() - t0
        meta = out.get("meta", {})
        total_tokens += int(meta.get("tokens", meta.get("total_tokens", 0)))
        if meta.get("fallback_used"):
            any_fallback = True
        history.append({"role": "user", "content": turns[idx - 1], "round": idx})
        history.append({"role": "assistant", "content": out["ai_reply"], "round": out["next_round"]})

    history.append({"role": "user", "content": turns[2], "round": 3})
    transcript = "\n".join(f"[R{h['round']} {h['role']}] {h['content']}" for h in history)
    t0 = time.perf_counter()
    res = agent.gateway.chat(
        [
            {
                "role": "system",
                "content": (
                    "你是游戏策划评审员。请凭整体印象给这份 3 轮对话打一个 0-100 的综合总分，并均分拆成 "
                    "accuracy, causality_and_boundary, player_grounding, clarity（每项0-25且相加等于total_score），"
                    "只输出 JSON（含 top_flaw, evidence_quote, next_action）。"
                ),
            },
            {"role": "user", "content": f"知识点：{node['title']}\n对话：\n{transcript}"},
        ],
        temperature=0.2,
        max_tokens=2048,
        seed=seed,
        json_mode=True,
    )
    total_latency_s += time.perf_counter() - t0
    total_tokens += res.total_tokens

    report = None
    rubric_valid = False
    if res.ok and res.content:
        parsed = extract_json_object(res.content)
        ok, validated, _ = validate_rubric_report(parsed)
        if ok and validated:
            report = validated
            rubric_valid = True
    if report is None:
        report = _baseline_rule_fallback(node, item["full_explanation_for_baseline"])
        any_fallback = True

    return {
        "report": report,
        "latency_s": round(total_latency_s, 4),
        "tokens": total_tokens,
        "fallback_used": any_fallback,
        "rubric_valid": rubric_valid,
        "model": agent.gateway.model,
    }


def _eval_one_item(
    mode: str,
    pack: Dict[str, Any],
    item: Dict[str, Any],
    gateway: LLMGateway,
    seed: int,
) -> Dict[str, Any]:
    agent = FeynmanAgent(gateway=gateway)
    node = get_node(pack, item["node_id"])
    if mode == "baseline":
        out = run_single_item_baseline(gateway, node, item, seed=seed)
    elif mode == "after":
        out = run_single_item_after(agent, node, item, seed=seed)
    elif mode == "ablation_no_probes":
        out = run_single_item_ablation_no_probes(agent, node, item, seed=seed)
    elif mode == "ablation_no_rubric":
        out = run_single_item_ablation_no_rubric(agent, node, item, seed=seed)
    else:
        raise ValueError(f"Unknown mode: {mode}")

    report = out["report"]
    gold_scores = item["gold_scores"]
    gold_flaw = item["gold_flaw"]
    flaw_hit, flaw_overlap = evaluate_flaw_match(report["top_flaw"], gold_flaw)
    abs_err = abs(float(report["total_score"]) - float(gold_scores["total_score"]))
    dim_abs_err = {dim: abs(float(report[dim]) - float(gold_scores[dim])) for dim in RUBRIC_DIMS}
    return {
        "id": item["id"],
        "node_id": item["node_id"],
        "category": item["category"],
        "split": item["split"],
        "seed": seed,
        "gold_total_score": gold_scores["total_score"],
        "pred_total_score": report["total_score"],
        "abs_error": abs_err,
        "dim_abs_errors": dim_abs_err,
        "gold_flaw": gold_flaw,
        "pred_flaw": report["top_flaw"],
        "flaw_hit": flaw_hit,
        "flaw_overlap": flaw_overlap,
        "latency_s": out["latency_s"],
        "tokens": out["tokens"],
        "fallback_used": out["fallback_used"],
        "rubric_valid": out["rubric_valid"],
        "model": out["model"],
    }


def evaluate_mode_once(
    mode: str,
    pack: Dict[str, Any],
    items: List[Dict[str, Any]],
    gateway: LLMGateway,
    *,
    seed: int,
    workers: int = 1,
    verbose: bool = False,
) -> Dict[str, Any]:
    """Run one seed of a given evaluation mode over the selected split items."""
    total = len(items)
    records_by_idx: Dict[int, Dict[str, Any]] = {}

    if workers <= 1:
        for i, item in enumerate(items, start=1):
            rec = _eval_one_item(mode, pack, item, gateway, seed)
            records_by_idx[i - 1] = rec
            if verbose:
                print(
                    f"  [{mode} seed={seed}] {i}/{total} {rec['id']} | "
                    f"score={rec['pred_total_score']} (gold={rec['gold_total_score']}) | "
                    f"flaw_hit={rec['flaw_hit']} | fb={rec['fallback_used']} | {rec['latency_s']:.2f}s",
                    flush=True,
                )
    else:
        done = 0
        with ThreadPoolExecutor(max_workers=workers) as ex:
            future_map = {
                ex.submit(_eval_one_item, mode, pack, item, gateway, seed): idx
                for idx, item in enumerate(items)
            }
            for fut in as_completed(future_map):
                idx = future_map[fut]
                rec = fut.result()
                records_by_idx[idx] = rec
                done += 1
                if verbose:
                    print(
                        f"  [{mode} seed={seed}] {done}/{total} {rec['id']} | "
                        f"score={rec['pred_total_score']} (gold={rec['gold_total_score']}) | "
                        f"flaw_hit={rec['flaw_hit']} | fb={rec['fallback_used']} | {rec['latency_s']:.2f}s",
                        flush=True,
                    )

    records = [records_by_idx[i] for i in range(total)]
    return summarize_seed_records(mode, seed, records)


def summarize_seed_records(mode: str, seed: int, records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute overall and cloud-only (fallback_used==False) metrics for a single seed."""
    def _agg(sub: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not sub:
            return {
                "count": 0,
                "flaw_detection_rate": None,
                "score_mae": None,
                "dim_mae": {},
                "score_pearson_r": None,
                "latency_p50_s": None,
                "latency_p95_s": None,
                "avg_tokens": None,
            }
        flaw_rate = sum(1 for r in sub if r["flaw_hit"]) / len(sub)
        mae = sum(r["abs_error"] for r in sub) / len(sub)
        dim_mae = {
            d: round(sum(r["dim_abs_errors"][d] for r in sub) / len(sub), 3) for d in RUBRIC_DIMS
        }
        corr = pearson_r(
            [float(r["gold_total_score"]) for r in sub],
            [float(r["pred_total_score"]) for r in sub],
        )
        latencies = [float(r["latency_s"]) for r in sub]
        avg_tok = sum(int(r["tokens"]) for r in sub) / len(sub)
        return {
            "count": len(sub),
            "flaw_detection_rate": round(flaw_rate, 4),
            "score_mae": round(mae, 3),
            "dim_mae": dim_mae,
            "score_pearson_r": round(corr, 4),
            "latency_p50_s": round(percentile(latencies, 50), 4),
            "latency_p95_s": round(percentile(latencies, 95), 4),
            "avg_tokens": round(avg_tok, 2),
        }

    cloud_only = [r for r in records if not r["fallback_used"]]
    fallback_rate = sum(1 for r in records if r["fallback_used"]) / len(records) if records else 0.0
    return {
        "mode": mode,
        "seed": seed,
        "total_items": len(records),
        "fallback_count": len(records) - len(cloud_only),
        "fallback_rate": round(fallback_rate, 4),
        "overall": _agg(records),
        "cloud_only_isolated": _agg(cloud_only),
        "records": records,
    }


def aggregate_multi_seed(mode: str, split: str, seed_runs: List[Dict[str, Any]], *, is_dry_run_fallback: bool) -> Dict[str, Any]:
    """Aggregate multi-seed statistics with 95% confidence intervals."""
    flaw_rates = [s["overall"]["flaw_detection_rate"] for s in seed_runs if s["overall"]["flaw_detection_rate"] is not None]
    maes = [s["overall"]["score_mae"] for s in seed_runs if s["overall"]["score_mae"] is not None]
    corrs = [s["overall"]["score_pearson_r"] for s in seed_runs if s["overall"]["score_pearson_r"] is not None]
    fallbacks = [s["fallback_rate"] for s in seed_runs]
    all_latencies = [r["latency_s"] for s in seed_runs for r in s["records"]]
    all_tokens = [r["tokens"] for s in seed_runs for r in s["records"]]

    return {
        "mode": mode,
        "split": split,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "is_cloud_llm_run": not is_dry_run_fallback and all(fb < 1.0 for fb in fallbacks),
        "is_dry_run_fallback": is_dry_run_fallback,
        "seeds": [s["seed"] for s in seed_runs],
        "flaw_detection_rate_ci95": mean_std_ci95(flaw_rates),
        "score_mae_ci95": mean_std_ci95(maes),
        "score_pearson_r_ci95": mean_std_ci95(corrs),
        "fallback_rate_mean": round(sum(fallbacks) / len(fallbacks), 4) if fallbacks else 0.0,
        "latency_p50_s": round(percentile(all_latencies, 50), 4),
        "latency_p95_s": round(percentile(all_latencies, 95), 4),
        "avg_tokens_per_item": round(sum(all_tokens) / len(all_tokens), 2) if all_tokens else 0.0,
        "per_seed": [{k: v for k, v in s.items() if k != "records"} for s in seed_runs],
    }


def find_degraded_cases(
    baseline_records: List[Dict[str, Any]], after_records: List[Dict[str, Any]], top_k: int = 5
) -> List[Dict[str, Any]]:
    """Identify cases where 'after' performed worse than 'baseline' (higher MAE or missed flaw)."""
    base_by_id = {r["id"]: r for r in baseline_records}
    degraded: List[Dict[str, Any]] = []
    for rec in after_records:
        b = base_by_id.get(rec["id"])
        if not b:
            continue
        err_delta = rec["abs_error"] - b["abs_error"]
        flaw_regressed = b["flaw_hit"] and not rec["flaw_hit"]
        if err_delta > 0 or flaw_regressed:
            degraded.append(
                {
                    "id": rec["id"],
                    "node_id": rec["node_id"],
                    "category": rec["category"],
                    "gold_total_score": rec["gold_total_score"],
                    "baseline_score": b["pred_total_score"],
                    "after_score": rec["pred_total_score"],
                    "error_delta": round(err_delta, 2),
                    "baseline_flaw_hit": b["flaw_hit"],
                    "after_flaw_hit": rec["flaw_hit"],
                    "gold_flaw": rec["gold_flaw"],
                    "baseline_flaw": b["pred_flaw"],
                    "after_flaw": rec["pred_flaw"],
                }
            )
    degraded.sort(key=lambda x: (not (x["baseline_flaw_hit"] and not x["after_flaw_hit"]), -x["error_delta"]))
    return degraded[:top_k]


def load_eval_items(split: str, dataset_path: Path = DATASET_PATH) -> List[Dict[str, Any]]:
    data = json.loads(dataset_path.read_text(encoding="utf-8"))
    items = data["items"]
    if split == "all":
        return items
    return [it for it in items if it["split"] == split]


def main() -> None:
    parser = argparse.ArgumentParser(description="F35 automated evaluation harness")
    parser.add_argument("--check-api", action="store_true", help="Send 1 quick ping to verify .env LLM credentials")
    parser.add_argument(
        "--mode",
        choices=["baseline", "after", "ablation_no_probes", "ablation_no_rubric", "all"],
        default="baseline",
    )
    parser.add_argument("--split", choices=["test", "dev", "all"], default="test")
    parser.add_argument("--seeds", default="42", help="Comma-separated integer seeds, e.g. 42,137,2026")
    parser.add_argument("--latency-runs", type=int, default=1, help="Extra timing runs on first item for P50/P95 check")
    parser.add_argument("--workers", type=int, default=4, help="Concurrent worker threads (default 4)")
    parser.add_argument(
        "--dry-run-fallback",
        action="store_true",
        help="Run explicitly in offline fallback smoke-test mode without calling cloud LLM",
    )
    parser.add_argument("--out-dir", type=Path, default=RESULTS_ROOT)
    args = parser.parse_args()

    gateway = LLMGateway(api_key="" if args.dry_run_fallback else None)

    if args.check_api:
        if not gateway.is_configured:
            print("API_CHECK_FAILED: LLM_API_KEY not found in environment or prototype/backend/.env", file=sys.stderr)
            raise SystemExit(2)
        print(f"Testing LLM endpoint: {gateway.base_url} | model={gateway.model} ...", flush=True)
        res = gateway.chat([{"role": "user", "content": "Reply with exactly: OK"}], temperature=0.0, max_tokens=16)
        if res.ok:
            print(f"API_CHECK_OK | reply={res.content.strip()!r} | latency={res.latency_ms}ms | tokens={res.total_tokens}")
            return
        print(f"API_CHECK_FAILED | error={res.error}", file=sys.stderr)
        raise SystemExit(1)

    if not args.dry_run_fallback and not gateway.is_configured:
        print(
            "ERROR: LLM_API_KEY not configured in environment or prototype/backend/.env.\n"
            "Copy prototype/backend/.env.example to prototype/backend/.env and fill in your credentials.",
            file=sys.stderr,
        )
        raise SystemExit(2)

    seeds = [int(s.strip()) for s in args.seeds.split(",") if s.strip()]
    pack = load_pack("game_design_v1")
    items = load_eval_items(args.split)

    modes = ["baseline", "after", "ablation_no_probes", "ablation_no_rubric"] if args.mode == "all" else [args.mode]
    summaries: Dict[str, Any] = {}
    first_seed_records: Dict[str, List[Dict[str, Any]]] = {}

    for m in modes:
        print(f"\n=== Running mode={m} | split={args.split} ({len(items)} items) | seeds={seeds} | workers={args.workers} ===", flush=True)
        seed_runs = [
            evaluate_mode_once(m, pack, items, gateway, seed=s, workers=args.workers, verbose=True)
            for s in seeds
        ]
        agg = aggregate_multi_seed(m, args.split, seed_runs, is_dry_run_fallback=args.dry_run_fallback)

        if args.latency_runs > 1 and items:
            probe_latencies: List[float] = []
            for r_i in range(args.latency_runs):
                one = evaluate_mode_once(m, pack, [items[0]], gateway, seed=seeds[0] + r_i, workers=1, verbose=False)
                probe_latencies.append(one["records"][0]["latency_s"])
            agg["dedicated_latency_benchmark"] = {
                "runs": args.latency_runs,
                "item_id": items[0]["id"],
                "p50_s": round(percentile(probe_latencies, 50), 4),
                "p95_s": round(percentile(probe_latencies, 95), 4),
                "raw_s": probe_latencies,
            }

        mode_dir = args.out_dir / m
        mode_dir.mkdir(parents=True, exist_ok=True)
        prefix = "smoke_fallback_" if args.dry_run_fallback else ""
        (mode_dir / f"{prefix}metrics.json").write_text(
            json.dumps(agg, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        for s_run in seed_runs:
            (mode_dir / f"{prefix}raw_seed{s_run['seed']}.json").write_text(
                json.dumps(s_run, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        summaries[m] = agg
        first_seed_records[m] = seed_runs[0]["records"]
        print(
            f"[SUMMARY {m}] flaw_rate={agg['flaw_detection_rate_ci95']['mean']:.4f} "
            f"(CI95: {agg['flaw_detection_rate_ci95']['ci95_low']:.4f}..{agg['flaw_detection_rate_ci95']['ci95_high']:.4f}) | "
            f"MAE={agg['score_mae_ci95']['mean']:.3f} | r={agg['score_pearson_r_ci95']['mean']:.4f} | "
            f"P50={agg['latency_p50_s']:.2f}s P95={agg['latency_p95_s']:.2f}s | "
            f"tokens={agg['avg_tokens_per_item']:.1f} | fallback={agg['fallback_rate_mean']:.2%}",
            flush=True,
        )

    if "baseline" in first_seed_records and "after" in first_seed_records:
        degraded = find_degraded_cases(first_seed_records["baseline"], first_seed_records["after"], top_k=5)
        prefix = "smoke_fallback_" if args.dry_run_fallback else ""
        comp_path = args.out_dir / f"{prefix}comparison_summary.json"
        comp_path.write_text(
            json.dumps(
                {
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "split": args.split,
                    "is_dry_run_fallback": args.dry_run_fallback,
                    "summaries": summaries,
                    "degraded_cases_top5": degraded,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print(f"\nCOMPARISON_SAVED: {comp_path} (degraded_cases={len(degraded)})", flush=True)


if __name__ == "__main__":
    main()
