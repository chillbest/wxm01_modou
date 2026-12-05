$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$scriptPath = Join-Path $root 'scripts/status_web.ps1'
$pythonPath = Join-Path $root '.venv\Scripts\python.exe'
$listeners = @()
$denyRead = $false
$processInfo = $null

function Get-NetTCPConnection {
    if ($denyRead) { throw 'access denied' }
    $listeners
}

function Get-CimInstance { $processInfo }

function New-Object {
    param($ComObject)
    if ($ComObject -ne 'WScript.Shell') { throw 'Unexpected COM object' }
    $popup = [pscustomobject]@{}
    $popup | Add-Member -MemberType ScriptMethod -Name Popup -Value {
        param($Message, $Timeout, $Title, $Icon)
        $global:statusWebTestResult = [pscustomobject]@{Message=$Message; Icon=$Icon}
    }
    $popup
}

function Assert-Result([string]$Pattern, [int]$Icon) {
    $result = $global:statusWebTestResult
    if ($result.Message -notlike $Pattern -or $result.Icon -ne $Icon) {
        throw "Unexpected result: $($result.Message)"
    }
}

& $scriptPath
Assert-Result '*未运行*4001*' 64
$listeners = @([pscustomobject]@{LocalPort=4010; State='Listen'; OwningProcess=123})
$processInfo = [pscustomobject]@{
    Name = 'python.exe'
    CommandLine = '"' + $pythonPath + '" -B -m modou.web --port 4010'
    CreationDate = [datetime]'2026-12-05 16:10:21'
}
& $scriptPath -Port 4010
Assert-Result '*正在运行*4010*123*2026-12-05 16:10:21*' 64
$processInfo.CommandLine = 'other.exe'
& $scriptPath -Port 4010
Assert-Result '*其他进程占用*123*' 48
$processInfo = $null
& $scriptPath -Port 4010
Assert-Result '*123*无法确认进程归属*' 48
$denyRead = $true
& $scriptPath -Port 4010
Assert-Result '*无法查询*access denied*' 16
Write-Host 'PASS: status_web popup checks'
