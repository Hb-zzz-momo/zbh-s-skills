# PPT 最终交付契约

```text
deliverable/
├── presentation.pptx
├── src/
├── assets/
├── brief.md
├── goals.json
├── workflow-state.json
├── sources.md
├── claim-evidence-map.md
├── storyline.md
├── slide-spec.json
├── PRESENTATION_DESIGN.md
└── qa/
    ├── goal-evidence.json
    ├── pass1/
    │   └── qa-report.md
    ├── fix-log.md
    └── pass2/
        ├── render/
        │   └── slides/
        ├── montage.png
        └── qa-report.md
```

## Ship Gate

- [ ] PPTX 能被至少一个真实 Office 渲染后端打开并导出 PDF。
- [ ] 源代码能在记录的依赖版本下重新生成 PPTX。
- [ ] 原始记录指纹与 `goals.json` 一致，`qa/goal-evidence.json` 逐项定位到最终放映内容，已独立核对要求、实物和反例。
- [ ] 所有来源编号可追溯，示例数据已醒目标记。
- [ ] 没有占位文本、越界元素、明显遮挡或不可读图表。
- [ ] 已记录首次问题、实际修复和复验结果。
- [ ] `qa/pass2/qa-report.md` 由 QA 汇总脚本生成，报告头只有一个正式结论字段及同轮 PPTX 指纹。交付检查使用该报告和可读取的 `workflow-state.json`。
- [ ] 模板编辑任务保留原稿，交付文件名不同。
- [ ] 交付说明包含剩余风险和机器依赖。

