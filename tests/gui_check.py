"""Run directly from the project root with python -m tests.gui_check (display required)."""

import json
from pathlib import Path
import tempfile
import time
import tkinter as tk
from unittest.mock import patch

from provider import LocalClient
from relay import Desktop
from session import Session
from tests.test_provider import ProviderTest
import unittest


class DesktopHTTP(unittest.TestCase):
    def test_retry_keeps_only_unfinished_lines_and_duplicate_positions(self):
        fixture = ProviderTest()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        server = fixture.server
        server.responses.extend([
            (200, {"choices": [{"message": {"content": "first"}}]}),
            (200, {"choices": [{"message": {"content": "second"}}]}),
            (200, {"choices": [{"message": {"content": "third"}}]}),
        ])
        root = tk.Tk()
        app = Desktop(root)
        self.addCleanup(app.close)

        def wait():
            deadline = time.monotonic() + 6
            while app.active:
                root.update()
                self.assertLess(time.monotonic(), deadline)
                time.sleep(0.02)

        def test_client(port, timeout):
            with patch("provider.PORTS", (server.server_port,)):
                return LocalClient(server.server_port, timeout)

        with patch("session.LocalClient", side_effect=test_client):
            app.local_btn.invoke()
            app.models[0].set("only")
            app.tasks.delete("1.0", "end")
            app.tasks.insert("1.0", "repeat\nrepeat\nthird")
            app.limit.set("1")
            app.start.invoke()
            wait()
            self.assertEqual(app.summary["done"], 1)
            self.assertEqual(app.retry["state"], "normal")
            app.limit.set("2")
            app.retry.invoke()
            wait()

        requests = [json.loads(body)["messages"][0]["content"]
                    for method, path, headers, body in server.requests if method == "POST"]
        self.assertEqual(requests, ["repeat", "repeat", "third"])
        self.assertEqual(app.summary["done"], 2)
        self.assertEqual(app.retry["state"], "disabled")
        log = app.log.get("1.0", "end")
        self.assertIn("02   →", log)
        self.assertIn("03   →", log)

    def test_refresh_never_promotes_a_backup(self):
        root = tk.Tk()
        app = Desktop(root)
        self.addCleanup(app.close)
        app.local_btn.invoke()

        def refresh(*names):
            app.active = Session()
            app.handle("models", list(names))
            return [box.get() for box in app.models]

        self.assertEqual(refresh("first", "backup"), ["first", "", ""])
        app.models[1].set("backup")
        self.assertEqual(refresh("backup", "first"), ["first", "backup", ""])
        self.assertEqual(refresh("backup"), ["", "backup", ""])
        self.assertIn("主模型", app.footer.cget("text"))
        app.local_btn.invoke()
        self.assertEqual(refresh("backup", "other"), ["", "backup", ""])
        with patch.object(app, "launch") as launch:
            app.start.invoke()
            launch.assert_not_called()
            self.assertIsNone(app.active)
        self.assertEqual(refresh(), ["", "", ""])
        self.assertEqual(refresh("other"), ["", "", ""])
        app.models[0].set("other")
        app.models[2].set("gone")
        self.assertEqual(refresh("other"), ["other", "", ""])
        self.assertIn("备用模型", app.footer.cget("text"))
        app.reset_names()
        app.models[1].set("manual")
        self.assertEqual(refresh("manual"), ["", "manual", ""])
        app.reset_names()
        self.assertEqual(refresh("new"), ["new", "", ""])

    def test_real_http_and_export(self):
        fixture = ProviderTest()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        server = fixture.server
        server.responses.extend([
            (200, {"data": [{"id": "first"}, {"id": "backup"}]}),
            (503, b"secret trace"),
            (200, {"choices": [{"message": {"content": "secret reply"}}]})
        ])
        root = tk.Tk()
        errors = []
        root.report_callback_exception = lambda *args: errors.append(args)
        app = Desktop(root)
        self.addCleanup(app.close)

        def wait():
            deadline = time.monotonic() + 6
            while app.active:
                root.update()
                self.assertLess(time.monotonic(), deadline)
                time.sleep(0.02)
            self.assertFalse(errors)

        def test_client(port, timeout):
            with patch("provider.PORTS", (server.server_port,)):
                return LocalClient(server.server_port, timeout)

        with patch("session.LocalClient", side_effect=test_client):
            app.local_btn.invoke()
            app.fetch.invoke()
            wait()
            self.assertEqual(app.models[0].get(), "first")
            app.models[1].set("backup")
            app.tasks.delete("1.0", "end")
            app.tasks.insert("1.0", "secret input")
            app.start.invoke()
            wait()
        self.assertEqual([x[0] for x in server.requests], ["GET", "POST", "POST"])
        self.assertEqual(app.summary["used"], 2)
        self.assertEqual(app.summary["done"], 1)
        self.assertIn("secret reply", app.log.get("1.0", "end"))
        self.assertNotIn("secret trace", app.log.get("1.0", "end"))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "统计 report.json"
            original = b'{"done": 42}'
            path.write_bytes(original)

            def fail_write(summary, output, **kwargs):
                output.write('{"done":')
                raise OSError("disk full")

            for failure in (patch("relay.json.dump", side_effect=fail_write),
                            patch("relay.os.fsync", side_effect=OSError("flush failed")),
                            patch("relay.os.replace", side_effect=PermissionError("locked"))):
                with patch("relay.filedialog.asksaveasfilename", return_value=str(path)), failure:
                    app.export.invoke()
                self.assertFalse(errors)
                self.assertIn("无法保存", app.footer.cget("text"))
                self.assertEqual(path.read_bytes(), original)
                self.assertEqual(list(path.parent.iterdir()), [path])

            with patch("relay.filedialog.asksaveasfilename", return_value=str(path)):
                app.export.invoke()
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), app.summary)
            path = Path(directory) / "new.json"
            with patch("relay.filedialog.asksaveasfilename", return_value=str(path)):
                app.export.invoke()
            self.assertFalse(errors)
            text = path.read_text(encoding="utf-8")
            self.assertEqual(json.loads(text), app.summary)
            for private in ("secret", "first", "backup"):
                self.assertNotIn(private, text)


if __name__ == "__main__":
    unittest.main(defaultTest="DesktopHTTP")

