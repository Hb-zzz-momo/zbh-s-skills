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

执行者将首次 `PLANNED` 输出作为原有开工记录保留。清单目录下的 `intake.json` 可直接用该输出，含 `goals_sha256` 和 `scope`（完整编号列表），兼容已有的 `goals` 指纹字段。不要用重定向覆盖原记录，不从待验稿重算预期。已有其他等效记录时直接取其指纹作为 `$expected`，无需再造一份。

`plan`、`before`、`sample`、`verify` 和 `check --goal-plan` 可指向同一任务目录或清单文件，自动核对同目录开工记录。已保存指纹时可省略下文的 `--expect` 或 `--expect-goals`，同时提供时必须一致。`verify` 未指定清单时只取 `--evidence` 所在目录，不搜索其他任务。开工记录不能充当预览、试作或成品，确需同名文件时把独立成果目录交给 `--root`。无开工记录时允许首次规划，不能仅凭待验清单通过试作或交付。依赖检查未接任务时 `NOT_CHECKED` 只表示没查目标。

直调、续做和委派时自动沿用原文位置、版本、负责项和未决项。缺失或冲突时先恢复独立保存的原件，若确有新要求，保留依据并按新版本重验。执行者须打开最终实物核对关键事实、数字和推论。

每条必需条件应有独立 `id`、原文定位 `source`、可观察的 `criterion` 和相对路径 `file`。可选的 `json_equal` 比较完整 JSON 值及类型，`exact_text` 严格比较 UTF-8 文本（含换行，仅显式期望空串时允许空文件），`contains` 检查非空字面字符串列表。数值容差、图像表意和真实业务逻辑使用相应领域实测；脚本不执行输入中的代码。测试样例只约束相应测试输入。

## 3. 什么时候可以试，什么时候可以扩大

第一步发生在相关动作之前。把原始限制与实际选中的入口、对象、账号、参数、自动探测和副作用逐项核对。用可安全取得的本地配置、实际解析结果或离线预演做证据。比如用户限定本地资料时，先看检索路由是否仍列了外部查询。发现冲突就拦在请求前，不能先联网再证明不应联网。

第二步发生在高成本或难撤回的动作之前。先选最能暴露错误的最小样本，从拟用的真实流程取一次过程记录和首件。分别查操作有没有越界、效果能否达到预定标准。只看启动成功或作者填的“通过”都不够。样本覆盖不了的关键条件须补测。不能安全试作时只做获准的等效预演，缺关键证据就暂缓相关动作，继续其他可做部分。已需独评且返工代价高时，让评审者此时按原文查一次。

上例中先读程序实际解析出的分母设置，再用一条通过、一条待办试算。配置正确但程序算出 100%，也须先改程序，重测到 50% 再跑全量。如果没有现成等效检查，在运行 `plan` **之前**，给上例的 `goals.json` 增加以下顶层字段（和 `requirements` 之间用逗号分隔）。

```json
"start": {
  "before": [{"id":"rate","file":"config.json","json_fields":{"denominator":"all_valid"}}],
  "sample": [{"id":"rate","file":"trial.json","json_equal":{"rate":0.5,"count":2}}]
}
```

每项沿用原要求的 `id`，同阶段不重复。两阶段都须有实际观察项，分别覆盖会改变行动的硬限制和最早可测的质量风险。文件来自被查流程。预览路径相对于目标文件目录，试作路径相对于下方本次试作目录。两阶段和最终产物分别留存。`json_fields` 只比较指定的顶层字段，`json_equal` 核整个 JSON，`exact_text` 核完整非空文本，每项选一种。禁止只写 `PASS` 或单独的状态字段来代替观察值。确需输出这类字面量或核对其他质量标准时，用领域实测或人审补齐。

```powershell
# $expected 取自开工时独立保存的 goals_sha256。先读安全预览，再决定是否准许试作。
python $check before "$dir/goals.json" --expect $expected
if ($LASTEXITCODE -ne 0) { throw "先修正执行路径" }
# 从上一步独立留存的 before_sha256 给 $before 赋值。依赖和授权满足后才做最小试作。
$trialDir = Join-Path $dir $before
[System.IO.Directory]::CreateDirectory($trialDir) | Out-Null
# 在此执行实际的两条记录试算，把新结果写入 $trialDir/trial.json。不要复制上次的试件。
python $check sample "$dir/goals.json" --expect $expected --before $before
if ($LASTEXITCODE -ne 0) { throw "先修正并复测试作" }
```

- `BEFORE_MATCHED` 只说明已声明的预览条件符合。`SAMPLE_MATCHED` 复查之前的路径并核对试作文件。把此时的 `sample_sha256` 独立保留，作为下一节 `evidence.json` 的同名顶层字段。最终核对会重读两阶段文件。原先没有 `start` 的记录仍可用，但不能拿它证明已完成前两步。
- 若使用 `skill_readiness.py check`，带 `--goal-plan` 和 `--expect-goals` 后，含 `start` 的计划默认为第一步。试作后加 `--goal-stage sample --before $before`。核对失败会跳过依赖探测。通过后还要看依赖结果，检查前先核探测本身是否允许。
- 预览须包含实际入口、对象、版本、关键参数和限制。它们变化时，路径指纹和试作目录随之改变，须重验受影响的步骤，不能复制旧样本或只刷新指纹。等效记录可以复用。执行者须在动作前实际调用检查并处理失败。脚本只核传入的本地文件，无法证明记录的产生时序、来源真实性或拦截其他程序的调用。

## 4. 如何证明检查了最后一版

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
- 由独立评审先依据原文还原条件，核对最终实物和反例，再看作者清单。对齐同义编号后，运行 `plan` 或 `verify` 时从独立记录逐项附加 `--require-id`。例如原文另有退款时，传入 `--require-id create --require-id refund`。若原文只要求创建，则只核 `create`。不得从作者清单复制出第二份预期。`independent_ids_checked` 为空表示没有独立编号比对，`missing_independent_ids` 列出未被独立编号覆盖的项。发现漏项就回到原要求补做。文件指纹仅用于发现版本变化，不能防止同时替换全部记录。

## 5. 怎么复验这套检查

运行 `python scripts/test_goal_check.py` 和 `python scripts/test_skill_readiness.py`。应见 `OK`。若反例也通过，先查预期是否来自被测结果，若正常例误拦，先查是否把示例误设成硬要求。实际任务仍需核对自己的最终结果。
