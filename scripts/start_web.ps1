param([ValidateRange(1, 65535)][int]$Port = 4001, [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$pythonPath = Join-Path $PWD '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $pythonPath -PathType Leaf)) {
    throw "找不到项目Python，未停止现有服务：$pythonPath"
}
$env:PYTHONPATH = Join-Path $PWD 'src'
& (Join-Path $PSScriptRoot 'stop_web.ps1') -Port $Port -ForRestart
$browserJob = $null
if (-not $NoBrowser) {
    $browserJob = Start-Job -ArgumentList "http://127.0.0.1:$Port" -ScriptBlock {
        param($Url)
        $deadline = [DateTime]::UtcNow.AddSeconds(60)
        while ([DateTime]::UtcNow -lt $deadline) {
            try {
                $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
                if ($response.StatusCode -eq 200) {
                    Start-Process $Url
                    return
                }
            } catch {
                # The foreground server is still starting.
            }
            Start-Sleep -Milliseconds 300
        }
        Write-Warning "服务在60秒内未就绪，未自动打开浏览器：$Url"
    }
}
try {
    & $pythonPath -B -m modou.web --port $Port
    if ($LASTEXITCODE -ne 0) { throw "审核服务退出码：$LASTEXITCODE" }
} finally {
    if ($browserJob) {
        Stop-Job -Job $browserJob
        Receive-Job -Job $browserJob
        Remove-Job -Job $browserJob
    }
}
