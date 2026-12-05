[CmdletBinding(SupportsShouldProcess)]
param([ValidateRange(1, 65535)][int]$Port = 4001, [switch]$NoPopup, [switch]$ForRestart)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
$commandPattern = '^\s*"?' + [regex]::Escape($pythonPath) + '"?\s+(?:-B\s+)?-m\s+modou\.web(?:\s|$)'

function Show-StopResult {
    param([string]$Message, [switch]$Failed)
    if ($NoPopup -or $WhatIfPreference) { return }
    try {
        $shell = New-Object -ComObject WScript.Shell
        $icon = if ($Failed) { 16 } else { 64 }
        [void]$shell.Popup($Message, 0, '魔豆解析脚本', $icon)
    } catch {
        Write-Warning "无法显示结果弹窗：$($_.Exception.Message)"
    }
}

try {
    # Do not hide access failures as "already stopped" or stop an unrelated listener.
    $listeners = @(Get-NetTCPConnection -ErrorAction Stop | Where-Object {
        $_.LocalPort -eq $Port -and $_.State -eq 'Listen'
    })
    if ($listeners.Count -eq 0) {
        Write-Host "端口${Port}没有监听服务，无需关闭。"
        if (-not $ForRestart) { Show-StopResult "魔豆解析脚本未在运行，无需关闭" }
        return
    }
    $serviceIds = @($listeners | Select-Object -ExpandProperty OwningProcess -Unique)
    foreach ($serviceId in $serviceIds) {
        $processInfo = Get-CimInstance Win32_Process -Filter "ProcessId=$serviceId" -ErrorAction Stop
        if (-not $processInfo -or $processInfo.CommandLine -notmatch $commandPattern) {
            throw "端口${Port}的进程${serviceId}不属于本项目审核服务，未停止任何进程。"
        }
    }
    $stoppedIds = @()
    foreach ($serviceId in $serviceIds) {
        if ($PSCmdlet.ShouldProcess("本项目审核服务PID=$serviceId，端口=$Port", '停止进程')) {
            Stop-Process -Id $serviceId -ErrorAction Stop
            $stoppedIds += $serviceId
        }
    }
    if ($stoppedIds.Count -eq 0) { return }
    $timeoutSeconds = 60
    $deadline = (Get-Date).ToUniversalTime().AddSeconds($timeoutSeconds)
    while (@(Get-NetTCPConnection -ErrorAction Stop | Where-Object {
        $_.LocalPort -eq $Port -and $_.State -eq 'Listen'
    }).Count -gt 0) {
        if ((Get-Date).ToUniversalTime() -ge $deadline) {
            throw [TimeoutException]::new("等待${timeoutSeconds}秒后，端口${Port}仍被占用。已请求停止PID $($stoppedIds -join ', ')。")
        }
        Start-Sleep -Milliseconds 100
    }
    Write-Host "已停止审核服务：端口$Port，PID $($stoppedIds -join ', ')。"
    if ($ForRestart) {
        Show-StopResult "发现现有魔豆解析脚本已关闭"
    } else {
        Show-StopResult "成功关闭魔豆解析脚本"
    }
} catch {
    if (-not $ForRestart -or $_.Exception -is [TimeoutException]) {
        Show-StopResult "关闭魔豆解析脚本失败：$($_.Exception.Message)" -Failed
    }
    throw
}
