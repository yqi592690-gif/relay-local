"""Serial client for a trusted, local OpenAI-compatible HTTP service.

Relay only connects to IPv4 loopback. A local service can still relay data
elsewhere. Cancellation interrupts local I/O but cannot undo upstream work.
Create a fresh client for the next batch after calling cancel().
"""

import http.client
import json
import re
import socket
import threading
import time
from contextlib import suppress

from engine import RequestError


PORTS = (11434, 1234, 8080)
MAX_BYTES = 2 * 1024 * 1024
_ID = re.compile(r"[a-zA-Z0-9_][a-zA-Z0-9_@:+.-]*(?:/[a-zA-Z0-9_][a-zA-Z0-9_@:+.-]*)*")


def valid_model_id(value: object) -> bool:
    """Accept common names, namespace/model and model:tag identifiers."""
    return isinstance(value, str) and len(value) <= 256 and bool(_ID.fullmatch(value))


def _shutdown(sock: socket.socket) -> None:
    # HTTPResponse can own the socket after HTTPConnection has detached it.
    with suppress(OSError):
        sock.shutdown(socket.SHUT_RDWR)


class LocalClient:
    def __init__(self, port: int, timeout: int = 60):
        if type(port) is not int or port not in PORTS:
            raise RequestError("请选择支持的本机端口。")
        if type(timeout) is not int or not 1 <= timeout <= 600:
            raise RequestError("超时时间应为 1 到 600 秒的整数。")
        self._port = port
        self._timeout = timeout
        self._busy = threading.Lock()
        self._lock = threading.Lock()
        self._cancelled = False
        self._active: socket.socket | None = None

    def cancel(self) -> None:
        with self._lock:
            self._cancelled = True
            if self._active is not None:
                _shutdown(self._active)

    def models(self) -> list[str]:
        result = self._request("/v1/models")
        items = result.get("data")
        if not isinstance(items, list):
            raise RequestError("本机服务返回的模型列表格式不兼容。")
        names = dict.fromkeys(
            item["id"] for item in items
            if isinstance(item, dict) and valid_model_id(item.get("id"))
        )
        if items and not names:
            raise RequestError("模型列表中没有可用的模型名称。")
        return list(names)

    def ask(self, model: str, task: str) -> str:
        if not valid_model_id(model):
            raise RequestError("模型名称无效，请从本机模型列表选择。")
        if not isinstance(task, str) or not task.strip():
            raise RequestError("请输入任务内容。")
        result = self._request("/v1/chat/completions", {
            "model": model,
            "messages": [{"role": "user", "content": task}],
            "stream": False,
            "max_tokens": 512,
        })
        try:
            content = result["choices"][0]["message"]["content"]
        except (KeyError, TypeError, IndexError):
            raise RequestError("本机服务返回的对话格式不兼容。") from None
        if not isinstance(content, str) or not content.strip() or "\x00" in content:
            raise RequestError("本机模型未返回可用文本。")
        try:
            content.encode("utf-8")
        except UnicodeError:
            raise RequestError("本机模型返回的文本编码无效。") from None
        return content

    def _request(self, path: str, payload: dict | None = None) -> dict:
        if not self._busy.acquire(blocking=False):
            raise RequestError("请等待上一次请求结束。")
        conn = http.client.HTTPConnection("127.0.0.1", self._port, timeout=self._timeout)
        timer = None
        expired = threading.Event()
        try:
            with self._lock:
                if self._cancelled:
                    raise RequestError("请求已停止。")
            deadline = time.monotonic() + self._timeout
            conn.connect()
            sock = conn.sock
            with self._lock:
                if self._cancelled:
                    raise RequestError("请求已停止。")
                self._active = sock

            # A socket timeout alone would allow a slow trickle to block a batch.
            def expire():
                expired.set()
                _shutdown(sock)

            timer = threading.Timer(deadline - time.monotonic(), expire)
            timer.daemon = True
            timer.start()
            if payload is None:
                conn.request("GET", path)
            else:
                conn.request("POST", path, json.dumps(payload).encode("utf-8"),
                             {"Content-Type": "application/json"})
            with conn.getresponse() as response:
                if not 200 <= response.status < 300:
                    raise RequestError(f"本机服务返回 HTTP {response.status}，请检查端口和模型。")
                expected = response.length
                if expected is not None and expected > MAX_BYTES:
                    raise RequestError("本机服务返回的数据超过 2 MiB。")
                raw = response.read(MAX_BYTES + 1)
                if len(raw) > MAX_BYTES:
                    raise RequestError("本机服务返回的数据超过 2 MiB。")
                if expected is not None and len(raw) != expected:
                    raise RequestError("本机服务返回的数据不完整。")
            result = json.loads(raw.decode("utf-8"))
            if not isinstance(result, dict):
                raise RequestError("本机服务返回的数据格式不兼容。")
            return result
        except TimeoutError:
            raise RequestError("本机请求超时。") from None
        except (OSError, http.client.HTTPException):
            raise RequestError("无法与本机服务通信，请检查服务和端口。") from None
        except (ValueError, RecursionError):
            raise RequestError("本机服务未返回有效的 JSON。") from None
        finally:
            if timer is not None:
                timer.cancel()
            with self._lock:
                self._active = None
                cancelled = self._cancelled
            conn.close()
            self._busy.release()
            if cancelled:
                raise RequestError("请求已停止。") from None
            if expired.is_set():
                raise RequestError("本机请求超时。") from None
