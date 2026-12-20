# Synthetic COM-shaped rows only. No Word instance or student data required.
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '../assets/scripts/layout_helpers.ps1')
function New-TestLabRow([double[]]$Widths) {
    [pscustomobject]@{ Cells = @($Widths | ForEach-Object { [pscustomobject]@{ Width = $_ * 28.3465 } }) }
}
$rows = @((New-TestLabRow @(2, 7, 6)), (New-TestLabRow @(9, 8)))
$width = Get-LabTableWidthCm ([pscustomobject]@{ Rows = $rows })
if ([math]::Abs($width - 17) -gt 0.001) { throw 'Expected widest complete row' }
if ($null -ne (Get-LabTableWidthCm ([pscustomobject]@{ Rows = @() }))) { throw 'Unknown width passed' }
$text = "见图 2-1 的结果和表 2-1。"+[char]13+"图 2-1　样例"+[char]7+"表2-1 项目"+[char]13+"正文引用图 2-1。"
if ((Get-LabCaptionCount $text '图') -ne 1 -or (Get-LabCaptionCount $text '表') -ne 1) {
    throw 'Body references were counted as captions'
}
'PASS: table geometry, unavailable width, caption candidates'
