# 报告版式自检：量页数、图片缩放比例、表格宽度、正文文字边界、逐页墨迹与内容底边
# 用法：pwsh -File check_layout.ps1 -Docx "报告.docx" [-Pdf "报告.pdf"] [-ImageWidthCm 5]
# 需要 Windows、Word、poppler 的 pdftoppm/pdftotext。比例校验另需 Python、Pillow。
param(
    [Parameter(Mandatory = $true)][string]$Docx,
    [string]$Pdf = '',                  # 留空表示由脚本从 docx 现导一份 PDF 再量，避免量到旧 PDF
    [double]$ImageWidthCm = 0,          # 传 0 表示不检查图片宽度是否达标
    [double]$MinInkRatio = 0.03,        # 单页墨迹低于此值提示“偏空”
    [int]$Dpi = 60
)

Add-Type -AssemblyName System.Drawing
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'layout_helpers.ps1')
$Docx = (Resolve-Path -LiteralPath $Docx).Path
if ($Pdf) { $Pdf = (Resolve-Path -LiteralPath $Pdf).Path }

$tmp = Join-Path $env:TEMP ("layout-check-" + [Guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Force -Path $tmp | Out-Null

$result = [ordered]@{}
$word = $null
$doc = $null
try {
try {

# ---------- 1. Word 侧属性：页数、图、表、图片比例 ----------
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
$word.AutomationSecurity = 3
$doc = $word.Documents.Open($Docx, $false, $true, $false)

# 现导一份 PDF，保证页面数据与当前 docx 同版本
if (-not $Pdf) {
    $Pdf = Join-Path $tmp 'layout-check.pdf'
    $doc.ExportAsFixedFormat($Pdf, 17)
}
$result['docx'] = $Docx
$result['pages'] = $doc.ComputeStatistics(2)
$result['paragraphs'] = $doc.Paragraphs.Count
$result['tables'] = $doc.Tables.Count

$textWidthCm = ($doc.PageSetup.PageWidth - $doc.PageSetup.LeftMargin - $doc.PageSetup.RightMargin) / 28.3465
$result['text_width_cm'] = [math]::Round($textWidthCm, 2)

$tableInfo = @()
for ($k = 1; $k -le $doc.Tables.Count; $k++) {
    $t = $doc.Tables.Item($k)
    $width = Get-LabTableWidthCm $t
    $tableInfo += [pscustomobject]@{
        table  = $k
        rows   = $t.Rows.Count
        cols   = $t.Columns.Count
        width  = if ($width) { [math]::Round($width, 2) } else { $null }
        ok     = if ($width) { $width -le ($textWidthCm + 0.2) } else { $null }
    }
}
$result['tables_detail'] = $tableInfo

$imgInfo = @()
$reference = @(Get-LabPictureGeometry $Docx $doc.InlineShapes.Count)

for ($k = 1; $k -le $doc.InlineShapes.Count; $k++) {
    $s = $doc.InlineShapes.Item($k)
    $w = $s.Width / 28.3465
    $h = $s.Height / 28.3465
    $ratio = if ($h -gt 0) { [math]::Round($w / $h, 3) } else { 0 }
    $entry = if ($reference.Count) { $reference[$k - 1] } else { $null }
    $fileRatio = $entry.expected
    $imgInfo += [pscustomobject]@{
        index      = $k
        width_cm   = [math]::Round($w, 2)
        height_cm  = [math]::Round($h, 2)
        ratio      = $ratio
        file_ratio = $fileRatio
        cropped    = $entry.cropped
        not_distorted = if ($fileRatio -and $h -gt 0) {
            $entry.ok -and ([math]::Abs($w / $h / $fileRatio - 1) -le 0.02)
        } else { $null }
        width_ok   = if ($ImageWidthCm -gt 0) { [math]::Abs($w - $ImageWidthCm) -le 0.3 } else { $null }
        centered   = ($s.Range.ParagraphFormat.Alignment -eq 1)
    }
}
$result['images'] = $doc.InlineShapes.Count
$result['images_detail'] = $imgInfo
$result['media_ratio_source'] = 'r:embed + a:srcRect，null 表示未核验'
$result['unverified_ratios'] = @($imgInfo | Where-Object { $null -eq $_.not_distorted }).Count

$text = $doc.Content.Text
$result['figure_captions'] = Get-LabCaptionCount $text '图'
$result['table_captions'] = Get-LabCaptionCount $text '表'
$result['leftover_markers'] = ([regex]::Matches($text, '\[\[IMG\d+\]\]|\[\[TABLE\d\]\]|§')).Count
} finally {
    if ($doc) { $doc.Close(0) }
    if ($word) { $word.Quit(0) }
}

# ---------- 2. PDF 侧属性：文字边界、逐页墨迹与内容底边 ----------
if (Test-Path $Pdf) {
    pdftotext -bbox-layout $Pdf (Join-Path $tmp 'bbox.xml') 2>$null
    if ($LASTEXITCODE -ne 0) { throw 'pdftotext failed' }
    $minx = $null; $maxx = $null
    if (Test-Path (Join-Path $tmp 'bbox.xml')) {
        [xml]$bx = Get-Content (Join-Path $tmp 'bbox.xml') -Raw -Encoding UTF8
        foreach ($wd in $bx.GetElementsByTagName('word')) {
            $a = [double]$wd.GetAttribute('xMin'); $b = [double]$wd.GetAttribute('xMax')
            if ($null -eq $minx -or $a -lt $minx) { $minx = $a }
            if ($null -eq $maxx -or $b -gt $maxx) { $maxx = $b }
        }
    }
    $result['text_x_min_pt'] = if ($null -ne $minx) { [math]::Round($minx, 1) } else { $null }
    $result['text_x_max_pt'] = if ($null -ne $maxx) { [math]::Round($maxx, 1) } else { $null }

    pdftoppm -r $Dpi -png $Pdf (Join-Path $tmp 'p') 2>$null
    if ($LASTEXITCODE -ne 0) { throw 'pdftoppm failed' }
    $pages = @()
    Get-ChildItem (Join-Path $tmp 'p-*.png') | Sort-Object Name | ForEach-Object {
        $bmp = [Drawing.Bitmap]::FromFile($_.FullName)
        $ink = 0; $tot = 0; $bottom = 0; $left = $bmp.Width; $right = 0
        for ($y = 0; $y -lt $bmp.Height; $y += 3) {
            for ($x = 0; $x -lt $bmp.Width; $x += 3) {
                $tot++
                $c = $bmp.GetPixel($x, $y)
                if (($c.R + $c.G + $c.B) -lt 700) {
                    $ink++
                    if ($y -gt $bottom) { $bottom = $y }
                    if ($x -lt $left) { $left = $x }
                    if ($x -gt $right) { $right = $x }
                }
            }
        }
        $ratio = if ($tot -gt 0) { $ink / $tot } else { 0 }
        $pages += [pscustomobject]@{
            page      = $_.BaseName
            ink       = [math]::Round($ratio, 4)
            too_empty = ($ratio -lt $MinInkRatio)
            bottom_px = $bottom
            page_h_px = $bmp.Height
            x_range   = "$left-$right"
        }
        $bmp.Dispose()
    }
    if ($pages.Count -ne $result.pages) { throw 'PDF 与 Word 页数不一致' }
    $result['pdf'] = $Pdf
    $result['pages_detail'] = $pages
}

$result | ConvertTo-Json -Depth 6
} finally {
    $actual = [IO.Path]::GetFullPath($tmp)
    if ((Split-Path $actual -Parent) -eq [IO.Path]::GetFullPath($env:TEMP).TrimEnd('\', '/') -and
        (Split-Path $actual -Leaf) -match '^layout-check-[a-f0-9]{8}$') {
        Remove-Item -LiteralPath $actual -Recurse -Force
    }
}
