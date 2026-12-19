"""Exercise the actual TCP/HTTP path against a throwaway loopback server."""

import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import provider
from engine import RequestError, run_batch


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.server.requests.append((self.command, self.path, self.headers, body))
        status, value = self.server.responses.pop(0)
        raw = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Location", "/must-not-follow")
        if not self.server.omit_length:
            self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.server.arrived.set()
        self.server.release.wait(5)
        try:
            self.wfile.write(raw)
        except OSError:
            pass  # Cancellation closes the client before this write.

    do_POST = do_GET


class ProviderTest(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.requests = []
        self.server.responses = []
        self.server.omit_length = False
        self.server.arrived = threading.Event()
        self.server.release = threading.Event()
        self.server.release.set()
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.release.set)
        self.client = self.make_client()

    def make_client(self, timeout=5):
        with patch.object(provider, "PORTS", (self.server.server_port,)):
            return provider.LocalClient(self.server.server_port, timeout)

    def test_configuration(self):
        for port in (11434, 1234, 8080):
            provider.LocalClient(port)
        for port in (80, 1234.0, True, "11434", "server", -1):
            with self.assertRaises(RequestError):
                provider.LocalClient(port)
        for timeout in (0, True, -1, 601, 1.25):
            with self.assertRaises(RequestError):
                provider.LocalClient(1234, timeout)

    def test_models_filter_and_deduplicate(self):
        self.server.responses.extend([
            (200, {"data": [{"id": "qwen:4b"}, {"id": "qwen:4b"}, {"id": "org/name@Q4_K-M"},
                            {"id": "x\ny"}, {"id": []}, {}]}),
            (200, {"data": []}),
        ])
        self.assertEqual(self.client.models(), ["qwen:4b", "org/name@Q4_K-M"])
        self.assertEqual(self.client.models(), [])
        method, path, headers, body = self.server.requests[0]
        self.assertEqual((method, path, body), ("GET", "/v1/models", b""))
        self.assertNotIn("Authorization", headers)

    def test_invalid_inputs_never_sent(self):
        for model in ("", ".hidden", "name\n", "../file", "http://example.com", "x" * 257, []):
            with self.assertRaises(RequestError):
                self.client.ask(model, "hello")
        with self.assertRaises(RequestError):
            self.client.ask("ok", "  ")
        self.assertFalse(self.server.requests)

    def test_batch_uses_backup_and_preserves_payload(self):
        self.server.responses.extend([
            (503, b"private server traceback"),
            (200, {"choices": [{"message": {"content": "好"}}]}),
        ])
        events = []
        result = run_batch(["早安"], ["one", "two"], 2, self.client.ask, events.append, lambda: False)
        self.assertEqual((result["used"], result["done"]), (2, 1))
        self.assertNotIn("private", str(events))
        self.assertIn("503", str(events))
        self.assertEqual(events[-1]["text"], "好")
        method, path, headers, body = self.server.requests[-1]
        self.assertEqual((method, path), ("POST", "/v1/chat/completions"))
        self.assertNotIn("Authorization", headers)
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertEqual(json.loads(body), {"model": "two", "messages": [{"role": "user", "content": "早安"}],
                                            "stream": False, "max_tokens": 512})

    def test_model_list_with_utf8_bom(self):
        raw = '{"data":[{"id":"local:1"}]}'.encode("utf-8-sig")
        self.server.responses.append((200, raw))
        self.assertEqual(self.client.models(), ["local:1"])

    def test_utf8_bom_does_not_trigger_an_extra_attempt(self):
        answer = "\ufeff中文🌙"
        raw = json.dumps({"choices": [{"message": {"content": answer}}]},
                         ensure_ascii=False).encode("utf-8-sig")
        self.server.responses.extend([(200, raw), (503, b"unexpected retry")])
        events = []
        result = run_batch(["test"], ["A", "B"], 2, self.client.ask, events.append, lambda: False)
        self.assertEqual(len(self.server.requests), 1)
        self.assertEqual((result["done"], result["used"]), (1, 1))
        self.assertEqual(events[-1]["text"], answer)

    def test_bom_does_not_allow_other_encodings_or_malformed_data(self):
        valid = '{"data":[]}'
        for raw in (valid.encode("utf-16"), valid.encode("utf-32"),
                    ("\ufeff" + valid).encode("utf-8-sig"), b'\xef\xbb\xbf{"data":[],"bad":"\xff"}'):
            self.server.responses.append((200, raw))
            with self.assertRaisesRegex(RequestError, "JSON"):
                self.client.models()

    def test_redirect_and_malformed_response(self):
        for response in ((307, b"private"), (200, b"<html>private"), (200, {"error": "private"}),
                         (200, []), (200, {"choices": [{"message": {"content": ""}}]})):
            self.server.responses.append(response)
            with self.assertRaises(RequestError) as exc:
                self.client.ask("a", "private")
            self.assertNotIn("private", str(exc.exception))
        self.assertEqual(len(self.server.requests), 5)

    def test_too_large_even_without_content_length(self):
        for self.server.omit_length in (False, True):
            self.server.responses.append((200, b"x" * (provider.MAX_BYTES + 1)))
            with self.assertRaisesRegex(RequestError, "2 MiB"):
                self.client.models()

    def test_cancellation_and_busy_state(self):
        self.server.responses.append((200, {"data": []}))
        self.server.release.clear()
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(self.client.models)
            self.assertTrue(self.server.arrived.wait(2))
            with self.assertRaisesRegex(RequestError, "等待"):
                self.client.models()
            self.client.cancel()
            with self.assertRaisesRegex(RequestError, "停止"):
                future.result(2)
        with self.assertRaisesRegex(RequestError, "停止"):
            self.client.ask("a", "no")
        self.assertEqual(len(self.server.requests), 1)

    def test_idle_intervals_do_not_break_a_valid_response(self):
        self.server.responses.append((200, {"data": [{"id": "late"}]}))
        self.server.release.clear()
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(self.client.models)
            self.assertTrue(self.server.arrived.wait(2))
            self.assertFalse(self.server.release.wait(0.35))
            self.server.release.set()
            self.assertEqual(future.result(2), ["late"])

    def test_timeout(self):
        self.server.responses.append((200, {"data": []}))
        self.server.release.clear()
        with self.assertRaisesRegex(RequestError, "超时"):
            self.make_client(timeout=1).models()


if __name__ == "__main__":
    unittest.main()
