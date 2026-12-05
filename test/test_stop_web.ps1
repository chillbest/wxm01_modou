$ErrorActionPreference = 'Stop'
$stopScript = Join-Path (Split-Path $PSScriptRoot -Parent) 'scripts/stop_web.ps1'
$pythonPath = Join-Path (Split-Path $PSScriptRoot -Parent) '.venv\Scripts\python.exe'
$global:stopWebTestconnections = @()
$global:stopWebTestcommands = @{}
$global:stopWebTeststopped = @()
$global:stopWebTestdenyRead = $false
$global:stopWebPopups = @()
$global:stopWebTestHoldPort = $false
$global:stopWebTestClock = [datetime]::UtcNow
function Get-Date { $global:stopWebTestClock }
function Start-Sleep {
    param($Milliseconds)
    $global:stopWebTestClock = $global:stopWebTestClock.AddMilliseconds($Milliseconds)
}
function New-Object {
    param($ComObject)
    if ($ComObject -ne 'WScript.Shell') { throw 'Unexpected COM object' }
    $popup = [pscustomobject]@{}
    $popup | Add-Member -MemberType ScriptMethod -Name Popup -Value {
        param($Message, $Timeout, $Title, $Icon)
        $global:stopWebPopups += [pscustomobject]@{Message=$Message; Icon=$Icon}
    }
    $popup
}
function Get-NetTCPConnection {
    if ($global:stopWebTestdenyRead) { throw 'access denied' }
    $global:stopWebTestconnections
}
function Get-CimInstance {
    param($ClassName, $Filter, $ErrorAction)
    $idValue = [int]($Filter -replace 'ProcessId=', '')
    if ($global:stopWebTestcommands.ContainsKey($idValue)) {
        [pscustomobject]@{ CommandLine = $global:stopWebTestcommands[$idValue] }
    }
}
function Stop-Process {
    param($Id, $ErrorAction)
    $global:stopWebTeststopped += $Id
    if (-not $global:stopWebTestHoldPort) {
        $global:stopWebTestconnections = @($global:stopWebTestconnections | Where-Object OwningProcess -ne $Id)
    }
}
function Assert-True($Condition, $Message) {
    if (-not $Condition) { throw $Message }
}
function Assert-Rejected {
    $rejected = $false
    try { & $stopScript } catch { $rejected = $true }
    Assert-True $rejected 'Expected refusal'
    Assert-True ($global:stopWebTeststopped.Count -eq 0) 'An unrelated process was stopped'
}

& $stopScript
Assert-True ($global:stopWebTeststopped.Count -eq 0) 'No listener must be a no-op'
Assert-True ($global:stopWebPopups[-1].Message -eq '魔豆解析脚本未在运行，无需关闭') 'Missing idle popup'
$global:stopWebTestconnections = @([pscustomobject]@{LocalPort=4001;State='Listen';OwningProcess=123})
$global:stopWebTestcommands[123] = '"' + $pythonPath + '" -B -m modou.web --port 4001'
& $stopScript -WhatIf
Assert-True ($global:stopWebTeststopped.Count -eq 0) 'WhatIf stopped a process'
Assert-True ($global:stopWebPopups.Count -eq 1) 'WhatIf opened a popup'
& $stopScript
Assert-True ($global:stopWebTeststopped.Count -eq 1 -and $global:stopWebTeststopped[0] -eq 123) 'Correct listener was not stopped'
Assert-True ($global:stopWebPopups[-1].Message -eq '成功关闭魔豆解析脚本') 'Missing success popup'
$global:stopWebTeststopped = @()
$global:stopWebTestconnections = @([pscustomobject]@{LocalPort=4001;State='Listen';OwningProcess=123})
foreach ($cmd in @('python.exe -m modou.web', '"' + $pythonPath + '" -m modou.web.other', '"' + $pythonPath + '" -m other')) {
    $global:stopWebTestcommands[123] = $cmd
    Assert-Rejected
}
$global:stopWebTestcommands[123] = '"' + $pythonPath + '" -m modou.web'
$global:stopWebTestconnections += [pscustomobject]@{LocalPort=4001;State='Listen';OwningProcess=124}
$global:stopWebTestcommands[124] = 'other.exe'
Assert-Rejected
Assert-True ($global:stopWebPopups[-1].Message -like '*不属于本项目审核服务*') 'Failure popup omitted the reason'
$global:stopWebTestconnections = @([pscustomobject]@{LocalPort=4010;State='Listen';OwningProcess=123})
& $stopScript -Port 4010
Assert-True ($global:stopWebTeststopped.Count -eq 1) 'Custom port did not work'
$global:stopWebTeststopped = @()
$global:stopWebTestdenyRead = $true
Assert-Rejected
Assert-True ($global:stopWebPopups[-1].Icon -eq 16 -and $global:stopWebPopups[-1].Message -like '*access denied*') 'Missing access failure popup'
$previousCount = $global:stopWebPopups.Count
try { & $stopScript -NoPopup } catch {}
Assert-True ($global:stopWebPopups.Count -eq $previousCount) 'NoPopup opened a popup'
$global:stopWebTestdenyRead = $false
$global:stopWebTestHoldPort = $true
$global:stopWebTestconnections = @([pscustomobject]@{LocalPort=4001;State='Listen';OwningProcess=123})
foreach ($restart in @($false, $true)) {
    $clockBefore = $global:stopWebTestClock
    $previousCount = $global:stopWebPopups.Count
    $timedOut = $false
    try { & $stopScript -ForRestart:$restart } catch [TimeoutException] { $timedOut = $true }
    Assert-True ($timedOut -and ($global:stopWebTestClock - $clockBefore).TotalSeconds -eq 60) 'Timeout must occur at 60 seconds'
    Assert-True ($global:stopWebPopups.Count -eq $previousCount + 1 -and $global:stopWebPopups[-1].Icon -eq 16) 'Missing timeout popup'
    Assert-True ($global:stopWebPopups[-1].Message -like '*60秒*4001*123*') 'Timeout popup omitted the port or PID'
}
Write-Host 'PASS: stop_web mocked process checks'
