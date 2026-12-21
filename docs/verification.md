# 0.2.0 测试记录 / Verification

开发环境为 Linux。下列检测不需要 API 密钥、模型权重或商业订阅。模拟服务只在测试进程中临时监听本机随机端口。

| 检测 | 结果 |
| --- | --- |
| Python 3.12 与 3.13，各运行 32 项测试 | 通过，包括调度、超时、取消、格式校验、HTTP 错误、命令行和统计字段 |
| Python 3.13 + Tk 桌面联调 | 通过 3 项检查。临时本机服务验证备用模型、原子导出，以及只重试未完成的重复任务并保留原始行号 |
| Python 3.13 + Tk 桌面启动 | 通过。运行演示、限制为一次、停止、拒绝空模型四个场景 |
| [GitHub Windows x64，Python 3.12](https://github.com/yqi592690-gif/relay-local/actions/runs/49183872366/job/151302848272) | 29 项测试通过，桌面模拟服务联调通过，含中文及空格路径启动成功 |
| [GitHub Linux，Python 3.10](https://github.com/yqi592690-gif/relay-local/actions/runs/49183872366/job/151302848550) | 29 项测试通过 |
| [Windows 便携包](https://github.com/yqi592690-gif/relay-local/actions/runs/49183872366/job/151303012349) | 构建后启动检查通过。公开附件与构建产物 SHA-256 一致 |
| Windows 11 个人设备、真实模型 | 待验证 |

From the project root run the following checks. The last two require a graphical display and Tk.

```sh
python -m unittest discover -s tests -v
python -m tests.gui_check
python relay.py --smoke-test
```

桌面启动检查还会先完成两项任务，再用一次请求上限制造未完成批次，随后提高上限并只重试未完成的两行。测试确认全部成功后按钮自动禁用。停止场景仍单独检查，避免把已取消的后台结果计为成功。

A passing mock test proves the fallback path works against a controlled HTTP service. Real model compatibility, performance and cost remain unverified.

## 源码回归测试 · UTF-8 BOM

Windows Beta 1 遇到以 `EF BB BF` 开头的 JSON 时，可能读不到模型，或把已返回的有效回答当成失败再请求备用模型。使用该版本时，可让本机服务直接输出不带 BOM 的 UTF-8 JSON。

源码测试覆盖模型列表和对话响应。只容许响应开头的一个 UTF-8 BOM，保留回答内部的同一字符。重复 BOM、无效 UTF-8、UTF-16 和 UTF-32 仍应报错。执行 `python -m unittest tests.test_provider`，检查有效回答仅触发一次请求。

The source client accepts one optional UTF-8 BOM before a JSON response. A valid reply must not trigger an extra fallback request. For Windows Beta 1, configure the service to return UTF-8 JSON without a BOM.

## Windows 复核

在包含空格和中文的文件夹里运行 Start.cmd。确认示例任务两项成功、一次故障、三次尝试。用本机可信模型试一条无敏感内容的简短请求，记录系统、模型服务版本、端口和统计。只提供已脱敏的错误信息。

The GitHub workflow is configured to check Windows and Linux. After passing checks, a push to public main or a manual build request can create an unsigned Windows x64 test artifact. It is not a signed release. Extract the full folder before running Relay.exe.

## Windows 回归检查

[首轮 Windows 测试](https://github.com/yqi592690-gif/relay-local/actions/runs/49183695056)在等待响应时取消请求，未能在 2 秒内退出。修复后在读取层检查取消信号，保留原来的 2 秒断言。增加了 350 毫秒无数据后恢复的场景，确保短时无响应不会被当作超时。

[Beta 1](https://github.com/yqi592690-gif/relay-local/releases/tag/v0.2.0-beta.1) · [修复提交](https://github.com/yqi592690-gif/relay-local/commit/d18602a7df6c4c403804fd131142d14abf287805)

Windows ZIP SHA-256 `d665e4eca1a0e6ee89717b859ad3233a7c313809dabb99f3c934c133d0e9ab23`

## 统计导出 / Summary export

Windows Beta 1 用户请另存为新文件，确认新 JSON 可打开后再清理旧统计。源码修复版先在同一目录写完临时文件，关闭后再替换目标。若保存失败，请检查磁盘空间、目录写权限和文件占用。请选择普通文件，避免使用符号链接。

On Windows Beta 1, save to a new filename to protect previous exports. The source regression check in `python -m tests.gui_check` simulates a partial write, a disk sync failure and a locked destination. Each failure must preserve the old file and leave no temporary file. Retrying must produce a readable summary without task text, replies or model names.

