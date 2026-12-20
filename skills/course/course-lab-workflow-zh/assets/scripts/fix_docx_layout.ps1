# 报告版式修正：把现有 docx 的图片改成等比缩放、表格收进版心、行高按内容收尾，并重新导出 PDF
# 用法：pwsh -File fix_docx_layout.ps1 -Docx "报告.docx" [-ImageWidthCm 5] [-OutDocx "输出.docx"] [-ExportPdf]
param(
    [Parameter(Mandatory = $true)][string]$Docx,
    [double]$ImageWidthCm = 5,
    [double]$ContentWidthCm = 0,        # 0 表示用页面边距算出的版心宽度
    [int]$BodyTableIndex = 0,           # 0 表示自动选“最宽的表”作为正文框
    [string]$OutDocx = '',
    [switch]$ExportPdf
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'layout_helpers.ps1')
$Docx = (Resolve-Path -LiteralPath $Docx).Path
if ($OutDocx) { $OutDocx = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutDocx) }
$word = $null
$doc = $null
try {
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
$word.AutomationSecurity = 3
$doc = $word.Documents.Open($Docx, $false, $false, $false)

$reference = @(Get-LabPictureGeometry $Docx $doc.InlineShapes.Count)

if ($ContentWidthCm -le 0) {
    $ContentWidthCm = ($doc.PageSetup.PageWidth - $doc.PageSetup.LeftMargin - $doc.PageSetup.RightMargin) / 28.3465
}
$widthPt = $ContentWidthCm * 28.3465

# 仅处理可核实的普通图片，不把局部放大图强行调成主图尺寸。
$fixed = 0
for ($k = 1; $k -le $doc.InlineShapes.Count; $k++) {
    $s = $doc.InlineShapes.Item($k)
    $entry = if ($reference.Count) { $reference[$k - 1] } else { $null }
    if (!$entry.expected -or $entry.cropped) {
        Write-Warning "第 $k 个对象已裁切或比例未知，保留原状并单独复核"
        continue
    }
    $ratio = 1 / $entry.expected
    $s.LockAspectRatio = 0
    $s.Width = $ImageWidthCm * 28.3465
    $s.Height = $s.Width * $ratio
    $s.LockAspectRatio = -1
    $s.Range.ParagraphFormat.Alignment = 1
    $fixed++
}

# 2) 正文框：关自动调整 → 宽度收到版心 → 行高按内容收尾 → 允许跨页断行
$body = $null
if ($BodyTableIndex -gt 0) {
    $body = $doc.Tables.Item($BodyTableIndex)
} else {
    $maxW = 0
    for ($k = 1; $k -le $doc.Tables.Count; $k++) {
        $w = Get-LabTableWidthCm $doc.Tables.Item($k)
        if ($w -gt $maxW) { $maxW = $w; $body = $doc.Tables.Item($k) }
    }
}
if ($body) {
    $body.AllowAutoFit = $false
    $body.AutoFitBehavior(0)
    $body.PreferredWidthType = 3
    $body.PreferredWidth = $widthPt
    $body.Rows.LeftIndent = 0
    for ($r = 1; $r -le $body.Rows.Count; $r++) {
        $row = $body.Rows.Item($r)
        $row.AllowBreakAcrossPages = $true
        $row.HeightRule = 0                      # wdRowHeightAuto：避免整页只有边框的空页
        $cells = $row.Cells
        $old = @(); $total = 0
        for ($c = 1; $c -le $cells.Count; $c++) { $old += $cells.Item($c).Width; $total += $cells.Item($c).Width }
        for ($c = 1; $c -le $cells.Count; $c++) {
            $cells.Item($c).Width = [math]::Round($widthPt * $old[$c - 1] / $total, 1)
        }
    }
}

if ($OutDocx) {
    $doc.SaveAs2($OutDocx, 16)
} else {
    $doc.Save()
    $OutDocx = $Docx
}

if ($ExportPdf) {
    $pdf = [IO.Path]::ChangeExtension($OutDocx, '.pdf')
    $doc.ExportAsFixedFormat($pdf, 17)
}

"修图 {0} 张（宽 {1}cm 等比）；正文框宽 {2:N2}cm；输出 {3}" -f $fixed, $ImageWidthCm, $ContentWidthCm, $OutDocx
} finally {
    if ($doc) { $doc.Close(0) }
    if ($word) { $word.Quit(0) }
}
