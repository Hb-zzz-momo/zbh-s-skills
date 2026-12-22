# 用课程母版生成实验报告的骨架脚本（含本次踩过的坑，按需改写占位内容即可）
# 用法：pwsh -File fill_docx_report.ps1 -Template "实验报告1.doc" -BodyFile "body.txt" `
#        -ImageDir "evidence" -OutDocx "报告.docx" -ExportPdf
#
# body.txt 约定：
#   - 普通行 = 一个正文段落
#   - [[IMG1]] = 独占一行，在此处插入 -Images 中对应图片
#   - [[TABLE1]] = 独占一行，在此处插入 -TableFile 指定的表格（TSV：第一行表头）
#   - 行首 § 的段落 = 代码行，只对新增正文去掉 §，可指定模板中的 CodeStyle 段落样式
#
# 关键坑（已在脚本中处理）：
#   1) 图片只设 Width 会被 Word 横向拉伸 → 用原图像素比例同时算 Height
#   2) 封面“班 级：”等标签格很窄，值必须写进右侧空单元格，否则折行
#   3) 填写字段只在原件内匹配独立标签，不要按段落下标（插段落会导致下标漂移）
#   4) 以 -BodyAnchor 精确匹配标题，下一段须为空。保留原题注、表格宽度及行高
#   5) 图片段使用已核实的 ImageStyle。固定行距容纳不下时阻断导出，保留正文行距
#   6) 保存前检查目标文件是否被 WPS/Word 占用（~$ 锁文件）
param(
    [Parameter(Mandatory = $true)][string]$Template,
    [Parameter(Mandatory = $true)][string]$BodyFile,
    [Parameter(Mandatory = $true)][string]$ImageDir,
    [Parameter(Mandatory = $true)][string]$OutDocx,
    [hashtable]$CoverCells = @{},          # 例：@{ '2,2'='<班级>'; '2,4'='<姓名>'; '2,6'='<学号>'; '3,2'='<地点>'; '3,4'='<日期>' }
    [hashtable]$Labels = @{},              # 例：@{ '学    号：'='<学号>' }（仅识别独立成段且唯一的原标签，表格请用 CoverCells）
    [string[]]$Images = @(),               # 按 [[IMG1]] [[IMG2]] 顺序对应的图片文件名
    [string]$TableFile = '',
    [double]$ImageWidthCm = 5,
    [string]$BodyAnchor = '四、实验结果与分析',
    [string]$BodyStyle = '',
    [string]$CodeStyle = '',
    [string]$ImageStyle = '',
    [string]$CaptionStyle = '',
    [switch]$ExportPdf
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$Template = (Resolve-Path -LiteralPath $Template).ProviderPath
$OutDocx = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutDocx)
if ($Template -eq $OutDocx -or [IO.Path]::GetExtension($OutDocx) -ne '.docx') {
    throw '输出须为不同于原件的 docx 副本'
}
if (-not $BodyAnchor.Trim()) { throw '须按母版指定非空的 BodyAnchor' }

$lock = Join-Path (Split-Path $OutDocx -Parent) ('~$' + [IO.Path]::GetFileName($OutDocx))
if (Test-Path $OutDocx) {
    try { [IO.File]::OpenWrite($OutDocx).Close() }
    catch { throw "目标文件被占用（可能有 $lock），请先关闭 WPS/Word 再运行" }
}


$word = New-Object -ComObject Word.Application
$word.Visible = $false; $word.DisplayAlerts = 0
$word.AutomationSecurity = 3
$doc = $null
try {
$doc = $word.Documents.Open($Template, $false, $true, $false)

function Set-LabLabelValue($doc, $label, $value) {
    $hits = @(
        foreach ($para in $doc.Paragraphs) {
            if (-not $para.Range.Information(12) -and $para.Range.Text.TrimEnd([char]13) -ceq $label) {
                $para.Range.Start
            }
        }
    )
    if ($hits.Count -ne 1 -or -not $label.Trim()) { throw "原标签缺失或不唯一，请查母版 $label" }
    $pos = $hits[0] + $label.Length
    $doc.Range($pos, $pos).Text = [string]$value
}

function Get-LabMarkerRange($marker) {
    $lineIndex = [array]::IndexOf($lines, $marker)
    if ($lineIndex -lt 0) { throw "未找到新增正文占位 $marker" }
    $r = $doc.Paragraphs.Item($anchors[0]+1+$lineIndex).Range.Duplicate
    if ($r.Text.TrimEnd([char[]]@(7, 13)) -cne $marker) { throw "占位位置已变动 $marker" }
    $r.End = $r.Start + $marker.Length
    return $r
}

function Insert-LabImage($doc, $marker, $path, $widthCm) {
    $range = Get-LabMarkerRange $marker
    $range.Text = ''
    $shape = $doc.InlineShapes.AddPicture($path, $false, $true, $range)
    $img = [Drawing.Image]::FromFile($path)          # 坑 1：按像素比例同时算高
    $shape.Width = $widthCm * 28.3465
    $shape.Height = $shape.Width * ($img.Height / $img.Width)
    $img.Dispose()
    $pf = $shape.Range.ParagraphFormat
    if ($pf.LineSpacingRule -eq 4 -and $pf.LineSpacing -lt ($shape.Height + 2)) {
        throw "固定行距 $($pf.LineSpacing) 磅不足以显示图片 $marker。请指定母版已有且容纳图片的 ImageStyle，再核对导出页面"
    }
    return $true
}

# 封面：值写进标签右侧的空单元格（坑 2）
if ($CoverCells.Count -gt 0) {
    if ($doc.Tables.Count -lt 1) { throw '没有封面表格' }
    $cover = $doc.Tables.Item(1)
    foreach ($k in $CoverCells.Keys) {
        $rc = $k.Split(',')
        $cell = $cover.Cell([int]$rc[0], [int]$rc[1])
        if ($cell.Range.Text.Trim([char[]]@(7,13,32)).Length) { throw "封面目标非空 $k" }
        $cell.Range.Text = [string]$CoverCells[$k]
    }
}
# 其余字段：按标签替换（坑 3）
foreach ($k in $Labels.Keys) { Set-LabLabelValue $doc $k $Labels[$k] | Out-Null }

# 在核实后的空段写入。只给新增段落应用明确指定的母版样式。
$anchors = @(
    for ($i = 1; $i -le $doc.Paragraphs.Count; $i++) {
        if ($doc.Paragraphs.Item($i).Range.Text.Trim([char[]]@(7, 13, 32)) -ceq $BodyAnchor) { $i }
    }
)
if ($anchors.Count -ne 1 -or $anchors[0] -ge $doc.Paragraphs.Count) {
    throw '锚点不唯一、缺失或无下段，请按母版指定 BodyAnchor'
}
$anchor = $doc.Paragraphs.Item($anchors[0]).Range
$slot = $doc.Paragraphs.Item($anchors[0]+1).Range
if ($slot.Text.Trim([char[]]@(7, 13, 32)).Length -or
    $slot.Information(12) -ne $anchor.Information(12) -or
    ($anchor.Information(12) -and $slot.Cells.Item(1).Range.Start -ne $anchor.Cells.Item(1).Range.Start)) {
    throw '填写位置并非同一区域的空白段，未修改原件'
}
$lines = @(Get-Content -LiteralPath $BodyFile -Encoding UTF8)
if (-not $lines.Count) { throw '没有正文' }
$expected = @(
    for ($i=1; $i -le $Images.Count; $i++) {
        if (-not (Test-Path -LiteralPath (Join-Path $ImageDir $Images[$i-1]) -PathType Leaf)) { throw "图片缺失 $i" }
        "[[IMG$i]]"
    }
    if ($TableFile) {
        if (-not (Test-Path -LiteralPath $TableFile -PathType Leaf)) { throw '表格文件缺失' }
        '[[TABLE1]]'
    }
)
$markers = @($lines | Where-Object { $_ -match '\[\[(?:IMG|TABLE)' })
if ($markers.Count -ne $expected.Count) { throw '图片或表格占位与输入数量不一致' }
foreach ($marker in $expected) {
    if (@($markers | Where-Object { $_ -ceq $marker }).Count -ne 1) { throw "占位需独占一行且唯一 $marker" }
}
$paras = foreach ($line in $lines) { $line -replace '^§', '' }
$slot.Collapse(1)
$slot.Text = $paras -join [char]13
for ($n = 0; $n -lt $lines.Count; $n++) {
    $style = $BodyStyle
    if ($lines[$n] -match '^\[\[IMG[0-9]+\]\]$') { $style = $ImageStyle }
    elseif ($lines[$n].StartsWith('§') -and $CodeStyle) { $style = $CodeStyle }
    elseif ($lines[$n] -match '^[图表] *[0-9]' -and $CaptionStyle) { $style = $CaptionStyle }
    if ($style) {
        $newRange = $doc.Paragraphs.Item($anchors[0]+1+$n).Range
        $newRange.Style = $doc.Styles.Item($style)
        $newRange.ParagraphFormat.Reset()
    }
}

# 4) 图片与表格
for ($n = 1; $n -le $Images.Count; $n++) {
    Insert-LabImage $doc "[[IMG$n]]" (Join-Path $ImageDir $Images[$n - 1]) $ImageWidthCm | Out-Null
}
if ($TableFile) {
    $rows = @(Get-Content -LiteralPath $TableFile -Encoding UTF8 | Where-Object { $_ -ne '' } | ForEach-Object { , ($_ -split "`t") })
    $range = Get-LabMarkerRange '[[TABLE1]]'
    if (-not $rows.Count) { throw "空表格" }
    if ($rows.Count) {
        $range.Text = ''
        $table = $doc.Tables.Add($range, $rows.Count, $rows[0].Count)
        for ($r = 0; $r -lt $rows.Count; $r++) {
            for ($c = 0; $c -lt $rows[0].Count; $c++) { $table.Cell($r + 1, $c + 1).Range.Text = [string]$rows[$r][$c] }
        }
        $table.Borders.InsideLineStyle = 1; $table.Borders.OutsideLineStyle = 1
    }
}

$doc.SaveAs2($OutDocx, 16)
if ($ExportPdf) { $doc.ExportAsFixedFormat([IO.Path]::ChangeExtension($OutDocx, '.pdf'), 17) }
"生成 $OutDocx（页数 $($doc.ComputeStatistics(2))，图 $($doc.InlineShapes.Count)）"
}
finally {
    try { if ($null -ne $doc) { $doc.Close(0) } }
    finally { $word.Quit(0) }
}
