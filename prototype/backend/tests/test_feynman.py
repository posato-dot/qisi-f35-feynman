"""Unit and integration tests for F35 Feynman routes, fallback, Rubric validation, streak, and baseline compatibility.
Compatible with both `python3 -m unittest` and `pytest`.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import feynman_agent as fa  # noqa: E402
import main as app_main  # noqa: E402
import storage  # noqa: E402
from llm_gateway import LLMCallResult, LLMGateway, extract_json_object  # noqa: E402


class FakeLLMGateway(LLMGateway):
    """Deterministic fake gateway to test cloud LLM success path without network."""

    def __init__(self) -> None:
        super().__init__(api_key="fake-test-key", base_url="http://localhost", model="fake-model")
        self.calls = 0

    def chat(self, messages, *, temperature=0.4, max_tokens=512, seed=None, json_mode=False):
        self.calls += 1
        if json_mode:
            payload = {
                "accuracy": 22,
                "causality_and_boundary": 20,
                "player_grounding": 21,
                "clarity": 23,
                "total_score": 86,
                "top_flaw": "未说明绑定货币与可交易货币隔离机制。",
                "evidence_quote": "用户原话：「只要产出和消耗平衡就不会通胀。」",
                "next_action": "补充绑定货币与交易行手续费回收设计。",
            }
            return LLMCallResult(
                ok=True,
                content=json.dumps(payload, ensure_ascii=False),
                latency_ms=120,
                prompt_tokens=200,
                completion_tokens=90,
                total_tokens=290,
                retries=0,
                fallback_used=False,
                model="fake-model",
            )
        return LLMCallResult(
            ok=True,
            content="我听懂了核心原理，那如果遇到零充与重氪共存的极端情况怎么处理？",
            latency_ms=85,
            prompt_tokens=150,
            completion_tokens=40,
            total_tokens=190,
            retries=0,
            fallback_used=False,
            model="fake-model",
        )


class TestFeynmanCoreLogic(unittest.TestCase):
    def test_update_user_streak_first_same_consecutive_and_reset(self):
        # First ever check-in
        s, d, c = fa.update_user_streak(None, 0, 0, today_date="2026-12-26")
        self.assertEqual((s, d, c), (1, "2026-12-26", 1))
        # Same day second completion
        s, d, c = fa.update_user_streak("2026-12-26", 1, 1, today_date="2026-12-26")
        self.assertEqual((s, d, c), (1, "2026-12-26", 2))
        # Next consecutive day
        s, d, c = fa.update_user_streak("2026-12-26", 1, 2, today_date="2026-12-27")
        self.assertEqual((s, d, c), (2, "2026-12-27", 1))
        # Missed 2 days -> resets to 1
        s, d, c = fa.update_user_streak("2026-12-27", 2, 1, today_date="2026-12-30")
        self.assertEqual((s, d, c), (1, "2026-12-30", 1))

    def test_rubric_validation_and_json_extract(self):
        raw = '```json\n{"accuracy": 20, "causality_and_boundary": 18, "player_grounding": 19, "clarity": 21, "total_score": 78, "top_flaw": "缺反例", "evidence_quote": "原话", "next_action": "补充反例"}\n```'
        parsed = extract_json_object(raw)
        ok, cleaned, err = fa.validate_rubric_report(parsed)
        self.assertTrue(ok, err)
        self.assertEqual(cleaned["total_score"], 78)

        # Out-of-range score rejected
        bad = dict(parsed, accuracy=30)
        ok_bad, _, _ = fa.validate_rubric_report(bad)
        self.assertFalse(ok_bad)

    def test_cloud_llm_path_via_fake_gateway(self):
        pack = fa.load_pack("game_design_v1")
        node = fa.get_node(pack, "M2-02")
        agent = fa.FeynmanAgent(gateway=FakeLLMGateway())

        r1 = agent.process_turn(node, [], 1, "经济循环由产出和消耗构成。")
        self.assertEqual(r1["next_round"], 2)
        self.assertFalse(r1["meta"]["fallback_used"])

        r3 = agent.process_turn(node, [], 3, "就像水池进水出水，还要区分绑定币。")
        self.assertEqual(r3["status"], "completed")
        self.assertEqual(r3["report"]["total_score"], 86)
        self.assertFalse(r3["meta"]["fallback_used"])


class TestFeynmanAPIRoutes(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.test_db = Path(self.tmpdir.name) / "test_qisi.db"
        self.orig_storage_db = storage.DEFAULT_DB_PATH
        self.orig_main_db = app_main.DEFAULT_DB_PATH
        self.orig_agent = app_main.feynman_agent

        storage.DEFAULT_DB_PATH = self.test_db
        app_main.DEFAULT_DB_PATH = self.test_db
        storage.init_baseline_db(self.test_db)
        storage.init_feynman_db(self.test_db)
        # Use unconfigured gateway to deterministically test local rule fallback
        app_main.feynman_agent = fa.FeynmanAgent(gateway=LLMGateway(api_key=""))
        self.client = TestClient(app_main.app)

    def tearDown(self):
        storage.DEFAULT_DB_PATH = self.orig_storage_db
        app_main.DEFAULT_DB_PATH = self.orig_main_db
        app_main.feynman_agent = self.orig_agent
        self.tmpdir.cleanup()

    def test_baseline_routes_untouched(self):
        h = self.client.get("/api/health")
        self.assertEqual(h.status_code, 200)
        self.assertEqual(h.json()["status"], "ok")

        payload = {"client_id": "c_test_1", "learner_id": "u_test_base", "item_id": "q1", "answer": "A"}
        r1 = self.client.post("/api/answer", json=payload)
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json()["status"], "accepted")
        r2 = self.client.post("/api/answer", json=payload)
        self.assertEqual(r2.json()["status"], "duplicate_ignored")

    def test_packs_and_sources_filtering(self):
        res = self.client.get("/api/feynman/packs")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["pack_id"], "game_design_v1")
        self.assertEqual(len(data["nodes"]), 18)
        self.assertEqual(len(data["sources"]), 7)

        all_src = self.client.get("/api/feynman/sources")
        self.assertEqual(all_src.status_code, 200)
        self.assertEqual(all_src.json()["total"], 7)

        m3_src = self.client.get("/api/feynman/sources?module=M3")
        self.assertEqual(m3_src.status_code, 200)
        ids = {s["id"] for s in m3_src.json()["sources"]}
        self.assertEqual(ids, {"SRC-01", "SRC-04"})

    def test_full_3_round_session_fallback_report_and_progress(self):
        # Start session
        st = self.client.post(
            "/api/feynman/start",
            json={"learner_id": "u_test_learner", "node_id": "M2-02"},
        )
        self.assertEqual(st.status_code, 200)
        sdata = st.json()
        sid = sdata["session_id"]
        self.assertEqual(sdata["current_round"], 1)
        self.assertGreaterEqual(len(sdata["warmup_questions"]), 2)

        # Round 1
        t1 = self.client.post(
            "/api/feynman/turn",
            json={"session_id": sid, "user_message": "经济循环包含产出 Source 和消耗 Sink，没有回收阀门就会通胀。"},
        )
        self.assertEqual(t1.status_code, 200)
        self.assertEqual(t1.json()["current_round"], 2)
        self.assertEqual(t1.json()["status"], "active")
        self.assertTrue(t1.json()["meta"]["fallback_used"])

        # Round 2
        t2 = self.client.post(
            "/api/feynman/turn",
            json={"session_id": sid, "user_message": "如果零充和重氪共存交易行，必须区分绑定货币和可交易货币防止工作室通胀。"},
        )
        self.assertEqual(t2.status_code, 200)
        self.assertEqual(t2.json()["current_round"], 3)

        # Round 3 -> Completed + Rubric report + Badges + Progress update
        t3 = self.client.post(
            "/api/feynman/turn",
            json={"session_id": sid, "user_message": "就像水池的进水管和排水管，玩家体验依赖水位稳定。"},
        )
        self.assertEqual(t3.status_code, 200)
        d3 = t3.json()
        self.assertEqual(d3["status"], "completed")
        self.assertEqual(d3["current_round"], 4)
        self.assertIsNotNone(d3["report"])
        self.assertGreaterEqual(d3["report"]["total_score"], 60)
        self.assertIn("first_clear", d3["newly_unlocked_badges"])

        # Report endpoint returns related_sources
        rep = self.client.get(f"/api/feynman/report/{sid}")
        self.assertEqual(rep.status_code, 200)
        rdata = rep.json()
        self.assertTrue(rdata["fallback_used"])
        self.assertEqual({s["id"] for s in rdata["related_sources"]}, {"SRC-01", "SRC-07"})

        # Progress endpoint updated
        prog = self.client.get("/api/feynman/progress/u_test_learner")
        self.assertEqual(prog.status_code, 200)
        pdata = prog.json()
        self.assertIn("M2-02", pdata["completed_nodes"])
        self.assertEqual(pdata["streak_days"], 1)
        self.assertEqual(pdata["daily_completed_count"], 1)
        self.assertIn("first_clear", pdata["unlocked_badges"])

        # Extra turn on completed session rejected cleanly
        t4 = self.client.post("/api/feynman/turn", json={"session_id": sid, "user_message": "extra"})
        self.assertEqual(t4.status_code, 400)


if __name__ == "__main__":
    unittest.main()
