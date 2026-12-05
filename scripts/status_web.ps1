param([ValidateRange(1, 65535)][int]$Port = 4001)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
$commandPattern = '^\s*"?' + [regex]::Escape($pythonPath) + '"?\s+(?:-B\s+)?-m\s+modou\.web(?:\s|$)'

$icon = 64
try {
    $listeners = @(Get-NetTCPConnection -ErrorAction Stop | Where-Object {
        $_.LocalPort -eq $Port -and $_.State -eq 'Listen'
    })
    if ($listeners.Count -eq 0) {
        $message = "魔豆解析网站未运行。端口$Port 当前没有监听进程。"
    } else {
        $details = foreach ($serviceId in ($listeners | Select-Object -ExpandProperty OwningProcess -Unique)) {
            $process = Get-CimInstance Win32_Process -Filter "ProcessId=$serviceId" -ErrorAction Stop
            if (-not $process.CommandLine) {
                $icon = 48
                "端口$Port 由PID $serviceId 监听，但无法确认进程归属。"
                continue
            }
            $started = if ($process.CreationDate) { Get-Date $process.CreationDate -Format 'yyyy-MM-dd HH:mm:ss' } else { '未知' }
            if ($process.CommandLine -match $commandPattern) {
                "魔豆解析网站正在运行。端口${Port}，PID $serviceId，启动时间 ${started}。"
            } else {
                $icon = 48
                "端口$Port 被其他进程占用。进程 $($process.Name)，PID $serviceId，启动时间 ${started}。"
            }
        }
        $message = $details -join [Environment]::NewLine
    }
} catch {
    $icon = 16
    $message = "无法查询魔豆解析网站状态：$($_.Exception.Message)"
}

Write-Host $message
$shell = New-Object -ComObject WScript.Shell
[void]$shell.Popup($message, 0, '魔豆解析网站状态', $icon)
