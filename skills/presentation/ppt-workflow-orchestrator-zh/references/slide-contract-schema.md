# Slide Contract 结构

`slide-spec.json` 顶层必须包含 `deck` 与 `slides`。每页必填：

```json
{
  "slide_id": "S06",
  "goal_ids": ["design"],
  "section": "核心方案",
  "purpose": "解释输入到结果的执行闭环",
  "audience_takeaway": "方案是可验证闭环",
  "claim": "渲染与修复是可靠交付的必要组成",
  "evidence_refs": ["SRC-003"],
  "visual_type": "circular_process",
  "layout_family": "center-diagram-with-side-annotations",
  "dominant_asset": "agent-loop.svg",
  "content_blocks": [{"type": "process_node", "content": "PLAN"}],
  "text_budget": {"title": 18, "body": 55, "footer": 20},
  "source_footer": ["SRC-003"],
  "speaker_notes": "先讲一次生成，再讲闭环差异。",
  "qa_checks": ["流程方向清晰", "文字无溢出", "引用可追溯"]
}
```

## 从原始要求到实物

1. 先按[目标核验](../../../guardrail/skill-readiness-zh/references/goal-verification.md)编写 `goals.json`。只填本次交付范围，文件为 `presentation.pptx`，仅规划时为 `slide-spec.json`。由 `advance --to evidence` 在状态中记下原始指纹。把指纹另存于评审或交接记录，交付时与其比对。旧版没有原始指纹或用户变更范围，保留原版、原文和改动依据，在工作副本重新从 intake 建立条件并复验。禁止事后迁就稿件改条件。
2. 每页 `goal_ids` 列出承载的条件编号，允许一页多项、一项多页，不承载条件的过渡页可空。进入视觉设计前，全部编号的并集必须等于原始清单。单独运行 `validate_contract.py` 自动取计划同目录的 `goals.json` 和 `workflow-state.json` 的开工指纹，同时核对已有的 `intake.json`、`qa/intake.json` 和 `qa/independent-criteria.json`。外部清单仍可显式传入 `--goals`、`--expect-goals`。来源不符或已有记录却缺清单时阻断。无任务记录的独立样稿仅标 `STRUCTURE_ONLY`，`MAPPED_ONLY` 只核编号，均不足以验收成品。
3. 核对实物时，`qa/goal-evidence.json` 的每项 `location` 填实际 `slide_id`，多页用英文逗号分隔。`observed` 写可复查的事实，`sha256` 取该版 PPTX 指纹。`ship`、`audit` 和最终打包按放映顺序检查，隐藏页、显式隐藏的对象或组、游离页面和备注不能代替正文。`contains` 仅在原文确需特定字样或事先约定的测试中使用，只搜所指页面的文字对象，无法证明没有遮挡或内容正确。图示、等价表达和详细分工要打开渲染检查，把结果写入对应项。
4. 打包时从原交接记录给 `validate_delivery.py` 传入 `--expect-goals`，从独评原文清单分别传入 `--require-id`，以检出作者起初根本没有登记的要求。未传外部指纹或独立编号未覆盖全部要求时只标 `BUNDLE_ONLY`。`missing_independent_ids` 列出缺号，重复传同一编号不能补足。恢复原交接记录后再验。即使两项齐备，也须由执行者查原始数据与语义。
5. 例如要求详细分工，可以按“谁承担哪些设计、实现和验证工作”核对。标题只有“分工”或只有名字均不够。能清楚说明这些内容的合页应通过。明确要求每项演示时按原始清单分别验证。仅规划模式核对计划和来源，不宣称实际成品通过。

## 校验规则

- `slide_id` 在整套 Deck 内唯一，按演讲顺序排列。
- `claim` 只含一个主要结论；章节名不能替代结论标题。
- 每个 `evidence_refs` 必须能在 `sources.md` 中解析。
- `content_blocks` 只放页面需要表达的内容，不放版式坐标。
- `text_budget` 计汉字、英文单词和数字，不以字符宽度冒充视觉验收。
- `source_footer` 只列本页真正使用的来源。
- `qa_checks` 至少覆盖内容、几何与来源三类。


## 切片风险与审批

在样页阶段前给每页补 `risk_families` 数组。同类风险用同一名称，不同箭头拓扑和不同密集容器分开登记。例如箭头闭环记为 `connector-loop`，高密度表格记为 `dense-table`。确认该页没有适用家族后填 `[]`。旧合同进入全量构建前也补这组字段。

打开样页逐张核对实际内容，参照构建清单或模板页面映射填写 `slice/manual-review.json`。下面示例假定前三页是基础样页，第四页是高密度表格代表页。

```json
{
  "reviewer": "实际审核人",
  "approved": true,
  "pptx_sha256": "样页 PPTX 的实际 SHA-256",
  "sampled_slide_ids": ["S01", "S02", "S03", "S04"],
  "risk_family_slides": {"connector-loop": "S02", "dense-table": "S04"},
  "checks": {
    "theme_fit": true,
    "typography": true,
    "visual_motif": true,
    "information_density": true,
    "chart_readability": true,
    "template_feel": true
  }
}
```

- `sampled_slide_ids` 按 PPTX 的实际页序逐一登记。`risk_family_slides` 的代表页必须已渲染且在合同中标为该家族。无适用家族时填 `{}`。审核人应核对每个代表页的箭头端点、容器留白等适用风险。
- `pptx_sha256` 用同轮渲染记录的 `source_sha256` 或 `Get-FileHash -Algorithm SHA256` 所得的小写值。`checks` 中的 `true` 表示实际检查通过，或检查后已确认无相应元素。无图表等情况在 `notes` 简记。
- 每页 ID、样页数量、风险覆盖、指纹和必检项由阶段脚本核对，页面内容与审核记录的对应由审核人核实。重新生成不同字节的样页后复核实际成品。
