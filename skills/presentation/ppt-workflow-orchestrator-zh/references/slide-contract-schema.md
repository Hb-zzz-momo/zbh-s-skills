# Slide Contract 结构

`slide-spec.json` 顶层必须包含 `deck` 与 `slides`。每页必填：

```json
{
  "slide_id": "S06",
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
