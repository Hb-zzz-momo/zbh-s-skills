---
name: opencli-usage
description: Discover and invoke OpenCLI capabilities for websites and Chrome. Find commands, inspect schemas, interpret results and choose browser or adapter tools.
allowed-tools: Bash(opencli:*), Read
---

# OpenCLI

## 版本选择

先用本次实际入口的 `--version` 和子命令 `--help` 核对语法。以下示例中 `opencli` 代表已验证的 2.2 入口。Windows 上若桌面程序仍绑定 1.x，保留原启动器。可按本机已安装位置直接使用独立版本，不修改 PATH 或默认浏览器。

```powershell
$OpenCli = 'D:\CodexToolchains\opencli\2.2.0\node_modules\.bin\opencli.cmd'
& $OpenCli --version
& $OpenCli list --site wikipedia --limit 2
```

路径不存在时先找本机可用版本。2.2.0 需要 Node.js >=20.18.1。接入浏览器前按当前命令帮助核对扩展和连接。若只安装 1.8.6，`opencli list -f json` 返回数组，页面状态用 `opencli browser <session> state`。不要把两版的会话参数、错误输出或分页行为混用。2.2 的目录只给精简字段，应再读目标帮助。旧版站点地图仅作本地资料。

2.2 的浏览器任务先只读检查 `daemon status` 和 `profile list`。若 `stale` 为真，先改用与后台匹配的现有入口。多配置环境中 `profileRequired` 为真时，顶层 `extensionConnected: false` 不能证明所有扩展断开。核对各配置连接状态，仅对已确认的目标使用本次命令支持的 `--profile`。不自行切换默认配置、重启共享服务或终止现有会话。

按任务授权选择只读或写入操作。不要自动登录、配对或发布。浏览器由其他插件控制时遵守其会话边界。来源为 [OpenCLI 2.2.0](https://github.com/jackwener/OpenCLI/releases/tag/v2.2.0)，下列说明按本机实测调整。

OpenCLI exposes reusable website adapters and direct Chrome tools to agents.

```sh
opencli list                           # every registered command, paginated
opencli list <query>                   # one positional: filters command names/descriptions
opencli list --site wikipedia --limit 2  # one site's adapters
opencli wikipedia search --help -f json   # exact args for one command
```

`list` takes at most one positional query — it has no `search` subcommand, and a
second positional fails with `commander.excessArguments`. The query matches command
names and descriptions (whitespace inside one quoted query is AND-ed); `--site <site>`
restricts results to one adapter site. Results are compact and paginated:
`{ok:true,data:{commands,total,nextOffset?}}`. Pass `--offset <nextOffset>` to continue.
Inspect exact inputs using command help. Do not hard-code the adapter catalog or dump
all commands into context.

## Results

Commands default to JSON: `{ok:true,data:...}`. Failures produce a nonzero exit
code and `{ok:false,error:{code,message,hint?,...}}` on stdout. Logs use stderr.
Explicit `-f table|yaml|csv|md|plain` exports are available where command help lists
them. Help, version, completion and explicit plain exports retain their own formats.
Browser follow modes stream one JSON envelope per line.

Use error codes and supplied candidates/keys to recover. Unknown write outcomes
require inspecting state before repeating an action. An empty successful result
is distinct from an execution failure.

## Browser

```sh
opencli browser open https://example.com --session research
opencli browser state --session research
opencli browser finish --handoff --session research
```

Page commands use `--session`; native Chrome methods need no session. `--profile`
selects a connected Chrome profile. `profile list` discovers profiles and
`profile use <name>` selects the default. Use `doctor` for connection diagnosis.
See `opencli-browser` for authorized interactions and session handling.

## Adapters and installation

```sh
opencli adapter init example/search
opencli adapter check example/search
opencli adapter test example/search --args '{"query":"hello"}'
opencli adapter status
```

See `opencli-adapter-author` for implementation. `adapter eject` makes an official
site editable locally; `adapter reset` removes that local override. Adapter tests
execute real commands and can perform writes.

`auth status` reports website login facts; `auth refresh` touches sessions.
`daemon status|restart|stop` manages the bridge process. Read help for the selected
capability.

Bundled skill content is available through `skills list` and
`skills read opencli-browser -f plain` (omit `-f plain` for JSON).
