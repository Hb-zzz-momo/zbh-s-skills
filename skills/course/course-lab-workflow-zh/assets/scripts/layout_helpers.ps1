# Geometry helpers shared by the read-only audit and the optional copy editor.
function Get-LabTableWidthCm($Table) {
    try {
        $widths = foreach ($row in $Table.Rows) {
            $sum = 0.0
            foreach ($cell in $row.Cells) { $sum += $cell.Width }
            if ($sum -le 0) { return $null }
            $sum / 28.3465
        }
        if ($widths) { return ($widths | Measure-Object -Maximum).Maximum }
    } catch { return $null }
}

function Get-LabCaptionCount([string]$Text, [ValidateSet('图', '表')][string]$Label) {
    $pattern = '(?:^|[\r\n\x07])[ \t　]*' + $Label + '[ \t　]*\d+(?:[.－–-]\d+)*(?=[ \t　])'
    return ([regex]::Matches($Text, $pattern)).Count
}

function Get-LabPictureGeometry([string]$Docx, [int]$Count) {
    # 仅使用文档内部的图片引用和裁切框。无法一一对应时不猜测。
    if ($Count -eq 0) { return }
    try {
        $checker = Join-Path $PSScriptRoot '../../scripts/audit_report_format.py'
        $raw = & python -B $checker --docx $Docx --images-only
        if ($LASTEXITCODE -ne 0) { throw ($raw -join ' ') }
        $inline = @(($raw | ConvertFrom-Json).images | Where-Object { $_.kind -eq 'inline' })
        if ($inline.Count -ne $Count) { throw 'Word 与 DOCX 内嵌对象数量不同' }
        return $inline
    } catch {
        Write-Warning "未核实图片比例，请逐图复核。$($_.Exception.Message)"
    }
}
