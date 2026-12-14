"""Sequential fallback scheduling. Adapters provide I/O and cancellation."""

from collections.abc import Callable


class RequestError(Exception):
    """An adapter failure whose message is safe to display to the user."""


def _items(value: list[str], maximum: int, label: str) -> list[str]:
    if not isinstance(value, list) or not 1 <= len(value) <= maximum:
        raise ValueError(f"{label}数量应为 1 到 {maximum}")
    if any(not isinstance(item, str) or not item.strip() for item in value):
        raise ValueError(f"{label}必须是非空文本")
    return [item.strip() for item in value]


def run_batch(
    tasks: list[str],
    models: list[str],
    limit: int,
    request: Callable[[str, str], str],
    emit: Callable[[dict], None],
    stopped: Callable[[], bool],
) -> dict:
    """Run tasks in order, starting each one with the first model.

    Every dispatched attempt consumes one slot. Only tasks that exhausted all
    models count as failed. An interrupted task and the rest of the queue count
    as skipped. A stop during a blocking call discards its eventual result.
    """
    tasks = _items(tasks, 50, "任务")
    models = _items(models, 3, "模型")
    if len(set(models)) != len(models):
        raise ValueError("模型名称不能重复")
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError("请求上限应为 1 到 50 的整数")

    used = done = failed = 0
    total = len(tasks)

    def finish(status: str) -> dict:
        for index in range(done + failed + 1, total + 1):
            emit({"type": "skipped", "index": index, "reason": status})
        return {
            "status": status,
            "used": used,
            "done": done,
            "total": total,
            "failed": failed,
            "skipped": total - done - failed,
        }

    for index, task in enumerate(tasks, 1):
        for model in models:
            if stopped():
                return finish("stopped")
            if used >= limit:
                return finish("limit")

            used += 1
            event = {"index": index, "model": model}
            emit({"type": "attempt", **event, "used": used})
            try:
                text = request(model, task)
                if not isinstance(text, str) or not text.strip():
                    raise RequestError("模型未返回有效文本")
            except RequestError as error:
                message = str(error) or "模型请求失败"
            except Exception:
                # Transport exceptions can contain URLs, prompts or secrets.
                message = "模型请求失败，请检查本地服务"
            else:
                if stopped():
                    return finish("stopped")
                done += 1
                emit({"type": "success", **event, "text": text})
                break

            if stopped():
                return finish("stopped")
            emit({"type": "error", **event, "message": message})
        else:
            failed += 1

    return finish("completed")
