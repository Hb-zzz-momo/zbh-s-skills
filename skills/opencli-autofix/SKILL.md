---
name: opencli-autofix
description: Diagnose failed OpenCLI commands and repair an authorized local adapter after distinguishing syntax, session, access and data errors. Respect uncertain writes and do not publish automatically.
allowed-tools: Bash(opencli:*), Read, Edit, Write
---

# OpenCLI adapter recovery

本机按 [版本选择](../opencli-usage/SKILL.md#版本选择) 确认实际程序。以下 2.2 命令仅用于已授权的独立 OpenCLI 任务；不要接管由其他插件控制的浏览器。写入结果不明先查回执，禁止自动重发。


## 先确认失败类型

1. 核对 `opencli --version`、`opencli list --site <site>` 和目标帮助。命令不存在或参数不兼容时先纠正版本。连接异常看 `doctor`，登录、权限、限流、验证码问题停止相关操作，不改适配器绕过。
2. 2.2.0 默认在标准输出返回 JSON，分别读取退出码、`ok`、`error.code`、`error.message` 及可选的 `hint`、`outcome`。标准错误单独作诊断。1.x 按原版格式处理。空结果先比对输入、分页及预期，不能直接断定适配器损坏。
3. 写入超时、断连或返回 `outcome: unknown` 时，先查目标系统的状态或回执。未经确认不得重放、自动切换写入方式或重复提交。只对确定只读的请求按需使用受支持的 `--trace retain-on-failure`，优先复用已有记录，不在日志或仓库中留认证信息。

## 限定修复及复验

- 从帮助、已授权的页面状态、公开接口约定或脱敏样例重现差异。只改当前任务允许的本地源文件。用 `opencli adapter status` 辨认覆盖项，禁止直接改安装包、重置既有覆盖或改无关站点。
- 用 `opencli adapter check <site>/<command>` 先查定义。再用离线样例覆盖正常、空结果、分页与异常。只有确认命令实际效果和授权后才执行 `adapter test`，该命令可能真实写入。禁止放宽断言掩盖回归。
- 同类问题最多三轮，反复失败时保留证据和阻断原因。若需上报，先起草脱敏复现步骤、预期与实际结果，未获明确授权不创建 issue 或外发日志。
