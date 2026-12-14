"""Run directly from the project root with python -m tests.gui_check (display required)."""

import json
from pathlib import Path
import tempfile
import time
import tkinter as tk
from unittest.mock import patch

from provider import LocalClient
from relay import Desktop
from tests.test_provider import ProviderTest
import unittest


class DesktopHTTP(unittest.TestCase):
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
        self.addCleanup(root.destroy)
        errors = []
        root.report_callback_exception = lambda *args: errors.append(args)
        app = Desktop(root)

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
            path = Path(directory) / "summary.json"
            with patch("relay.filedialog.asksaveasfilename", return_value=str(path)):
                app.export.invoke()
            text = path.read_text(encoding="utf-8")
            self.assertEqual(json.loads(text), app.summary)
            for private in ("secret", "first", "backup"):
                self.assertNotIn(private, text)


if __name__ == "__main__":
    unittest.main(defaultTest="DesktopHTTP")
