"""Blind re-review exporter and inter-rater agreement (Cohen's kappa) calculator for F35 eval dataset.

Usage:
  1) Export blind review sheet (strips gold_flaw and gold_scores):
     python prototype/backend/scripts/blind_review_eval.py --export-blind

  2) Compute agreement & Cohen's kappa after human blind review:
     python prototype/backend/scripts/blind_review_eval.py --compute-agreement \
       --review-file prototype/backend/final_results/F35/blind_review_sheet.json

  3) Run structural consistency audit on the 30-item dataset:
     python prototype/backend/scripts/blind_review_eval.py --audit
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATASET_PATH = BACKEND_DIR / "data" / "eval" / "f35_eval_dataset.json"
DEFAULT_RESULTS_DIR = BACKEND_DIR / "final_results" / "F35"
DEFAULT_BLIND_JSON = DEFAULT_RESULTS_DIR / "blind_review_sheet.json"
DEFAULT_BLIND_MD = DEFAULT_RESULTS_DIR / "blind_review_sheet.md"
DEFAULT_AGREEMENT_JSON = DEFAULT_RESULTS_DIR / "eval_agreement.json"

SCORE_TIERS = ("low", "mid", "high")


def score_to_tier(total_score: float) -> str:
    """Map 0-100 score to 3-level rubric tier for categorical Cohen's kappa."""
    if total_score >= 80:
        return "high"
    if total_score >= 60:
        return "mid"
    return "low"


def cohens_kappa(labels_a: Sequence[str], labels_b: Sequence[str], categories: Sequence[str] = SCORE_TIERS) -> float:
    """Compute unweighted Cohen's kappa for two aligned categorical label sequences."""
    if len(labels_a) != len(labels_b) or not labels_a:
        raise ValueError("Label sequences must be non-empty and have identical length")
    n = len(labels_a)
    po = sum(1 for a, b in zip(labels_a, labels_b) if a == b) / n
    pe = 0.0
    for cat in categories:
        pa = sum(1 for a in labels_a if a == cat) / n
        pb = sum(1 for b in labels_b if b == cat) / n
        pe += pa * pb
    if abs(1.0 - pe) < 1e-12:
        return 1.0 if abs(po - 1.0) < 1e-12 else 0.0
    return (po - pe) / (1.0 - pe)


def quadratic_weighted_kappa(
    labels_a: Sequence[str], labels_b: Sequence[str], categories: Sequence[str] = SCORE_TIERS
) -> float:
    """Compute quadratic weighted Cohen's kappa for ordinal tiers."""
    if len(labels_a) != len(labels_b) or not labels_a:
        raise ValueError("Label sequences must be non-empty and have identical length")
    k = len(categories)
    if k < 2:
        return 1.0
    idx = {c: i for i, c in enumerate(categories)}
    n = len(labels_a)
    obs = [[0] * k for _ in range(k)]
    hist_a = [0] * k
    hist_b = [0] * k
    for a, b in zip(labels_a, labels_b):
        ia, ib = idx[a], idx[b]
        obs[ia][ib] += 1
        hist_a[ia] += 1
        hist_b[ib] += 1

    num = 0.0
    den = 0.0
    for i in range(k):
        for j in range(k):
            w = ((i - j) ** 2) / ((k - 1) ** 2)
            expected = (hist_a[i] * hist_b[j]) / n
            num += w * obs[i][j]
            den += w * expected
    if abs(den) < 1e-12:
        return 1.0 if abs(num) < 1e-12 else 0.0
    return 1.0 - (num / den)


def pearson_r(xs: Sequence[float], ys: Sequence[float]) -> float:
    """Compute Pearson correlation coefficient without external numpy dependency."""
    if len(xs) != len(ys) or len(xs) < 2:
        return 0.0
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    num = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    den_x = math.sqrt(sum((x - mean_x) ** 2 for x in xs))
    den_y = math.sqrt(sum((y - mean_y) ** 2 for y in ys))
    if den_x < 1e-12 or den_y < 1e-12:
        return 0.0
    return num / (den_x * den_y)


def load_dataset(path: Path = DEFAULT_DATASET_PATH) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def export_blind_sheet(
    dataset_path: Path = DEFAULT_DATASET_PATH,
    out_json: Path = DEFAULT_BLIND_JSON,
    out_md: Path = DEFAULT_BLIND_MD,
) -> Tuple[Path, Path]:
    """Export blind review JSON and Markdown worksheet with gold answers stripped."""
    data = load_dataset(dataset_path)
    items = data["items"]
    out_json.parent.mkdir(parents=True, exist_ok=True)

    blind_items: List[Dict[str, Any]] = []
    md_lines: List[str] = [
        "# F35 评测集隔天双盲复核表（30 题）",
        "",
        "> 说明：本表已隐藏 `gold_flaw` 与 `gold_scores`。请仅根据学习者 3 轮讲解内容，独立判断其掌握档位（`high` >=80 / `mid` 60-79 / `low` <60）及估算总分（0-100），填入 `blind_review_sheet.json` 后运行 `--compute-agreement` 生成 `eval_agreement.json`。",
        "",
        "| 题号 | 关卡 | 切分 | 3 轮讲解摘要 | 盲标档位 (high/mid/low) | 盲标总分 (0-100) |",
        "| :--- | :--- | :--- | :--- | :---: | :---: |",
    ]

    for item in items:
        blind_items.append(
            {
                "id": item["id"],
                "node_id": item["node_id"],
                "split": item["split"],
                "student_explanation_turns": item["student_explanation_turns"],
                "reviewer_tier": None,
                "reviewer_total_score": None,
                "reviewer_flaw_note": "",
            }
        )
        joined = " / ".join(t.replace("|", "｜") for t in item["student_explanation_turns"])
        md_lines.append(f"| {item['id']} | {item['node_id']} | {item['split']} | {joined} | | |")

    payload = {
        "dataset_id": data["dataset_id"],
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "instructions": "Fill reviewer_tier ('high' >=80, 'mid' 60-79, 'low' <60) and optional reviewer_total_score (0-100) without looking at f35_eval_dataset.json.",
        "total": len(blind_items),
        "items": blind_items,
    }
    out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    out_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return out_json, out_md


def compute_agreement(
    review_path: Path,
    dataset_path: Path = DEFAULT_DATASET_PATH,
    out_path: Path = DEFAULT_AGREEMENT_JSON,
) -> Dict[str, Any]:
    """Compute exact agreement, Cohen's kappa, QWK, MAE, and Pearson r from a completed blind review JSON."""
    dataset = load_dataset(dataset_path)
    gold_by_id = {item["id"]: item for item in dataset["items"]}
    review_data = json.loads(review_path.read_text(encoding="utf-8"))

    gold_tiers: List[str] = []
    rev_tiers: List[str] = []
    gold_scores: List[float] = []
    rev_scores: List[float] = []
    disagreements: List[Dict[str, Any]] = []

    for rec in review_data.get("items", []):
        item_id = rec["id"]
        if item_id not in gold_by_id:
            continue
        tier = rec.get("reviewer_tier")
        score = rec.get("reviewer_total_score")
        if tier is None and score is not None:
            tier = score_to_tier(float(score))
        if tier not in SCORE_TIERS:
            continue

        g_item = gold_by_id[item_id]
        g_score = float(g_item["gold_scores"]["total_score"])
        g_tier = score_to_tier(g_score)

        gold_tiers.append(g_tier)
        rev_tiers.append(tier)
        if score is not None:
            gold_scores.append(g_score)
            rev_scores.append(float(score))
        if g_tier != tier:
            disagreements.append(
                {
                    "id": item_id,
                    "node_id": g_item["node_id"],
                    "category": g_item["category"],
                    "gold_tier": g_tier,
                    "gold_score": g_score,
                    "reviewer_tier": tier,
                    "reviewer_total_score": score,
                    "reviewer_flaw_note": rec.get("reviewer_flaw_note", ""),
                }
            )

    if not gold_tiers:
        raise ValueError("No completed blind review entries found (fill reviewer_tier or reviewer_total_score first).")

    exact_acc = sum(1 for a, b in zip(gold_tiers, rev_tiers) if a == b) / len(gold_tiers)
    kappa = cohens_kappa(gold_tiers, rev_tiers, SCORE_TIERS)
    qwk = quadratic_weighted_kappa(gold_tiers, rev_tiers, SCORE_TIERS)

    mae = (
        sum(abs(a - b) for a, b in zip(gold_scores, rev_scores)) / len(gold_scores)
        if gold_scores
        else None
    )
    corr = pearson_r(gold_scores, rev_scores) if len(gold_scores) >= 2 else None

    result = {
        "dataset_id": dataset["dataset_id"],
        "computed_at": datetime.now(timezone.utc).isoformat(),
        "reviewed_count": len(gold_tiers),
        "total_dataset_count": len(gold_by_id),
        "tier_exact_agreement": round(exact_acc, 4),
        "cohens_kappa": round(kappa, 4),
        "quadratic_weighted_kappa": round(qwk, 4),
        "score_mae": round(mae, 3) if mae is not None else None,
        "score_pearson_r": round(corr, 4) if corr is not None else None,
        "disagreement_count": len(disagreements),
        "disagreements": disagreements,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def audit_dataset(dataset_path: Path = DEFAULT_DATASET_PATH) -> Dict[str, Any]:
    """Verify internal arithmetic consistency and category score separation of the 30-item dataset."""
    data = load_dataset(dataset_path)
    by_cat: Dict[str, List[float]] = {"normal": [], "boundary": [], "trap": []}
    errors: List[str] = []
    for item in data["items"]:
        gs = item["gold_scores"]
        dim_sum = gs["accuracy"] + gs["causality_and_boundary"] + gs["player_grounding"] + gs["clarity"]
        if dim_sum != gs["total_score"]:
            errors.append(f"{item['id']}: sum={dim_sum} != total_score={gs['total_score']}")
        by_cat[item["category"]].append(float(gs["total_score"]))

    cat_means = {k: round(sum(v) / len(v), 2) for k, v in by_cat.items() if v}
    monotonic = cat_means.get("normal", 0) > cat_means.get("boundary", 0) > cat_means.get("trap", 0)
    return {
        "total": len(data["items"]),
        "category_mean_scores": cat_means,
        "monotonic_normal_gt_boundary_gt_trap": monotonic,
        "arithmetic_errors": errors,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="F35 blind review exporter & Cohen's kappa calculator")
    parser.add_argument("--export-blind", action="store_true", help="Export stripped blind review JSON & MD")
    parser.add_argument("--compute-agreement", action="store_true", help="Compute Cohen's kappa from review file")
    parser.add_argument("--audit", action="store_true", help="Run arithmetic and category monotonicity audit")
    parser.add_argument("--review-file", type=Path, default=DEFAULT_BLIND_JSON)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET_PATH)
    parser.add_argument("--out", type=Path, default=DEFAULT_AGREEMENT_JSON)
    args = parser.parse_args()

    if not (args.export_blind or args.compute_agreement or args.audit):
        args.audit = True
        args.export_blind = True

    if args.audit:
        summary = audit_dataset(args.dataset)
        print("DATASET_AUDIT:", json.dumps(summary, ensure_ascii=False))
        if summary["arithmetic_errors"] or not summary["monotonic_normal_gt_boundary_gt_trap"]:
            raise SystemExit(1)

    if args.export_blind:
        j_path, m_path = export_blind_sheet(args.dataset, args.review_file, DEFAULT_BLIND_MD)
        print(f"BLIND_SHEET_EXPORTED: {j_path} & {m_path}")

    if args.compute_agreement:
        res = compute_agreement(args.review_file, args.dataset, args.out)
        print("AGREEMENT_COMPUTED:", json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
