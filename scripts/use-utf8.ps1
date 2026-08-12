# Switch the current PowerShell session to UTF-8 for repository work.
# Dot-source this file to keep the settings in your current shell:
#   . .\scripts\use-utf8.ps1

[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)

$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

if ($PSVersionTable.PSVersion.Major -lt 7) {
    chcp 65001 | Out-Null
}

Write-Host "UTF-8 console enabled. Test: 中文 / osu! / MC百科"
