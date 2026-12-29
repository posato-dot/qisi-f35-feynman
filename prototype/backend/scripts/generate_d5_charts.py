"""Generate D5 report tables (Markdown) and publication-ready SVG charts from comparison_summary.json.

Zero external plotting dependencies required (outputs crisp standalone SVG charts + Markdown tables).
Usage:
  python prototype/backend/scripts/generate_d5_charts.py
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

BACKEND_DIR = Path(__file__).resolve().parent.parent
RESULTS_ROOT = BACKEND_DIR / "final_results" / "F35"
COMP_PATH = RESULTS_ROOT / "comparison_summary.json"
CHARTS_DIR = RESULTS_ROOT / "charts"
TABLES_MD_PATH = RESULTS_ROOT / "d5_report_tables.md"


def _fmt_pct(ci: Dict[str, Any]) -> str:
    m = ci["mean"] * 100
    if ci.get("n", 1) > 1:
        return f"{m:.1f}% (95% CI: {ci['ci95_low']*100:.1f}%–{ci['ci95_high']*100:.1f}%)"
    return f"{m:.1f}%"


def _fmt_val(ci: Dict[str, Any], digits: int = 2) -> str:
    m = ci["mean"]
    if ci.get("n", 1) > 1:
        return f"{m:.{digits}f} (95% CI: {ci['ci95_low']:.{digits}f}–{ci['ci95_high']:.{digits}f})"
    return f"{m:.{digits}f}"


def _write_bar_chart_svg(
    out_path: Path,
    title: str,
    subtitle: str,
    labels: List[str],
    values: List[float],
    colors: List[str],
    unit: str,
    max_val: float,
) -> None:
    width, height = 680, 360
    left, right, top, bottom = 70, 30, 68, 72
    chart_w = width - left - right
    chart_h = height - top - bottom
    n = max(1, len(labels))
    slot_w = chart_w / n
    bar_w = min(84.0, slot_w * 0.56)

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" style="font-family: sans-serif; background:#FFFDF8;">',
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="#FFFDF8" stroke="#1F2937" stroke-width="2" rx="10"/>',
        f'<text x="{left}" y="32" font-size="16" font-weight="700" fill="#1F2937">{title}</text>',
        f'<text x="{left}" y="52" font-size="12" fill="#4B5563">{subtitle}</text>',
    ]

    # Grid lines
    for i in range(5):
        frac = i / 4.0
        y = top + chart_h * (1.0 - frac)
        val = max_val * frac
        lines.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" stroke="#E5E7EB" stroke-width="1"/>')
        lines.append(f'<text x="{left - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="11" fill="#6B7280">{val:.1f}{unit}</text>')

    lines.append(f'<line x1="{left}" y1="{top + chart_h}" x2="{width - right}" y2="{top + chart_h}" stroke="#1F2937" stroke-width="2"/>')

    for i, (lbl, val, col) in enumerate(zip(labels, values, colors)):
        cx = left + slot_w * (i + 0.5)
        h = (max(0.0, val) / max(1e-6, max_val)) * chart_h
        x = cx - bar_w / 2
        y = top + chart_h - h
        lines.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{h:.1f}" fill="{col}" stroke="#1F2937" stroke-width="2" rx="4"/>')
        lines.append(f'<text x="{cx:.1f}" y="{y - 7:.1f}" text-anchor="middle" font-size="12" font-weight="700" fill="#1F2937">{val:.1f}{unit}</text>')
        lines.append(f'<text x="{cx:.1f}" y="{top + chart_h + 22}" text-anchor="middle" font-size="11.5" font-weight="700" fill="#1F2937">{lbl}</text>')

    lines.append("</svg>")
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    if not COMP_PATH.exists():
        raise SystemExit(f"ERROR: {COMP_PATH} not found. Run final_F35.py --mode all --split test first.")

    data = json.loads(COMP_PATH.read_text(encoding="utf-8"))
    summaries = data["summaries"]
    degraded = data.get("degraded_cases_top5", [])
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)

    order = [
        ("baseline", "Baseline (单轮)", "#94A3B8"),
        ("after", "F35 完整方案", "#22C55E"),
        ("ablation_no_probes", "消融1: 去追问", "#F59E0B"),
        ("ablation_no_rubric", "消融2: 去Rubric", "#38BDF8"),
    ]
    present = [(k, lbl, col) for k, lbl, col in order if k in summaries]

    _write_bar_chart_svg(
        CHARTS_DIR / "fig_f1_flaw_detection_rate.svg",
        "图 F-1：各实验组核心漏洞检出率对比（Test 集）",
        f"split={data['split']} | seeds={summaries[present[0][0]]['seeds']}",
        [lbl for _, lbl, _ in present],
        [summaries[k]["flaw_detection_rate_ci95"]["mean"] * 100 for k, _, _ in present],
        [col for _, _, col in present],
        "%",
        100.0,
    )

    max_mae = max(25.0, max(summaries[k]["score_mae_ci95"]["mean"] for k, _, _ in present) * 1.25)
    _write_bar_chart_svg(
        CHARTS_DIR / "fig_f2_score_mae.svg",
        "图 F-2：各实验组四维评分 MAE 对比（越低越好）",
        "相对人工金标准总分（0-100）的平均绝对误差",
        [lbl for _, lbl, _ in present],
        [summaries[k]["score_mae_ci95"]["mean"] for k, _, _ in present],
        [col for _, _, col in present],
        "",
        round(max_mae, 1),
    )

    max_tok = max(500.0, max(summaries[k]["avg_tokens_per_item"] for k, _, _ in present) * 1.2)
    _write_bar_chart_svg(
        CHARTS_DIR / "fig_f3_token_cost.svg",
        "图 F-3：各实验组单题平均 Token 消耗对比",
        "衡量多轮追问与结构化 Rubric 带来的成本代价",
        [lbl for _, lbl, _ in present],
        [summaries[k]["avg_tokens_per_item"] for k, _, _ in present],
        [col for _, _, col in present],
        "",
        round(max_tok, 0),
    )

    md = [
        "# D5 实测汇总表（可直接回填实验报告第五章）",
        "",
        f"- 生成时间：`{data['generated_at']}`",
        f"- 评测切分：`{data['split']}` | 是否真实云端模型：`{not data.get('is_dry_run_fallback')}`",
        "",
        "## 表 F-6 & 表 F-7：核心指标与消融实验对比",
        "",
        "| 实验组别 | 核心漏洞检出率 | 四维评分 MAE | 相关系数 r | P50 / P95 耗时 (s) | 平均 Token | 降级率 |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for k, lbl, _ in present:
        s = summaries[k]
        md.append(
            f"| {lbl} | {_fmt_pct(s['flaw_detection_rate_ci95'])} | {_fmt_val(s['score_mae_ci95'])} | "
            f"{_fmt_val(s['score_pearson_r_ci95'], 3)} | {s['latency_p50_s']:.2f} / {s['latency_p95_s']:.2f} | "
            f"{s['avg_tokens_per_item']:.1f} | {s['fallback_rate_mean']*100:.1f}% |"
        )

    md += [
        "",
        "## 表 F-8：变差案例 Top-5（供第六章机制剖析）",
        "",
        "| 题号 | 关卡 | 类型 | 金标准分 | Baseline分 | F35分 | 误差变化 | Baseline命中 | F35命中 | 金标准漏洞 | F35判定漏洞 |",
        "| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- | :--- |",
    ]
    for c in degraded:
        md.append(
            f"| {c['id']} | {c['node_id']} | {c['category']} | {c['gold_total_score']} | "
            f"{c['baseline_score']} | {c['after_score']} | +{c['error_delta']} | "
            f"{c['baseline_flaw_hit']} | {c['after_flaw_hit']} | {c['gold_flaw']} | {c['after_flaw']} |"
        )

    TABLES_MD_PATH.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"D5_CHARTS_AND_TABLES_READY: {CHARTS_DIR} & {TABLES_MD_PATH}")


if __name__ == "__main__":
    main()
