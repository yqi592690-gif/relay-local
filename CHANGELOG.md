# Changes

## 0.2.0 · Desktop preview

- 新增中文桌面窗口和命令行。用标准库直接连接本机服务，避免浏览器跨域配置。
- 新增本机模型列表、最多两级备用模型、取消、超时和无内容统计导出。
- Added a desktop client, JSON Lines CLI, local model discovery, two fallback slots, cancellation and summary export.
- Added automated tests and a Windows packaging workflow.
- 源码版新增“重试未完成”，批次受限、停止或部分失败后只重新排入未成功的行，并保留重复任务的原始行号。

## Earlier prototype

0.1 was an offline-first HTML experiment. The desktop client replaces that experimental entry point.

## Next checks

验证 Windows 便携包与实际模型的兼容性，收集脱敏复现步骤，评估单服务不可用时的跨端口接替。未承诺商业订阅接入或按美元计费。

