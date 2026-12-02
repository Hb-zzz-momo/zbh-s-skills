---
name: ppt-render-qa-zh
description: "PPTX 渲染、内容、几何、图片与视觉质检技能：把 PPTX 转为 PDF 和逐页图片，生成 Montage，提取全文，检查越界、裁切、低分辨率、占位文本、跨页一致性与信息节奏，记录问题并强制完成至少一轮修复复验。Use when: PPT渲染、PPT验收、Montage、文字溢出、元素越界、PPTX转图片、qa-report.md、修复后复验。"
---

# PPT 渲染与修复复验
<!-- project-structure-architect:gate:v1:start -->
## Project structure gate / 文件树结构门禁

只要本工作流将初始化或重组项目，或新建、移动应用、服务、包、模块、页面、API、研究步骤、实验、流水线、测试、文档或多文件产物树，必须先使用 `project-structure-architect`。

1. 开始前：读取适用的 `AGENTS.md`、`PROJECT_STRUCTURE.md`、`.project-structure.yaml` 和现有文件树，锁定项目类型、蓝图及唯一合理路径。
2. 运行中：每次新增或移动文件前先判断职责、所有者、复用范围和对应测试；禁止同义目录、根目录堆放、跨层混放及无关重组。
3. 阶段收口：纵向切片或阶段完成后检查结构漂移；新项目或重大重组更新结构文档，最终运行结构审计。出现 `BLOCK` 时停止结构性写入并先修正或询问用户。

纯内容编辑且目标路径已由用户或现有规范唯一确定时，可不重复调用。
<!-- project-structure-architect:gate:v1:end -->

## 完成定义

首次生成结果不能声明完成。必须完成：

```text
首次渲染 → 问题记录 → 实际修复 → 重新生成
        → 重新渲染 → 受影响页复查 → 全局 Montage 复查
```

若首次自动检查没有发现问题，仍须人工以“找缺陷”视角检查 Montage 和代表页，并记录检查结论；不得把零问题当作免修复理由。

## Step 1：检查依赖

```powershell
python scripts/render_slides.py --help
python scripts/make_montage.py --help
python scripts/extract_text.py --help
```

渲染后端自动按 LibreOffice → Microsoft PowerPoint → WPS Office 选择，并在 manifest 中记录实际后端。PDF 转图优先使用 Poppler `pdftoppm`。缺失时给出明确安装命令，不假设环境已具备。

## Step 2：首次 QA

```powershell
python scripts/render_slides.py presentation.pptx qa/pass1/render --backend auto
python scripts/make_montage.py qa/pass1/render/slides qa/pass1/montage.png
python scripts/extract_text.py presentation.pptx --markdown qa/pass1/text.md --json qa/pass1/text.json
python scripts/check_geometry.py presentation.pptx --output qa/pass1/geometry.json
python scripts/check_image_resolution.py presentation.pptx --output qa/pass1/images.json
python scripts/check_charts.py presentation.pptx --output qa/pass1/charts.json --min-charts 1
python scripts/check_contrast.py presentation.pptx --output qa/pass1/contrast.json
python scripts/check_office_layout.py presentation.pptx --output qa/pass1/office-layout.json --expected-font "Microsoft YaHei"
```

按 `references/acceptance-checklist.md` 人工检查逐页图片与 Montage。自动检查不能证明不存在遮挡、字体替换或视觉节奏问题。

对下列高风险页面必须打开逐页原始分辨率图片，不能只依赖 Montage：

- 所有流程、架构、闭环、阶梯链路和径向迁移页：逐条沿箭头阅读，确认起点、终点、箭头头部、方向标签和回流关系；任何箭头终止于空白、被节点遮住、无从判断方向或连线标签与方向不一致均为 `ERROR`。
- 每种卡片家族中文字最多或最低位置的卡片：检查最后一行与容器底边的可见留白；`fit/shrink`、无 OOXML 越界或无文字框重叠均不能代替该检查。
- 多种高风险版式同时存在时，代表页必须覆盖每一种风险家族，而不是只检查一张“最复杂页”。

## Step 3：记录与修复

按 `references/qa-severity-levels.md` 把页码、严重度、问题、证据和修复动作记录在 `qa/fix-log.md`。修复源代码或模板映射，不在导出的 PDF/图片上打补丁。

## Step 4：复验

对修复后的新 PPTX 重跑 Step 2，将所有输出路径中的 `pass1` 换成 `pass2`。其中 `make_montage.py` 生成 `qa/pass2/montage.png`。逐页比较受影响页，再查全套预览。人工检查后用以下命令生成第二轮正式报告。第一轮同理，将路径中的 `pass2` 改成 `pass1` 并省略 `--previous`，得到 `qa/pass1/qa-report.md`。机器生成的两份草稿先留在各轮目录，再把结果补入实际修复记录 `qa/fix-log.md`。

```powershell
python scripts/build_qa_report.py --render qa/pass2/render/render-manifest.json --text qa/pass2/text.json --geometry qa/pass2/geometry.json --images qa/pass2/images.json --extra qa/pass2/charts.json --extra qa/pass2/contrast.json --extra qa/pass2/office-layout.json --manual-review qa/pass2/manual-review.json --previous qa/pass1/geometry.json --output qa/pass2/qa-report.md --fix-log qa/pass2/fix-log.md
```

在实际检查后按 [人工复核模板](assets/manual-review-template.json) 填审核人、`approved` 及本轮渲染清单的 `source_sha256`。其中 `pptx_sha256` 是经过审核的 PPTX 指纹，供交付比对。各项用 JSON 布尔值，`true` 表示已检查并通过，确认页面没有对应元素时可在 `notes` 解释后记为通过。`false` 表示检查发现失败，`null` 表示还未完成。检查箭头、密集容器及高风险版式覆盖后，按实际证据分别填结果。旧渲染清单缺指纹时，重新渲染并核对当前文件后再填写。

任一必检项确认失败或自动检查证据无法读取时，汇总结论为 `BLOCK`。人工检查未完成、未批准或指纹对应不上时，最多为 `CAUTION`。这两种状态都返回非零。正式交付读取生成报告头中的结论和 PPTX 指纹，修复后重新生成该报告。

## Ship Gate

- `BLOCK`：Office 无法打开/渲染、元素越界、文字裁切、关键内容缺失、图表数据错误。
- `BLOCK`：箭头方向无法唯一解释、箭头头部被遮挡、连线终点不对应节点，或文本越过容器视觉边界。
- `CAUTION`：低分辨率非关键图片、轻微节奏或密度问题、有说明的字体替代。
- `PASS`：阻断项归零，修复复验有证据，剩余风险已记录。

## 输出

- PDF、逐页图片、Montage。
- 文本、几何与图片检查 JSON。
- `qa-report.md` 与 `fix-log.md`。
- 实际渲染后端、命令、时间和剩余风险。
