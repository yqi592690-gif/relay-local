import json
import unittest
from unittest.mock import patch

from session import Session, prepare


class DesktopSessionTests(unittest.TestCase):
    def test_normalization(self):
        self.assertEqual(prepare(" \n 测试\r\nhi ", [" A ", "", "B"], "3", 1234),
                         (["测试", "hi"], ["A", "B"], 3))

    def test_invalid_batch(self):
        for data in [
            ("a", ["", "B"], 1, 1234), ("a", ["a", " a "], 3, 1234),
            ("a", ["A"], "٣", 1234), ("a", ["A"], "9" * 8000, 1234),
            ("a", ["bad id"], 3, 1234), ("a", ["A"], 0, 1234),
            ("a", ["A"], 51, 1234), ("a", ["A"], 3, 443),
            (" \n\n", ["A"], 3, None), ("a\n" * 51, ["A"], 3, None),
            ("a" * 4001, ["A"], 3, None), ("a\0b", ["A"], 3, None)
        ]:
            with self.subTest(length=len(data[0])), self.assertRaises(ValueError):
                prepare(*data)

    @patch("session.LocalClient")
    def test_offline_and_export(self, client):
        session = Session()
        events = []
        with patch.object(session.stopped, "wait", return_value=False):
            result = session.run(["sensitive prompt"], ["private-model", "backup"], 2, events.append)
        client.assert_not_called()
        self.assertEqual(result["done"], 1)
        self.assertEqual(result["mode"], "demo")
        self.assertEqual(set(result), {"status", "used", "done", "total", "failed",
                                       "skipped", "version", "mode", "limit", "elapsed_ms"})
        self.assertNotIn("sensitive", json.dumps(result))
        self.assertNotIn("private-model", json.dumps(result))

    @patch("session.LocalClient")
    def test_stop(self, client):
        session = Session(1234)
        session.stop()
        client.return_value.cancel.assert_called_once()
        result = session.run(["task"], ["one"], 2, lambda event: None)
        self.assertEqual(result["skipped"], 1)
        client.return_value.ask.assert_not_called()
