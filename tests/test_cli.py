import io
import json
import unittest
from unittest.mock import patch

import cli
from engine import RequestError


class CommandTests(unittest.TestCase):
    local = ["--port", "11434", "--model", "A"]

    def setUp(self):
        factory = patch.object(cli, "LocalClient")
        self.client = factory.start()
        self.addCleanup(factory.stop)

    def invoke(self, argv, data=b""):
        # Simulate redirected I/O in a non-UTF-8 environment.
        stdin = io.TextIOWrapper(io.BytesIO(data), encoding="ascii")
        stdout = io.TextIOWrapper(io.BytesIO(), encoding="ascii")
        stderr = io.StringIO()
        with patch.multiple(cli.sys, stdin=stdin, stdout=stdout, stderr=stderr):
            try:
                code = cli.main(argv)
            except SystemExit as exit_error:
                code = exit_error.code
        output = stdout.buffer.getvalue().decode("utf-8")
        stdin.close()
        stdout.close()
        self.assertNotIn("private-task", output + stderr.getvalue())
        return code, [json.loads(line) for line in output.split("\n") if line]

    def test_demo_is_offline_and_uses_fixed_sample(self):
        code, events = self.invoke(["--demo"], b"private-task")
        self.assertEqual(code, 0)
        self.assertEqual(events[1]["type"], "error")
        self.assertEqual(events[-1], {
            "type": "summary", "status": "completed", "used": 3,
            "done": 2, "total": 2, "failed": 0, "skipped": 0,
        })
        self.client.assert_not_called()

    def test_limit_exits_unsuccessfully(self):
        code, events = self.invoke(["--demo", "--limit", "1"])
        self.assertEqual(code, 1)
        self.assertEqual(events[-1]["status"], "limit")
        self.client.assert_not_called()

    def test_local_utf8_fallback_and_multiline_reply(self):
        self.client.return_value.ask.side_effect = [
            RequestError("offline"), "第一行\n第二行", "🌟",
        ]
        code, events = self.invoke(
            self.local + ["--model", "B", "--limit", "4"],
            "\ufeff私有内容\r\n \r\nprivate-task".encode("utf-8"),
        )
        self.assertEqual(code, 0)
        self.client.assert_called_once_with(11434)
        self.assertEqual(self.client.return_value.ask.call_args_list, [
            (("A", "私有内容"),), (("B", "私有内容"),), (("A", "private-task"),),
        ])
        self.assertEqual(events[3]["text"], "第一行\n第二行")
        self.assertEqual(events[-2]["text"], "🌟")
        self.assertEqual(events[-1]["used"], 3)

    def test_local_failure_exits_unsuccessfully(self):
        self.client.return_value.ask.side_effect = RuntimeError("private-task")
        code, events = self.invoke(self.local, b"private-task")
        self.assertEqual(code, 1)
        self.assertEqual(events[-1]["failed"], 1)

    def test_list_models_and_discovery_error(self):
        argv = ["--port", "1234", "--list-models"]
        self.client.return_value.models.return_value = ["local/one"]
        self.assertEqual(self.invoke(argv), (0, [{"type": "models", "models": ["local/one"]}]))
        self.client.return_value.models.side_effect = RequestError("offline")
        self.assertEqual(self.invoke(argv), (1, [{"type": "error", "message": "offline"}]))
        self.client.return_value.ask.assert_not_called()

    def test_bad_options_are_rejected_without_client(self):
        for args in (
            [], ["--port", "11434"], ["--model", "A"], ["--list-models"],
            ["--port", "443", "--list-models"], ["--demo", "--port", "8080"],
            ["--demo", "--model", "A"], ["--demo", "--list-models"],
            ["--demo", "--limit", "0"], self.local + ["--limit", "51"],
            self.local + ["--model", "A"], self.local + ["--model", "bad id"],
            self.local + ["--model", "B", "--model", "C", "--model", "D"],
            self.local + ["--list-models"],
        ):
            with self.subTest(args=args):
                self.assertEqual(self.invoke(args, b"private-task"), (2, []))
        self.client.assert_not_called()

    def test_invalid_stdin_is_rejected_before_first_dispatch(self):
        for data in (
            b"", b" \r\n", b"private-task\n\xff", b"private-task\x00", b"x\n" * 51,
            b"private-task\n" + b"x" * 4001, b"\n" * (1024 * 1024 + 1),
        ):
            with self.subTest(length=len(data)):
                self.assertEqual(self.invoke(self.local, data), (2, []))
        self.client.assert_not_called()

    def test_maximum_utf8_character_count(self):
        self.client.return_value.ask.return_value = "ok"
        code, events = self.invoke(self.local, ("中" * 4000).encode("utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(events[-1]["done"], 1)
