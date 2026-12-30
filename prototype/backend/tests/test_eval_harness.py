"""Unit tests for F35 blind-review agreement metrics and final_F35.py evaluation harness."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = BACKEND_DIR / "scripts"
for p in (str(BACKEND_DIR), str(SCRIPTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import blind_review_eval as bre  # noqa: E402
import final_F35 as eval_mod  # noqa: E402
from feynman_agent import load_pack  # noqa: E402
from llm_gateway import LLMCallResult  # noqa: E402


class _FakeEvalGateway:
    """Deterministic fake cloud gateway returning valid probe replies and Rubric JSON."""

    def __init__(self) -> None:
        self.model = "fake-cloud-eval-model"
        self.is_configured = True

    def chat(self, messages, temperature=0.2, max_tokens=450, seed=None, json_mode=False, **kwargs):
        sys_msg = messages[0]["content"]
        if "只输出" in sys_msg or "JSON" in sys_msg:
            payload = {
                "accuracy": 20,
                "causality_and_boundary": 18,
                "player_grounding": 19,
                "clarity": 21,
                "total_score": 78,
                "top_flaw": "未充分阐述剥离外循环奖励后内循环本身的操作乐趣验证标准",
                "evidence_quote": "核心循环就是目标-动作-反馈-成长",
                "next_action": "补充单局内循环脱离数值成长时的核心乐趣验证方式。",
            }
            return LLMCallResult(
                ok=True,
                content=json.dumps(payload, ensure_ascii=False),
                model=self.model,
                latency_ms=120,
                prompt_tokens=180,
                completion_tokens=95,
                total_tokens=275,
                retries=0,
                fallback_used=False,
            )
        return LLMCallResult(
            ok=True,
            content="我明白你的核心循环拆解了，那如果去掉升级奖励，玩家还会继续操作吗？",
            model=self.model,
            latency_ms=90,
            prompt_tokens=120,
            completion_tokens=40,
            total_tokens=160,
            retries=0,
            fallback_used=False,
        )


class TestEvalMetricsAndHarness(unittest.TestCase):
    def test_cohens_kappa_and_qwk(self):
        a = ["high", "high", "mid", "mid", "low", "low"]
        b = ["high", "high", "mid", "low", "low", "low"]
        k = bre.cohens_kappa(a, b)
        qwk = bre.quadratic_weighted_kappa(a, b)
        self.assertGreater(k, 0.7)
        self.assertGreater(qwk, k)
        self.assertAlmostEqual(bre.cohens_kappa(a, a), 1.0, places=6)

    def test_audit_30_item_dataset_clean(self):
        res = bre.audit_dataset()
        self.assertEqual(res["total"], 30)
        self.assertEqual(res["arithmetic_errors"], [])
        self.assertTrue(res["monotonic_normal_gt_boundary_gt_trap"])

    def test_flaw_match_and_ci95_and_percentile(self):
        hit, score = eval_mod.evaluate_flaw_match(
            "没有说明剥离外循环奖励后内循环操作乐趣的验证标准",
            "未充分阐述剥离外循环奖励后内循环本身的操作乐趣验证标准",
        )
        self.assertTrue(hit)
        self.assertGreater(score, 0.5)

        ci = eval_mod.mean_std_ci95([0.70, 0.74, 0.72])
        self.assertAlmostEqual(ci["mean"], 0.72, places=4)
        self.assertLess(ci["ci95_low"], ci["mean"])
        self.assertGreater(ci["ci95_high"], ci["mean"])

        self.assertAlmostEqual(eval_mod.percentile([1.0, 2.0, 3.0, 4.0, 5.0], 50), 3.0)
        self.assertAlmostEqual(eval_mod.percentile([1.0, 2.0, 3.0, 4.0, 5.0], 95), 4.8)

    def test_evaluate_mode_once_cloud_path_isolated(self):
        pack = load_pack("game_design_v1")
        items = eval_mod.load_eval_items("dev")[:2]
        gw = _FakeEvalGateway()
        res_base = eval_mod.evaluate_mode_once("baseline", pack, items, gw, seed=42)
        res_after = eval_mod.evaluate_mode_once("after", pack, items, gw, seed=42)
        self.assertEqual(res_base["fallback_rate"], 0.0)
        self.assertEqual(res_after["fallback_rate"], 0.0)
        self.assertEqual(res_base["cloud_only_isolated"]["count"], 2)
        self.assertEqual(res_after["cloud_only_isolated"]["count"], 2)
        self.assertGreater(res_after["overall"]["avg_tokens"], res_base["overall"]["avg_tokens"])


if __name__ == "__main__":
    unittest.main()
