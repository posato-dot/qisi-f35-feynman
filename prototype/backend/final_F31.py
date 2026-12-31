"""F31 Quiz Rush automated controlled experiment, ablation, latency benchmark, and chart generator.

Usage:
    python prototype/backend/final_F31.py
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import random
import statistics
import sys
import tempfile
import time
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
import main as main_mod  # noqa: E402
import storage  # noqa: E402
from wrong_rush import build_quiz_rush_stages, compute_risk_score, get_bank_map, load_wrong_bank  # noqa: E402

RESULTS_DIR = BACKEND_DIR / "final_results" / "F31"


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = (len(ordered) - 1) * p
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return float(ordered[int(k)])
    return float(ordered[f] + (ordered[c] - ordered[f]) * (k - f))


def ci95_half_width(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    sd = statistics.stdev(values)
    return 1.96 * sd / math.sqrt(len(values))


def simulate_mode_for_seed(
    bank_items: list[dict[str, Any]],
    *,
    mode: str,
    seed: int,
    num_learners: int = 30,
) -> dict[str, Any]:
    """Single-pass apples-to-apples simulation across 30 learners x 30 wrong items.

    Modes:
      - baseline: insertion order (sort_by_risk=False), 1-hit mastery (streak_target=1)
      - f31_full: risk-weighted staging (sort_by_risk=True), 3-streak rush gate (streak_target=3)
      - ablation_no_streak: risk-weighted staging (sort_by_risk=True), 1-hit mastery (streak_target=1)
      - ablation_no_risk_sort: insertion order (sort_by_risk=False), 3-streak rush gate (streak_target=3)
    """
    rng = random.Random(seed)
    bank_map = {it["item_id"]: it for it in bank_items}

    sort_by_risk = mode in {"f31_full", "ablation_no_streak"}
    streak_target = 3 if mode in {"f31_full", "ablation_no_risk_sort"} else 1

    # Ground-truth Top-6 highest-risk stubborn items across the 30-item bank
    scored = sorted(bank_items, key=lambda x: (-compute_risk_score(x), -x["wrong_count"], x["item_id"]))
    top_risk_ids = {x["item_id"] for x in scored[:6]}

    stages = build_quiz_rush_stages(
        bank_items,
        bank_map,
        stage_size=3,
        streak_target=streak_target,
        sort_by_risk=sort_by_risk,
    )
    first_two_stage_ids = set(stages[0]["item_ids"]) | set(stages[1]["item_ids"])
    high_risk_coverage = len(first_two_stage_ids & top_risk_ids) / len(top_risk_ids)

    total_unmastered_items = 0
    false_mastery_count = 0
    true_mastery_total = 0
    true_mastery_cleared = 0
    total_attempts_all = 0
    failure_cases: list[dict[str, Any]] = []

    for learner_idx in range(num_learners):
        ability = 0.25 + (0.60 * learner_idx / max(1, num_learners - 1))
        true_state: dict[str, bool] = {}
        for it in bank_items:
            p_true = max(0.10, min(0.85, ability - 0.08 * (it["difficulty"] - 1) - 0.03 * (it["wrong_count"] - 1)))
            true_state[it["item_id"]] = rng.random() < p_true

        learner_attempts = 0
        for st in stages:
            items_in_stage = st["item_ids"]
            if streak_target == 1:
                for iid in items_in_stage:
                    is_truly_mastered = true_state[iid]
                    p_correct = 0.92 if is_truly_mastered else 0.35
                    learner_attempts += 1
                    got_right = rng.random() < p_correct
                    if is_truly_mastered:
                        true_mastery_total += 1
                        if got_right:
                            true_mastery_cleared += 1
                    else:
                        total_unmastered_items += 1
                        if got_right:
                            false_mastery_count += 1
            else:
                # Single-pass 3-streak rush: must answer all 3 items in stage consecutively without miss
                streak = 0
                cleared = False
                failed_on_item = None
                for iid in items_in_stage:
                    learner_attempts += 1
                    is_truly_mastered = true_state[iid]
                    p_correct = 0.92 if is_truly_mastered else 0.35
                    if rng.random() < p_correct:
                        streak += 1
                        if streak >= st["unlock_streak"]:
                            cleared = True
                            break
                    else:
                        failed_on_item = iid
                        break

                truly_mastered_in_stage = sum(1 for x in items_in_stage if true_state[x])
                for iid in items_in_stage:
                    is_truly_mastered = true_state[iid]
                    if is_truly_mastered:
                        true_mastery_total += 1
                        if cleared:
                            true_mastery_cleared += 1
                    else:
                        total_unmastered_items += 1
                        if cleared:
                            false_mastery_count += 1

                # Record genuine trade-off / degradation cases: learner truly mastered 2/3 items
                # in the stage, yet failed the stage on 1 unmastered item (delaying writeback of the 2 mastered items)
                if not cleared and truly_mastered_in_stage >= 2 and len(failure_cases) < 5:
                    failure_cases.append(
                        {
                            "learner_idx": learner_idx,
                            "ability": round(ability, 2),
                            "stage_index": st["stage_index"],
                            "stage_title": st["title"],
                            "failed_on_item": failed_on_item,
                            "truly_mastered_in_stage": truly_mastered_in_stage,
                            "reason": "本关已有 2 道真掌握错题，但因第 3 题未掌握导致 3 连击中断，该关全部 3 题延迟回写（严格门槛对真掌握题的连带拦截代价）",
                        }
                    )
        total_attempts_all += learner_attempts

    false_mastery_rate = false_mastery_count / max(1, total_unmastered_items)
    true_mastery_pass_rate = true_mastery_cleared / max(1, true_mastery_total)
    avg_attempts_per_learner = total_attempts_all / num_learners

    return {
        "mode": mode,
        "seed": seed,
        "num_learners": num_learners,
        "false_mastery_rate": round(false_mastery_rate, 4),
        "false_mastery_prevention_rate": round(1.0 - false_mastery_rate, 4),
        "high_risk_stage_coverage": round(high_risk_coverage, 4),
        "true_mastery_pass_rate": round(true_mastery_pass_rate, 4),
        "avg_attempts_per_learner": round(avg_attempts_per_learner, 2),
        "sample_failure_cases": failure_cases[:3],
    }


def run_api_benchmark(latency_runs: int = 5, replay_count: int = 50) -> dict[str, Any]:
    """Measure real SQLite + FastAPI latency (5 runs) and 50-request idempotent writeback reconciliation."""
    tmp = tempfile.TemporaryDirectory()
    orig_db = storage.DEFAULT_DB_PATH
    try:
        db_path = Path(tmp.name) / "bench_f31.db"
        storage.DEFAULT_DB_PATH = db_path
        storage.init_baseline_db(db_path)
        storage.init_f31_db(db_path)
        bank_map = get_bank_map()

        with TestClient(main_mod.app) as client:
            client.get("/api/game/from-wrongs/u_bench_warm?seed_limit=30")

            latencies_ms: list[float] = []
            for i in range(latency_runs):
                t0 = time.perf_counter()
                r = client.get(f"/api/game/from-wrongs/u_bench_{i}?seed_limit=30&stage_size=3")
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                assert r.status_code == 200
                latencies_ms.append(round(elapsed_ms, 3))

            run = client.get("/api/game/from-wrongs/u_bench_consistency?seed_limit=9&stage_size=3").json()
            run_id = run["run_id"]
            stage0_ids = run["stages"][0]["item_ids"]
            reconciled_checks = 0
            duplicate_blocked = 0

            for step_i, iid in enumerate(stage0_ids):
                payload = {
                    "client_id": f"bench_evt_{step_i}",
                    "run_id": run_id,
                    "stage_index": 0,
                    "item_id": iid,
                    "selected_answer": bank_map[iid]["answer"],
                }
                res = client.post("/api/game/rush/answer", json=payload).json()
                assert not res["duplicate_ignored"]

            replay_payload = {
                "client_id": "bench_evt_2",
                "run_id": run_id,
                "stage_index": 0,
                "item_id": stage0_ids[2],
                "selected_answer": bank_map[stage0_ids[2]]["answer"],
            }
            for _ in range(replay_count):
                r_dup = client.post("/api/game/rush/answer", json=replay_payload).json()
                if r_dup["duplicate_ignored"] and r_dup["total_answered"] == 3:
                    duplicate_blocked += 1
                comp = client.post("/api/game/rush/complete", json={"run_id": run_id}).json()
                if comp["db_reconciled"] and comp["mastered_count"] == 3:
                    reconciled_checks += 1

            return {
                "latency_runs": latency_runs,
                "from_wrongs_latencies_ms": latencies_ms,
                "p50_ms": round(percentile(latencies_ms, 0.50), 3),
                "p95_ms": round(percentile(latencies_ms, 0.95), 3),
                "replay_count": replay_count,
                "duplicate_blocked_rate": round(duplicate_blocked / replay_count, 4),
                "db_reconciliation_rate": round(reconciled_checks / replay_count, 4),
            }
    finally:
        storage.DEFAULT_DB_PATH = orig_db
        tmp.cleanup()


def generate_bar_chart_svg(
    title: str,
    subtitle: str,
    labels: list[str],
    values: list[float],
    colors: list[str],
    unit: str,
    y_max: float,
    out_path: Path,
) -> None:
    """Generate clean publication-ready SVG bar chart with zero external plotting dependencies."""
    w, h = 760, 420
    margin_l, margin_r, margin_t, margin_b = 76, 36, 78, 86
    plot_w = w - margin_l - margin_r
    plot_h = h - margin_t - margin_b
    n = len(labels)
    bar_gap = 34
    bar_w = min(100, (plot_w - bar_gap * (n + 1)) / max(1, n))

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="{margin_l}" y="34" font-family="Microsoft YaHei, PingFang SC, sans-serif" font-size="18" font-weight="700" fill="#1e293b">{title}</text>',
        f'<text x="{margin_l}" y="56" font-family="Microsoft YaHei, PingFang SC, sans-serif" font-size="12" fill="#64748b">{subtitle}</text>',
    ]

    for tick in range(5):
        frac = tick / 4.0
        y = margin_t + plot_h * (1.0 - frac)
        val = y_max * frac
        lines.append(
            f'<line x1="{margin_l}" y1="{y:.1f}" x2="{w - margin_r}" y2="{y:.1f}" stroke="#e2e8f0" stroke-width="1"/>'
        )
        lines.append(
            f'<text x="{margin_l - 10}" y="{y + 4:.1f}" text-anchor="end" font-family="Microsoft YaHei, sans-serif" font-size="11" fill="#64748b">{val:.0f}{unit}</text>'
        )

    lines.append(
        f'<line x1="{margin_l}" y1="{margin_t + plot_h}" x2="{w - margin_r}" y2="{margin_t + plot_h}" stroke="#94a3b8" stroke-width="1.5"/>'
    )

    total_bars_w = n * bar_w + (n - 1) * bar_gap
    start_x = margin_l + (plot_w - total_bars_w) / 2.0
    for i, (lbl, val, col) in enumerate(zip(labels, values, colors)):
        x = start_x + i * (bar_w + bar_gap)
        bh = max(2.0, (val / max(1e-6, y_max)) * plot_h)
        y = margin_t + plot_h - bh
        lines.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="6" fill="{col}"/>')
        lines.append(
            f'<text x="{x + bar_w/2:.1f}" y="{y - 8:.1f}" text-anchor="middle" font-family="Microsoft YaHei, sans-serif" font-size="13" font-weight="700" fill="#0f172a">{val:.1f}{unit}</text>'
        )
        lines.append(
            f'<text x="{x + bar_w/2:.1f}" y="{margin_t + plot_h + 24:.1f}" text-anchor="middle" font-family="Microsoft YaHei, sans-serif" font-size="12" fill="#334155">{lbl}</text>'
        )

    lines.append("</svg>")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="F31 Quiz Rush Controlled Experiment Harness")
    parser.add_argument("--seeds", default="42,137,2026", help="Comma-separated random seeds")
    parser.add_argument("--learners", type=int, default=30, help="Simulated learners per seed")
    parser.add_argument("--latency-runs", type=int, default=5, help="API latency repetitions")
    parser.add_argument("--replays", type=int, default=50, help="Idempotent replay count")
    args = parser.parse_args()

    seeds = [int(s.strip()) for s in args.seeds.split(",") if s.strip()]
    bank = load_wrong_bank()
    bank_items = bank["items"]

    modes = ["baseline", "f31_full", "ablation_no_streak", "ablation_no_risk_sort"]
    summary_by_mode: dict[str, dict[str, Any]] = {}

    for mode in modes:
        per_seed = [
            simulate_mode_for_seed(bank_items, mode=mode, seed=sd, num_learners=args.learners)
            for sd in seeds
        ]
        fmr_vals = [x["false_mastery_rate"] * 100.0 for x in per_seed]
        cov_vals = [x["high_risk_stage_coverage"] * 100.0 for x in per_seed]
        pass_vals = [x["true_mastery_pass_rate"] * 100.0 for x in per_seed]
        att_vals = [x["avg_attempts_per_learner"] for x in per_seed]

        summary_by_mode[mode] = {
            "mode": mode,
            "seeds": seeds,
            "learners_per_seed": args.learners,
            "false_mastery_rate_pct_mean": round(statistics.mean(fmr_vals), 2),
            "false_mastery_rate_pct_ci95": round(ci95_half_width(fmr_vals), 2),
            "high_risk_coverage_pct": round(statistics.mean(cov_vals), 2),
            "true_mastery_pass_pct_mean": round(statistics.mean(pass_vals), 2),
            "avg_attempts_mean": round(statistics.mean(att_vals), 2),
            "per_seed": per_seed,
        }

    api_bench = run_api_benchmark(latency_runs=args.latency_runs, replay_count=args.replays)
    now = datetime.now(timezone.utc).isoformat()

    (RESULTS_DIR / "baseline").mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "after").mkdir(parents=True, exist_ok=True)

    baseline_out = {
        "generated_at": now,
        "bank_id": bank["bank_id"],
        "bank_size": len(bank_items),
        "summary": summary_by_mode["baseline"],
    }
    (RESULTS_DIR / "baseline" / "eval_baseline.json").write_text(
        json.dumps(baseline_out, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    full_out = {
        "generated_at": now,
        "bank_id": bank["bank_id"],
        "bank_size": len(bank_items),
        "modes": summary_by_mode,
        "api_benchmark": api_bench,
    }
    (RESULTS_DIR / "after" / "eval_f31_full.json").write_text(
        json.dumps(full_out, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    short_labels = ["Baseline", "F31完整方案", "消融:去3连击", "消融:去高危排序"]
    colors = ["#94a3b8", "#2563eb", "#f59e0b", "#10b981"]
    generate_bar_chart_svg(
        title="图 F-1：单轮评测假掌握误消率对比（越低越好）",
        subtitle=f"30 题错题集 × {args.learners} 名学习者 × {len(seeds)} 组随机种子",
        labels=short_labels,
        values=[summary_by_mode[m]["false_mastery_rate_pct_mean"] for m in modes],
        colors=colors,
        unit="%",
        y_max=45.0,
        out_path=RESULTS_DIR / "fig_f1_false_mastery_rate.svg",
    )
    generate_bar_chart_svg(
        title="图 F-2：前两关高危顽固错题命中率对比（越高越好）",
        subtitle="Top-6 最高危错题在前 2 关（前 6 题）内的覆盖比例",
        labels=short_labels,
        values=[summary_by_mode[m]["high_risk_coverage_pct"] for m in modes],
        colors=colors,
        unit="%",
        y_max=100.0,
        out_path=RESULTS_DIR / "fig_f2_high_risk_coverage.svg",
    )

    md_lines = [
        "# F31 错题闯关 · 对照与消融实验汇总",
        "",
        f"- 评测时间：`{now}`",
        f"- 评测规模：30 道错题（常规 10 / 边界 10 / 陷阱 10，含 5 条真实错题）× {args.learners} 名模拟学习者 × {len(seeds)} 组种子 `{seeds}`",
        f"- 实测接口性能（{args.latency_runs} 次重复）：P50 = **{api_bench['p50_ms']} ms**，P95 = **{api_bench['p95_ms']} ms**",
        f"- 幂等与落库对账（{args.replays} 次重放压测）：重复拦截率 = **{api_bench['duplicate_blocked_rate']*100:.1f}%**，数据库对账一致率 = **{api_bench['db_reconciliation_rate']*100:.1f}%**",
        "",
        "| 实验组别 | 假掌握误消率 (↓) | 前两关高危覆盖率 (↑) | 真掌握单轮通过率 | 单轮平均答题数 |",
        "| :--- | :---: | :---: | :---: | :---: |",
    ]
    display_names = {
        "baseline": "Baseline（平铺列表 + 单次答对即消）",
        "f31_full": "**F31 完整方案（高危编关 + 3 连击回写）**",
        "ablation_no_streak": "消融 1：去掉 3 连击门槛（仅高危编关）",
        "ablation_no_risk_sort": "消融 2：去掉高危排序（仅 3 连击）",
    }
    for m in modes:
        s = summary_by_mode[m]
        md_lines.append(
            f"| {display_names[m]} | {s['false_mastery_rate_pct_mean']:.2f}% ± {s['false_mastery_rate_pct_ci95']:.2f}% "
            f"| {s['high_risk_coverage_pct']:.1f}% | {s['true_mastery_pass_pct_mean']:.1f}% | {s['avg_attempts_mean']:.1f} |"
        )
    (RESULTS_DIR / "f31_report_tables.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print("=== F31 CONTROLLED EXPERIMENT COMPLETE ===")
    for m in modes:
        s = summary_by_mode[m]
        print(
            f"{m:22s} | false_mastery={s['false_mastery_rate_pct_mean']:5.2f}% (±{s['false_mastery_rate_pct_ci95']:.2f}%) "
            f"| high_risk_cov={s['high_risk_coverage_pct']:5.1f}% | true_pass={s['true_mastery_pass_pct_mean']:5.1f}% "
            f"| avg_attempts={s['avg_attempts_mean']:5.1f}"
        )
    print(
        f"API BENCH              | P50={api_bench['p50_ms']}ms | P95={api_bench['p95_ms']}ms "
        f"| replay_blocked={api_bench['duplicate_blocked_rate']*100:.1f}% | db_reconciled={api_bench['db_reconciliation_rate']*100:.1f}%"
    )


if __name__ == "__main__":
    main()
