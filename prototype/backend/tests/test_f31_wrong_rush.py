"""Unit and API integration tests for F31 Quiz Rush (strict zero-ResourceWarning)."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
import main as main_mod  # noqa: E402
import storage  # noqa: E402
from wrong_rush import build_quiz_rush_stages, compute_risk_score, get_bank_map, load_wrong_bank  # noqa: E402


class TestF31WrongRush(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "test_f31.db"
        self._orig_db = storage.DEFAULT_DB_PATH
        storage.DEFAULT_DB_PATH = self.db_path
        storage.init_baseline_db(self.db_path)
        storage.init_f31_db(self.db_path)
        self.client = TestClient(main_mod.app)
        self.bank_map = get_bank_map()

    def tearDown(self) -> None:
        self.client.close()
        storage.DEFAULT_DB_PATH = self._orig_db
        self._tmp.cleanup()

    def test_01_baseline_routes_untouched(self) -> None:
        r_health = self.client.get("/api/health")
        self.assertEqual(r_health.status_code, 200)
        self.assertEqual(r_health.json(), {"status": "ok", "service": "qisi-baseline"})

        payload = {
            "client_id": "base_evt_001",
            "learner_id": "u_test_base",
            "item_id": "W01",
            "answer": "A",
        }
        r1 = self.client.post("/api/answer", json=payload)
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json()["status"], "accepted")

        r2 = self.client.post("/api/answer", json=payload)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["status"], "duplicate_ignored")

    def test_02_bank_audit_30_items_balanced(self) -> None:
        bank = load_wrong_bank()
        items = bank["items"]
        self.assertEqual(len(items), 30)
        cats = {"normal": 0, "boundary": 0, "trap": 0}
        self_errors = 0
        for it in items:
            cats[it["category"]] += 1
            if it.get("is_self_error"):
                self_errors += 1
            self.assertIn(it["answer"], {"A", "B", "C", "D"})
            self.assertEqual(len(it["options"]), 4)
        self.assertEqual(cats, {"normal": 10, "boundary": 10, "trap": 10})
        self.assertGreaterEqual(self_errors, 5)

    def test_03_risk_sorting_puts_high_risk_in_stage_0(self) -> None:
        r = self.client.get("/api/game/from-wrongs/u_test_risk?seed_limit=30&stage_size=3")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["total_stages"], 10)
        self.assertEqual(data["unlocked_stages"], [0])
        stage0_scores = [it["risk_score"] for it in data["stages"][0]["items"]]
        stage9_scores = [it["risk_score"] for it in data["stages"][-1]["items"]]
        self.assertGreater(min(stage0_scores), max(stage9_scores))

    def test_04_three_streak_unlock_and_wrong_reset_and_writeback(self) -> None:
        r_start = self.client.get("/api/game/from-wrongs/u_test_flow?seed_limit=6&stage_size=3")
        self.assertEqual(r_start.status_code, 200)
        run = r_start.json()
        run_id = run["run_id"]
        stage0_items = run["stages"][0]["item_ids"]
        stage1_items = run["stages"][1]["item_ids"]

        # Locked stage 1 must be rejected with 403
        r_locked = self.client.post(
            "/api/game/rush/answer",
            json={
                "client_id": "evt_locked_1",
                "run_id": run_id,
                "stage_index": 1,
                "item_id": stage1_items[0],
                "selected_answer": self.bank_map[stage1_items[0]]["answer"],
            },
        )
        self.assertEqual(r_locked.status_code, 403)

        # 2 correct answers -> streak=2, NOT yet cleared or mastered
        for i in range(2):
            iid = stage0_items[i]
            res = self.client.post(
                "/api/game/rush/answer",
                json={
                    "client_id": f"evt_ok_{i}",
                    "run_id": run_id,
                    "stage_index": 0,
                    "item_id": iid,
                    "selected_answer": self.bank_map[iid]["answer"],
                },
            ).json()
            self.assertTrue(res["is_correct"])
            self.assertEqual(res["streak_after"], i + 1)
            self.assertFalse(res["stage_cleared"])

        wrongs_mid = self.client.get("/api/wrong/u_test_flow?auto_seed=false").json()
        self.assertEqual(wrongs_mid["mastered_count"], 0)

        # 3rd answer wrong -> streak resets to 0
        wrong_ans = "D" if self.bank_map[stage0_items[2]]["answer"] != "D" else "A"
        res_miss = self.client.post(
            "/api/game/rush/answer",
            json={
                "client_id": "evt_miss_1",
                "run_id": run_id,
                "stage_index": 0,
                "item_id": stage0_items[2],
                "selected_answer": wrong_ans,
            },
        ).json()
        self.assertFalse(res_miss["is_correct"])
        self.assertEqual(res_miss["streak_after"], 0)
        self.assertFalse(res_miss["stage_cleared"])

        # Now 3 consecutive correct answers -> clears stage 0, unlocks stage 1, writes back 3 mastered
        for idx, iid in enumerate(stage0_items):
            res = self.client.post(
                "/api/game/rush/answer",
                json={
                    "client_id": f"evt_win_{idx}",
                    "run_id": run_id,
                    "stage_index": 0,
                    "item_id": iid,
                    "selected_answer": self.bank_map[iid]["answer"],
                },
            ).json()
            if idx < 2:
                self.assertFalse(res["stage_cleared"])
            else:
                self.assertTrue(res["stage_cleared"])
                self.assertEqual(res["next_stage_unlocked"], 1)
                self.assertEqual(set(res["mastered_item_ids"]), set(stage0_items))
                self.assertIn(1, res["unlocked_stages"])

        wrongs_after = self.client.get("/api/wrong/u_test_flow?auto_seed=false").json()
        self.assertEqual(wrongs_after["mastered_count"], 3)
        self.assertEqual(wrongs_after["unmastered_count"], 3)

        # Complete run & verify DB reconciliation
        comp = self.client.post("/api/game/rush/complete", json={"run_id": run_id}).json()
        self.assertTrue(comp["db_reconciled"])
        self.assertEqual(comp["mastered_count"], 3)

    def test_05_mini_stage_anti_deadlock_and_zero_wrongs(self) -> None:
        # Seed only 2 wrongs -> mini_stage=True, unlock_streak=2
        r_start = self.client.get("/api/game/from-wrongs/u_test_mini?seed_limit=2&stage_size=3")
        self.assertEqual(r_start.status_code, 200)
        run = r_start.json()
        self.assertEqual(run["total_stages"], 1)
        stage0 = run["stages"][0]
        self.assertTrue(stage0["mini_stage"])
        self.assertEqual(stage0["unlock_streak"], 2)

        for i, iid in enumerate(stage0["item_ids"]):
            res = self.client.post(
                "/api/game/rush/answer",
                json={
                    "client_id": f"mini_ok_{i}",
                    "run_id": run["run_id"],
                    "stage_index": 0,
                    "item_id": iid,
                    "selected_answer": self.bank_map[iid]["answer"],
                },
            ).json()
            if i == 1:
                self.assertTrue(res["stage_cleared"])
                self.assertTrue(res["all_cleared"])

        # Now 0 unmastered wrongs left -> graceful empty stages
        r_empty = self.client.get("/api/game/from-wrongs/u_test_mini?auto_seed=false")
        self.assertEqual(r_empty.status_code, 200)
        self.assertTrue(r_empty.json()["all_mastered"])
        self.assertEqual(r_empty.json()["stages"], [])

    def test_06_idempotent_replay_50_times_consistent(self) -> None:
        run = self.client.get("/api/game/from-wrongs/u_test_idem?seed_limit=3&stage_size=3").json()
        run_id = run["run_id"]
        items = run["stages"][0]["item_ids"]

        # Submit each of the 3 answers, replaying the final clearing request 50 times
        for i in range(2):
            iid = items[i]
            self.client.post(
                "/api/game/rush/answer",
                json={
                    "client_id": f"idem_step_{i}",
                    "run_id": run_id,
                    "stage_index": 0,
                    "item_id": iid,
                    "selected_answer": self.bank_map[iid]["answer"],
                },
            )

        final_payload = {
            "client_id": "idem_final_clear",
            "run_id": run_id,
            "stage_index": 0,
            "item_id": items[2],
            "selected_answer": self.bank_map[items[2]]["answer"],
        }
        first_res = self.client.post("/api/game/rush/answer", json=final_payload).json()
        self.assertFalse(first_res["duplicate_ignored"])
        self.assertTrue(first_res["stage_cleared"])

        for _ in range(50):
            dup_res = self.client.post("/api/game/rush/answer", json=final_payload).json()
            self.assertTrue(dup_res["duplicate_ignored"])
            self.assertEqual(dup_res["total_answered"], 3)

        comp = self.client.post("/api/game/rush/complete", json={"run_id": run_id}).json()
        self.assertTrue(comp["db_reconciled"])
        self.assertEqual(comp["total_answered"], 3)
        self.assertEqual(comp["mastered_count"], 3)


if __name__ == "__main__":
    unittest.main()
