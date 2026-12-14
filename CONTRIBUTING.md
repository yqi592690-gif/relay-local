# 参与 Relay / Contributing

欢迎用中文或英文反馈。请先用不含隐私的短句复现，注明操作系统、Relay 版本、运行方式、步骤、预期与实际结果。请勿发布真实任务、完整日志、密钥、个人路径、截图中的用户名或模型回答。可以先检查「导出统计」的 JSON，再决定是否分享。

For a code change, keep the patch focused and add a regression test. Run the checks in [verification](docs/verification.md). Explain the impact on fallback, cancellation and privacy. Use mock services. Never commit credentials, prompts from real users, private logs or local environments.

发现敏感信息暴露时，请勿在公开 issue 中粘贴内容。若仓库启用了私密安全报告，请使用该入口。否则先用无敏感信息的描述联系维护者。
