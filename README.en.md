# Relay · Local model fallback

[中文](README.md) · [Contributing](CONTRIBUTING.md) · [MIT](LICENSE)

Run a queue of short text tasks against models on a single local endpoint. When the first model fails or sends an empty reply, Relay tries the next one. Each new task starts with the primary model. Version 0.2.0 is a preview with a Chinese desktop interface and a scriptable CLI. No third-party runtime packages are required.

[**Download Windows x64 · 11.8 MB**](https://github.com/yqi592690-gif/relay-local/releases/download/v0.2.0-beta.1/Relay-0.2.0-Windows-x64.zip) · [Release notes and checksum](https://github.com/yqi592690-gif/relay-local/releases/tag/v0.2.0-beta.1) · [Test run](https://github.com/yqi592690-gif/relay-local/actions/runs/49183872366)

![Offline demonstration on Linux showing two completed tasks after one simulated failure](docs/demo.png)

## Try it offline

Extract the entire unsigned Windows preview ZIP and run **Relay.exe**. Keep the `_internal` directory next to it. The CLI examples require the source distribution.

Extract the source ZIP. On Windows with [Python 3.10+ and Tk](https://www.python.org/downloads/windows/), double-click Start.cmd. On other desktops, run `python3 relay.py`. Click **开始演示** (start demo). Expect two completed tasks in three attempts. The failure and replies are simulated. Set the cap to one to see two skipped tasks. **停止** stops dispatch. **导出统计** exports counts, mode, version, status, cap and elapsed time without task text, replies or model names.

## Local service

Select **本机服务**, choose the port, press **读取模型** and check the primary model. Choose up to two distinct backups. Enter a harmless prompt and press **发送到本机**. Each attempted model receives the same input. Use only a trusted server. It may forward or log requests even though Relay connects only to IPv4 loopback.

After a batch reaches its cap, is stopped, or partly fails, adjust the models, port or cap and press **重试未完成** (retry unfinished). Relay keeps only lines that did not succeed in the previous run. Duplicate lines stay separate. A stopped request may already have reached the service, so check the service before retrying it.

**Source version only (after Windows Beta 1).** The desktop suggests the first available model on initial discovery when all slots are empty. Refreshing clears missing models and leaves other selections in their original slots. If the primary disappears, choose a new primary and check the backups before sending.

- Ports 11434, 1234 and 8080 support a single local service. It must accept unauthenticated non-streaming POST /v1/chat/completions with max_tokens set to 512. Discovery uses GET /v1/models. Enter IDs manually if discovery is unavailable. Relay does not follow redirects or manage credentials.
- One batch holds 1–50 nonblank lines of up to 4000 characters each. The attempt cap (1–50) includes failed chat calls and excludes discovery. It cannot guarantee a monetary spending limit.
- A nonempty response counts as success. There is no quality scoring or execution of model output. The desktop shows up to 16000 characters per response. Copy replies before starting another batch. Cancellation cannot undo upstream processing.
- This release does not automate subscription applications. A service outage may affect every model on the selected port.

## CLI (source distribution)

Run from the project directory. Replace A and B with actual model IDs. For the last command use cmd.exe or a POSIX shell with UTF-8 input up to 1 MiB.

```sh
python cli.py --demo
python cli.py --port 11434 --list-models
python cli.py --port 11434 --model A --model B --limit 4 < tasks.txt
```

UTF-8 JSON Lines include model names and replies. Review them before sharing. Batch output ends with a summary. Exit codes are 0 for success, 1 for incomplete work or discovery failure, 2 for invalid input and 130 for interruption.

See [verification](docs/verification.md) for tested environments and [changes](CHANGELOG.md) for development status.

