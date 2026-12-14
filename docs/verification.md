# 0.2.0 测试记录 / Verification

开发环境为 Linux。下列检测不需要 API 密钥、模型权重或商业订阅。模拟服务只在测试进程中临时监听本机随机端口。

| 检测 | 结果 |
| --- | --- |
| Python 3.12 与 3.13，各运行 29 项测试 | 通过，包括调度、超时、取消、格式校验、HTTP 错误、命令行和统计字段 |
| Python 3.13 + Tk 桌面联调 | 通过。临时本机服务返回模型列表，主模型返回 HTTP 503，备用模型回复，导出的统计不含测试文本和模型名 |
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

A passing mock test proves the fallback path works against a controlled HTTP service. Real model compatibility, performance and cost remain unverified.

## Windows 复核

在包含空格和中文的文件夹里运行 Start.cmd。确认示例任务两项成功、一次故障、三次尝试。用本机可信模型试一条无敏感内容的简短请求，记录系统、模型服务版本、端口和统计。只提供已脱敏的错误信息。

The GitHub workflow is configured to check Windows and Linux. After passing checks, a push to public main or a manual build request can create an unsigned Windows x64 test artifact. It is not a signed release. Extract the full folder before running Relay.exe.

## Windows 回归检查

[首轮 Windows 测试](https://github.com/yqi592690-gif/relay-local/actions/runs/49183695056)在等待响应时取消请求，未能在 2 秒内退出。修复后在读取层检查取消信号，保留原来的 2 秒断言。增加了 350 毫秒无数据后恢复的场景，确保短时无响应不会被当作超时。

[Beta 1](https://github.com/yqi592690-gif/relay-local/releases/tag/v0.2.0-beta.1) · [修复提交](https://github.com/yqi592690-gif/relay-local/commit/d18602a7df6c4c403804fd131142d14abf287805)

Windows ZIP SHA-256 `d665e4eca1a0e6ee89717b859ad3233a7c313809dabb99f3c934c133d0e9ab23`
