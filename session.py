"""The desktop controller. No Tk dependency or persistent storage."""

from threading import Event
from time import monotonic

from engine import RequestError, run_batch
from provider import LocalClient, PORTS, valid_model_id

VERSION = "0.2.0"
DEMO_MODELS = ["relay-primary", "relay-backup"]
EXAMPLES = ["用一句话解释什么是开源", "给第一次反馈问题的人两条建议"]


def prepare(raw, models, limit, port):
    tasks = [line.strip() for line in raw.splitlines() if line.strip()]
    if not 1 <= len(tasks) <= 50 or any(len(t) > 4000 or "\x00" in t for t in tasks):
        raise ValueError("请填写 1–50 行任务，每行最多 4000 个字符。")
    if port is not None and (type(port) is not int or port not in PORTS):
        raise ValueError("请选择本机端口。")
    if not 1 <= len(models) <= 3 or not models[0].strip():
        raise ValueError("请先选择主模型，或输入它的名称。")
    selected = [name.strip() for name in models if name.strip()]
    if not all(valid_model_id(name) for name in selected):
        raise ValueError("模型名无效，请读取本机模型列表后选择。")
    if len(set(selected)) != len(selected):
        raise ValueError("备用模型不能与已选模型相同。")
    if not str(limit).isascii() or not str(limit).isdigit() or len(str(limit)) > 2 or not 1 <= int(limit) <= 50:
        raise ValueError("请求上限应为 1–50 的整数。")
    return tasks, selected, int(limit)


class Session:
    def __init__(self, port=None, discover=False):
        self.stopped = Event()
        self.client = LocalClient(port, 5 if discover else 60) if port is not None else None
        self.calls = 0

    def stop(self):
        self.stopped.set()
        if self.client:
            self.client.cancel()

    def _demo(self, model, task):
        self.calls += 1
        if self.stopped.wait(0.42):
            raise RequestError("已停止")
        if self.calls == 1:
            raise RequestError("模拟主模型繁忙，尝试下一模型")
        examples = {
            EXAMPLES[0]: "开源让大家可以按许可证阅读、修改和分享代码。",
            EXAMPLES[1]: "写清楚复现步骤，对比预期和实际结果。分享截图前先遮住隐私。",
        }
        return "【演示】" + examples.get(task, "任务已通过调度流程。离线演示不会生成真实回答。")

    def run(self, tasks, models, limit, emit):
        start = monotonic()
        result = run_batch(tasks, models, limit, self.client.ask if self.client else self._demo,
                           emit, self.stopped.is_set)
        return dict(result, version=VERSION, mode="local" if self.client else "demo",
                    limit=limit, elapsed_ms=round((monotonic() - start) * 1000))
