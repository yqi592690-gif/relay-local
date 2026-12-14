"""Relay CLI. Run python cli.py --help for usage and exit codes."""

import argparse
import json
import sys

from engine import RequestError, run_batch
from provider import LocalClient, PORTS, valid_model_id


def _parse(argv):
    parser = argparse.ArgumentParser(
        description=(
            "Relay | Output UTF-8 JSON Lines, including model replies. "
            "Local batches read UTF-8 stdin, one task per nonblank line "
            "(1-50 tasks, up to 4000 characters each, 1 MiB input)."
        ),
        epilog=(
            "Exit codes: 0 success, 1 incomplete batch or discovery failure, "
            "2 invalid input, 130 interrupted."
        ),
        allow_abbrev=False,
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--demo", action="store_true", help="Offline sample with one failure")
    group.add_argument("--port", type=int, choices=PORTS, help="Trusted service on 127.0.0.1")
    parser.add_argument("--list-models", action="store_true", help="List local model IDs and exit")
    parser.add_argument("--model", action="append", help="Local model ID, repeat in fallback order")
    parser.add_argument("--limit", type=int, help="Attempt cap, including failures (1-50, default 3)")
    args = parser.parse_args(argv)
    if args.demo and (args.model or args.list_models):
        parser.error("--demo cannot use local model options")
    if args.list_models and (args.model or args.limit is not None):
        parser.error("--list-models cannot run tasks")
    if args.limit is None:
        args.limit = 3
    if not 1 <= args.limit <= 50:
        parser.error("--limit must be between 1 and 50")
    if not args.demo and not args.list_models:
        if not args.model or len(args.model) > 3 or len(set(args.model)) != len(args.model):
            parser.error("provide 1-3 distinct --model IDs")
        if not all(valid_model_id(name) for name in args.model):
            parser.error("invalid model ID")
        try:
            raw = sys.stdin.buffer.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                parser.error("input exceeds 1 MiB")
            lines = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
        except (UnicodeError, OSError):
            parser.error("stdin must be readable UTF-8")
        args.tasks = [line for line in lines.split("\n") if line.strip()]
        if not 1 <= len(args.tasks) <= 50:
            parser.error("provide 1-50 nonblank lines of input")
        if any(len(task) > 4000 or "\0" in task for task in args.tasks):
            parser.error("tasks must contain at most 4000 characters and no NUL")
    return args


def _emit(event):
    # Bypass platform-specific stdout encodings, including redirected Windows I/O.
    line = json.dumps(event, ensure_ascii=False, separators=(",", ":"))
    sys.stdout.buffer.write((line + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()


def main(argv=None) -> int:
    args = _parse(argv)
    if args.demo:
        models = ["model-a", "model-b"]
        tasks = ["解释开源", "列出测试建议"]
        first = True

        def request(model, task):
            nonlocal first
            if first:
                first = False
                raise RequestError("模拟服务不可用")
            return "模拟成功（未调用模型）"
    else:
        client = LocalClient(args.port)
        if args.list_models:
            try:
                _emit({"type": "models", "models": client.models()})
            except RequestError as error:
                _emit({"type": "error", "message": str(error)})
                return 1
            return 0
        models, tasks, request = args.model, args.tasks, client.ask

    summary = run_batch(tasks, models, args.limit, request, _emit, lambda: False)
    _emit({"type": "summary", **summary})
    return 0 if summary["done"] == summary["total"] else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
