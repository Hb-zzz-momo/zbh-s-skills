# 怎样核对原要求和最终结果

先从原文确定“什么算完成”，再选工具。这里的记录供执行者与评审使用。简单问答、翻译或只要一个数的任务在回答前直接核对，不生成文件，不往指定格式后面加说明。已有领域清单能固定原始范围、反例、版本和实际结果时直接复用。

## 1. 哪些要求会改变验收结果

多项硬要求、交接或高影响任务，先在原始材料中标明每项要求的出处、通过条件和核对动作。写清哪些是自行选的手段。选一个最可能让结论失效的条件，提前确定错误例子和相邻正常例子的预期表现。

例如要计算全体有效申请的通过率，示范一条申请只是讲法。若四条有效申请中三条通过、一条待办，按已处理数做分母会得到 100%。加入待办后预期应为 75%。先核对分母定义，再做表或写程序。若原文只要求演示一条申请，就不要擅自扩成全量统计。

## 2. 如何在执行和交接前留住原要求

无现成等效检查时，使用[目标检查脚本](../scripts/goal_check.py)。下面命令在 `skill-readiness-zh` 目录运行，`$dir` 指向任务已有的核对目录。正式交付物另有目录时可给 `verify` 加 `--root`。把下面的例子换成真实原文及预期，保存为该核对目录的 `goals.json`。

```json
{
  "goal": "按全部有效申请计算通过率",
  "assumption": "只统计已处理记录也能得到相同比率",
  "probe": "三条已批再加入一条待办，对比加入前后的比率",
  "requirements": [
    {"id":"rate","source":"业务说明第 2 条，待办计入有效申请","criterion":"独立复算 3/4 并核对输出","file":"result.json","json_equal":{"rate":0.75}}
  ]
}
```

```powershell
$check = "scripts/goal_check.py"
python $check plan "$dir/goals.json"
```

看到 `PLANNED` 后，在已有任务记录或评审交接中单独保留输出的 `goals_sha256`。这是该版本文件的指纹。续做时传递原文位置、指纹、负责项和未决项，交付时从原记录读取 `$expected`，禁止从待验文件重新生成预期值。也可在已有 `skill_readiness.py check` 命令上附加 `--goal-plan` 及续做时的 `--expect-goals`。`READY` 只代表依赖符合所选范围。

每条必需条件应有独立 `id`、原文定位 `source`、可观察的 `criterion` 和相对路径 `file`。可选的 `json_equal` 比较完整 JSON 值及类型，`exact_text` 严格比较 UTF-8 文本（含换行，仅显式期望空串时允许空文件），`contains` 检查非空字面字符串列表。数值容差、图像表意和真实业务逻辑使用相应领域实测；脚本不执行输入中的代码。测试样例只约束相应测试输入。

## 3. 如何证明检查了最后一版

先按原文逐项实测，记录正反例、结果位置及当前文件指纹。可用 `(Get-FileHash -Algorithm SHA256 -LiteralPath "$dir/result.json").Hash.ToLowerInvariant()` 读取文件指纹。把占位符换成真实值，保存为 `evidence.json`。

```json
{
  "goals_sha256":"先前保留的指纹",
  "probe_result":"三条全批为 1，加入待办后为 0.75，旧算法仍为 1",
  "results":[{"id":"rate","location":"result.json 的 rate","observed":"3/4 与独立计算一致","status":"PASS","sha256":"当前结果文件指纹"}]
}
```

```powershell
python $check verify "$dir/goals.json" --expect $expected --evidence "$dir/evidence.json"
```

- `BLOCK` 或非零退出时查对应项。遗漏则补做、过期则重测，目标变更则从新原文记录原因和受影响项，保留旧版并重新确定预期。不要仅刷新指纹。未解决时保留可交付部分，明确缺口。
- `EVIDENCE_MATCHED` 表示记录与声明的检查一致。`content_checks` 列明实际核过内容的项，`record_only` 只查记录、文件及版本。两者都无法证明最初列全了要求、文字一定属实或外部验收已通过。
- 由独立评审先依据原文还原条件，核对最终实物和反例，再看作者清单。对齐同义编号后，运行 `plan` 或 `verify` 时从独立记录逐项附加 `--require-id`。例如原文另有退款时，传入 `--require-id create --require-id refund`。若原文只要求创建，则只核 `create`。不得从作者清单复制出第二份预期。`independent_ids_checked` 为空表示没有独立编号比对。发现漏项就回到原要求补做。文件指纹仅用于发现版本变化，不能防止同时替换全部记录。

## 4. 怎么复验这套检查

运行 `python scripts/test_goal_check.py` 和 `python scripts/test_skill_readiness.py`。应见 `OK`。若反例也通过，先查预期是否来自被测结果，若正常例误拦，先查是否把示例误设成硬要求。实际任务仍需核对自己的最终结果。
