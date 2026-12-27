$ErrorActionPreference = 'Stop'
$root = 'C:\MC\BEE'
$bat = Join-Path $root 'start-BEE.bat'
if (!(Test-Path -LiteralPath $bat -PathType Leaf)) { exit 1 }
$owner = (Get-NetTCPConnection -LocalPort 25575 -State Listen | Select-Object -ExpandProperty OwningProcess -Unique)
$game = (Get-NetTCPConnection -LocalPort 23333 -State Listen | Select-Object -ExpandProperty OwningProcess -Unique)
if (@($owner).Count -ne 1 -or @($game).Count -ne 1 -or $game -ne $owner) { exit 2 }
$old = Get-Process -Id $owner
if ($old.ProcessName -notin 'java','javaw') { exit 3 }
[Console]::WriteLine('READY')
if ([Console]::ReadLine() -ne 'WAIT') { exit 4 }
if (!$old.WaitForExit(120000)) { exit 5 }
Start-Sleep -Seconds 3
if (Get-NetTCPConnection -State Listen -LocalPort 23333,25575 -ErrorAction SilentlyContinue) { exit 6 }
Start-Process -FilePath "$env:SystemRoot\System32\cmd.exe" -ArgumentList '/c C:\MC\BEE\start-BEE.bat' -WorkingDirectory $root
exit 0
