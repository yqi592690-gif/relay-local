import unittest
from unittest.mock import Mock, call

from engine import RequestError, run_batch


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.tasks = ["one", "two"]
        self.models = ["A", "B"]
        self.request = Mock(return_value="ok")
        self.events = []
        self.cancelled = False

    def batch(self, limit=3):
        summary = run_batch(
            self.tasks, self.models, limit, self.request,
            self.events.append, lambda: self.cancelled,
        )
        self.assertEqual(summary["used"], self.request.call_count)
        self.assertLessEqual(summary["used"], limit)
        self.assertEqual(
            summary["done"] + summary["failed"] + summary["skipped"],
            summary["total"],
        )
        return summary

    def test_fallback_then_return_to_primary(self):
        self.request.side_effect = [RequestError("offline"), "first", "second"]
        self.assertEqual(self.batch(), {
            "status": "completed", "used": 3, "done": 2, "total": 2,
            "failed": 0, "skipped": 0,
        })
        self.assertEqual(self.request.call_args_list, [
            call("A", "one"), call("B", "one"), call("A", "two"),
        ])
        self.assertEqual(self.events, [
            {"type": "attempt", "index": 1, "model": "A", "used": 1},
            {"type": "error", "index": 1, "model": "A", "message": "offline"},
            {"type": "attempt", "index": 1, "model": "B", "used": 2},
            {"type": "success", "index": 1, "model": "B", "text": "first"},
            {"type": "attempt", "index": 2, "model": "A", "used": 3},
            {"type": "success", "index": 2, "model": "A", "text": "second"},
        ])

    def test_limit_blocks_fallback_and_reports_every_interrupted_task(self):
        self.request.side_effect = RequestError("offline")
        self.assertEqual(self.batch(1), {
            "status": "limit", "used": 1, "done": 0, "total": 2,
            "failed": 0, "skipped": 2,
        })
        self.assertEqual(self.events[-2:], [
            {"type": "skipped", "index": 1, "reason": "limit"},
            {"type": "skipped", "index": 2, "reason": "limit"},
        ])

    def test_exhausted_models_do_not_block_next_task(self):
        self.models.append("C")
        self.request.side_effect = ["  ", None, RuntimeError("sensitive"), "ok"]
        summary = self.batch(4)
        self.assertEqual(summary["status"], "completed")
        self.assertEqual(summary["failed"], 1)
        self.assertEqual(summary["done"], 1)
        self.assertNotIn("sensitive", repr(self.events))
        self.assertEqual(sum(e["type"] == "error" for e in self.events), 3)

    def test_stop_before_start(self):
        self.cancelled = True
        self.assertEqual(self.batch()["status"], "stopped")
        self.request.assert_not_called()
        self.assertEqual([e["reason"] for e in self.events], ["stopped"] * 2)

    def test_stop_during_request_discards_late_result(self):
        def stop(model, task):
            self.cancelled = True
            return "late result"

        self.request.side_effect = stop
        summary = self.batch()
        self.assertEqual(summary["status"], "stopped")
        self.assertEqual(summary["used"], 1)
        self.assertEqual(summary["skipped"], 2)
        self.assertNotIn("late result", repr(self.events))

    def test_stop_during_failed_request_blocks_fallback(self):
        def stop(model, task):
            self.cancelled = True
            raise RequestError("cancelled")

        self.request.side_effect = stop
        summary = self.batch()
        self.assertEqual(summary["status"], "stopped")
        self.assertEqual(summary["used"], 1)
        self.assertEqual(summary["skipped"], 2)

    def test_upper_bound_and_duplicate_tasks(self):
        self.tasks = [" item "] * 50
        self.models = [" A "]
        self.assertEqual(self.batch(50)["done"], 50)
        self.assertEqual(self.request.call_args_list, [call("A", "item")] * 50)

    def test_invalid_input_rejected_before_any_requests(self):
        for limit in (True, False, 1.0, "2", 0, 51, None):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                self.batch(limit)
        for tasks in ([], [""], ["  "], [1], ["ok", None], "one", ["x"] * 51):
            self.tasks = tasks
            with self.subTest(tasks=tasks), self.assertRaises(ValueError):
                self.batch()
        self.tasks = ["ok"]
        for models in ([], [" "], ["A", " A "], [1], "A", list("ABCD")):
            self.models = models
            with self.subTest(models=models), self.assertRaises(ValueError):
                self.batch()
        self.request.assert_not_called()
        self.assertEqual(self.events, [])


if __name__ == "__main__":
    unittest.main()
