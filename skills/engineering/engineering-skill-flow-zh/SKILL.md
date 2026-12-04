---
name: engineering-skill-flow-zh
description: "中文工程 Skill 调用流总控技能：用于复杂工程实现、多方案工程设计、架构改造、跨文件功能开发、技术 spike、候选实现筛选、工程 Gate、增量切片、验证审计和交付记忆。Use when: 工程调用流、工程skill路由、多方案实现、实现候选池、技术spike、工程Gate、复杂工程任务、架构改造、多文件开发、候选方案筛选、Define Plan Build Verify Review Ship 优化。不适用于：单文件小修、普通代码解释、直接执行已明确的简单任务；路由后应切换到对应阶段主 skill。"
metadata:
  version: "0.1.0"
  argument-hint: "说明工程目标和边界，例如：按工程调用流实现这个功能；先比较多个实现方案再开发；这个架构改造先做 Gate 和 spike"
---

# 工程 Skill 调用流
<!-- project-structure-architect:gate:v1:start -->
## Project structure gate / 文件树结构门禁

只要本工作流将初始化或重组项目，或新建、移动应用、服务、包、模块、页面、API、研究步骤、实验、流水线、测试、文档或多文件产物树，必须先使用 `project-structure-architect`。

1. 开始前：读取适用的 `AGENTS.md`、`PROJECT_STRUCTURE.md`、`.project-structure.yaml` 和现有文件树，锁定项目类型、蓝图及唯一合理路径。
2. 运行中：每次新增或移动文件前先判断职责、所有者、复用范围和对应测试；禁止同义目录、根目录堆放、跨层混放及无关重组。
3. 阶段收口：纵向切片或阶段完成后检查结构漂移；新项目或重大重组更新结构文档，最终运行结构审计。出现 `BLOCK` 时停止结构性写入并先修正或询问用户。

纯内容编辑且目标路径已由用户或现有规范唯一确定时，可不重复调用。
<!-- project-structure-architect:gate:v1:end -->

## 目标

把复杂工程任务组织成“多方案生成 + 分阶段筛选 + 单主路径实现”的调用流。早期允许提出多个问题、多个实现方案、多个技术路径；进入正式 Build 前必须收敛，避免把重构、新功能、性能优化、顺手清理混在一次改动里直接宣称完成。

整个交付需同时裁决跨模块业务、数据、接口或回滚时，由当前工程主线收口。纯 Web 交付由 `web-design-workflow-zh` 负责。跨业务的 Web 专项完成后交回其成品和浏览器验收证据。每个阶段按表切换到阶段主 Skill。项目已有等效主线时沿用，续做从现行节点和未决事项接续。

## 调用预算硬规则

每个工程任务阶段只能使用：

```text
1 个主 skill + 最多 2 个辅助 skill + 条件触发审计/验证 skill
```

- 主 skill：负责当前阶段的判断和产出。
- 辅助 skill：只补充上下文、契约、文档、监控、归档或专项实现建议。
- 审计/验证 skill：不计入辅助数量，但只有触发条件满足时调用。
- 跨阶段任务要分阶段切换主 skill，不要一次性加载全量工程 skill。

## 既有能力的模块索引与资料路由

从当前交付、阶段和实际问题查项目现有能力索引，优先打开适用模块的现行入口。按该模块的资料路由读取当前所需的契约、流程、经验、提示词或证据。采用前核对版本、兼容条件和实际入口。模块返回产物、证据、边界及需复验路径，主线负责接入和收口。入口缺失或退役时定向找同职责的现行入口；已知步骤能继续时直接推进。需要沉淀整套主线或模块时使用 `distill-zh` 的「整套能力」。

## 统一硬门槛模板

复杂工程任务在以下节点必须使用全局硬门槛模板：Solution Gate、进入 Main Build、准备交付、架构改造扩大影响面、引入新依赖或改变外部契约。

```text
硬门槛：
- 触发门槛：为什么本轮不能直接实现。
- 前置证据：需求、代码路径、接口契约、日志、测试、官方文档或用户计划。
- 禁止越界：不能顺手重构、不能扩大文件范围、不能把未验证候选写成正式成果。
- 判定结果：PASS / CAUTION / BLOCK。
- 下一步动作：进入 spike、补契约、缩小范围、暂停询问或记录为后续任务。
```

没有前置证据的候选不能 `PASS`。进入 Main Build 前，必须只剩一个主实现路径或一个明确组合路径。

## 阶段路由

| 阶段 | 主 skill | 最多辅助 skill | 条件审计/验证 skill | 必须产出 |
|---|---|---|---|---|
| Project Intake | `project-dev-zh` | `context-engineering`, `source-driven-development` | `plan-faithful-execution-zh` | 项目状态卡、边界锁、候选问题列表 |
| Solution Gate | `planning-and-task-breakdown` | `api-and-interface-design`, `documentation-and-adrs` | `doubt-driven-development` | 候选优缺点、质疑记录、决策依据、PASS/CAUTION/BLOCK |
| Implementation Design | `spec-driven-development` | `api-and-interface-design`, `documentation-and-adrs` | `plan-faithful-execution-zh` | 主路径设计、接口契约、验收标准 |
| Candidate Spike / Slice Funnel | `incremental-implementation` | `test-driven-development`, `source-driven-development` | `debugging-and-error-recovery` | 每个候选的最小验证记录和排序 |
| Main Build | `incremental-implementation` | `test-driven-development`, `documentation-and-adrs` | `security-and-hardening`, `performance-optimization` | 主实现路径、逐次修改理由与影响、函数级 why 注释、测试结果 |
| Verify / Review | `code-review-and-quality` | `test-driven-development`, `browser-testing-with-devtools` | `security-and-hardening`, `performance-optimization` | 验证证据、风险审查、未覆盖项 |
| Ship / Memory | `git-workflow-and-versioning` | `documentation-and-adrs`, `project-handoff-zh` | `ci-cd-and-automation`, `shipping-and-launch` | 提交/交付说明、运行命令、接班约束 |

## 1. Project Intake

主 skill：`project-dev-zh`

读取：

- 用户目标、验收标准、禁止事项和指定输出目录。
- 现有项目结构、入口、关键模块、接口契约和测试方式。
- 历史计划、报错、日志、已失败路线和用户固定边界。
- 当前 git 状态，区分本次修改和用户已有改动。

项目状态卡保留六段式记忆：

```text
尝试方法
计划
脚本/命令
结果
经验
下次必须继承的约束
```

新增工程候选区：

```text
候选问题列表
候选实现方案列表
候选技术路径列表
每个候选对应的证据、风险、影响面和验证方式
```

<!-- contextual-reference-router:gate:v1:start -->
### 条件参考研究节点

Project Intake 判断交付物是否属于参考驱动设计。只有 UI/UX、Dashboard、Coding Prompt、Agent/Skill/AGENTS 指令或需要外部表达案例的架构可视化，才在 Solution Gate 前调用 `contextual-reference-router`：

```text
Project Intake → contextual-reference-router → Reference Brief
→ Solution Gate / Implementation Design
```

- Reference Brief 可作为候选方案的结构、交互、展示或指令设计证据；不得替代 API、框架和安全规范的官方技术依据。
- 纯后端逻辑、API 正确性、算法实现和普通 Bug 继续使用 `source-driven-development` 等工程证据，不触发本节点。
- 仅把已确定架构画出来时，先锁架构事实，再转交 `research-figure-generation-zh` 处理参考与制图。
- 本节点占一个辅助 Skill 名额；形成后退出，不带入 Main Build，也不列入审计/验证 Skill。
<!-- contextual-reference-router:gate:v1:end -->

## 2. Solution Gate

主 skill：`planning-and-task-breakdown`

使用多方案 gate，不把复杂任务提前压成单一实现：

| Gate | 判断问题 | 依据 |
|---|---|---|
| Gate 1 | 问题是否真实存在且属于本次范围？ | 用户需求、代码路径、日志、现有行为 |
| Gate 2 | 方案是否满足契约且不破坏现有逻辑？ | 接口、类型、配置、调用链、兼容边界 |
| Gate 3 | 当前时间、测试条件和回滚能力是否支持落地？ | 改动范围、测试成本、依赖风险、回滚难度 |

候选实现表模板：

| 候选ID | 问题 | 实现方案 | 影响文件/模块 | 契约影响 | 测试方式 | 回滚难度 | 实现成本 | 风险等级 | 建议动作 |
|---|---|---|---|---|---|---|---|---|---|
| E1 |  |  |  |  |  |  |  |  | PASS / CAUTION / BLOCK |

建议动作含义：

- PASS：进入 spike 或最小切片。
- CAUTION：保留，但必须先补契约、缩小范围或补测试。
- BLOCK：本轮不做，写入风险或后续任务。

每个建议动作都必须能回填到统一硬门槛五项；如果说不清“前置证据”或“禁止越界”，只能判为 `CAUTION` 或 `BLOCK`。

每个进入候选表的非平凡方案还必须按 `documentation-and-adrs` 记录：主要优点、主要缺点、评审质疑点、质疑回应、证据来源、决策标准、选择或否决理由。质疑没有证据回应且可能改变选择时，Solution Gate 为 `BLOCK`。

## 3. Implementation Design

主 skill：`spec-driven-development`

设计阶段必须产出工程可行性矩阵：

| 方案 | 对应问题 | 预期效果 | 可独立实现 | 可独立测试 | spike 成本 | 回滚方式 | 失败条件 |
|---|---|---|---|---|---|---|---|

筛选规则：

- 初始可以保留多个候选。
- 进入 spike 前必须给每个候选定义最小验证。
- 进入 Main Build 前必须收敛到一个主实现路径或一个明确组合路径。
- 组合路径必须说明为什么不能拆开验证或串行落地。

## 4. Candidate Spike / Slice Funnel

在启动额外试验前写清它会改变哪个工程决定、最小判据、停止条件及时间预算。已有证据覆盖时引用原件。性能任务按实际计分或代表负载判断端到端绝对收益，确认候选路径会被真实入口启用。热点确认后依 `performance-optimization` 同时查项目经验和针对该机制的外部证据，比较可行解法再试作。按缺口和风险选择验证；准备交付的候选继续通过真实配置的正式硬门。

主 skill：`incremental-implementation`

工程执行采用候选漏斗：

```text
候选池
-> 每个候选独立 spike 或最小切片
-> 结果排序
-> 选择 1 个主实现路径进入 Main Build
-> 小步实现并验证
-> Review 后 Ship
```

硬规则：

- spike 可以并行多个候选，但只允许读写互斥或明确隔离的范围。
- 每个 spike 只验证一个主候选，或一个明确声明的组合候选。
- Main Build 不允许未记录的混合机制。
- 正式实现前不得事后改 gate 来合理化已经写下的代码。
- 不允许把多个未验证改动一次性混改后直接宣称整体有效。

候选独立记录必须包含：

```text
动机
对应问题
核心方案
预期效果
实现成本
影响文件
可测试方式
失败条件
脚本/命令
验证结果
结论边界
```

### 需要训练的明确质量缺口

已有可执行路线时直接推进。明确的缺口可能改变当前路线或产生实质返工时，检查 `capability-training-zh` 就绪，只使用其「正式执行派发的局部训练」，沿用该节的派发和回传字段。主线明确试作结束后回到哪个节点，其他独立工作可继续。收到实物后由主线决定采用，接入并复验受影响的正式路径。

## 5. Main Build

主 skill：`incremental-implementation`

进入 Main Build 后：

- 只实现已通过 gate 的主路径。
- 按垂直切片或风险优先切片推进。
- 每个切片都要保持项目可运行或明确用 feature flag 隔离。
- 不顺手清理无关文件，不借功能开发做大重构。
- 如果出现新问题，先记录为新候选，不自动扩展当前实现范围。
- 每次逻辑修改写入 change record：说明为什么现在要改、关联决策、预期影响、实际影响、验证证据和未触及范围；评审后的二次修改不得覆盖第一次记录。
- 每个新增或行为变化的函数添加函数级 why 注释，至少说明约束/失败模式、主要取舍和调用方可见影响；只有“做了什么”的注释视为缺失。
- 简单访问器、生成代码或框架样板可豁免函数注释，但必须在 change record 中记录豁免类别和理由。

## 6. 审计和验证触发

| 审计/验证 skill | 触发条件 |
|---|---|
| `plan-faithful-execution-zh` | 用户给出固定计划、题面、prompt、边界锁定或禁止自我扩展 |
| `doubt-driven-development` | 非平凡架构决策、候选方案分歧大、证据不足但想继续 |
| `debugging-and-error-recovery` | 测试失败、构建失败、行为不符合预期或根因不明 |
| `security-and-hardening` | 认证、权限、用户输入、密钥、外部数据、依赖或网络边界变化 |
| `performance-optimization` | 性能是目标、热路径变化、指标回归或连续优化停滞 |
| `code-review-and-quality` | 完成一个实现切片、准备合并、准备交付或需要独立风险审查 |
| `browser-testing-with-devtools` | 页面、交互、布局、网络请求或真实浏览器行为是验收条件 |

审计只在触发时调用，不占辅助 skill 数量，但审计结论必须写入本轮记录。

`code-review-and-quality` 必须把决策可追溯性作为合并门禁：缺少优缺点对比、质疑与回应、决策依据、逐次修改原因/影响或函数级 why 注释时，结论为 `BLOCK`。

## 7. Ship / Memory

主 skill：`git-workflow-and-versioning`

交付前必须把实现声明分级：

```text
已验证功能：有命令、测试、日志或截图支持，可作为正式交付说明
已实现未充分验证：代码已改，但证据不足，只能谨慎说明
失败候选：写入风险、后续任务或经验记录，不能包装成已完成
放弃候选：进入经验记录，不再换名字重复实现
```

工程交付记录必须包含：

```text
改动文件
运行命令
测试/验证结果
未覆盖风险
回滚方式
下次必须继承的约束
决策记录及优缺点对比
评审质疑、回应和裁决依据
逐次修改原因、预期/实际影响和验证证据
函数级 why 注释覆盖及豁免
```

用户要求持续沉淀，或本轮授权包含复用能力维护时，将能改变下一次决定的经验增量交给 `distill-zh` 对应分支。原项目交付依据本节的正式验收收口。独立迁移另按训练 Skill 的验收分支安排。

## 8. 输出格式

执行复杂工程任务前先输出 2-5 行路由：

```text
Skill 路由：
- 阶段：...
- 主 skill：...
- 辅助 skill：...
- 审计/验证 skill：未触发 / 已触发，原因是...
```

随后直接进入对应阶段主 skill 执行。阶段结束时必须更新：

- 六段式项目状态卡。
- 候选实现池状态。
- 已触发审计/验证及结论。
- 下一阶段唯一主实现路径或明确组合路径。

## 9. 自检清单

收尾前检查：

- 每个阶段只有 1 个主 skill。
- 辅助 skill 不超过 2 个。
- 审计/验证 skill 只在触发条件满足时调用。
- 多个实现候选都有独立证据和失败条件。
- Main Build 没有未记录的混合机制。
- 未验证候选没有写成正式交付成果。
- 六段式工程记忆被保留并更新。
- 候选选择保留了优缺点、质疑点、回应和证据，而不是只写最终方案。
- 每次逻辑修改保留原因与影响，评审后修订没有覆盖历史。
- 新增或行为变化函数的注释解释了为什么、取舍和影响，而不是复述代码。
