# 0.2.0 测试记录 / Verification

开发环境为 Linux。下列检测不需要 API 密钥、模型权重或商业订阅。模拟服务只在测试进程中临时监听本机随机端口。

| 检测 | 结果 |
| --- | --- |
| Python 3.12 与 3.13，各运行 29 项测试 | 通过，包括调度、超时、取消、格式校验、HTTP 错误、命令行和统计字段 |
| Python 3.13 + Tk 桌面联调 | 通过。临时本机服务返回模型列表，主模型返回 HTTP 503，备用模型回复，导出的统计不含测试文本和模型名 |
| Python 3.13 + Tk 桌面启动 | 通过。运行演示、限制为一次、停止、拒绝空模型四个场景 |
| Windows 11 用户设备、真实模型、Windows 便携包 | 尚未实测。需结合后续构建和用户反馈确认 |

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
