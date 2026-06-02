$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

$RuntimeDir = Join-Path $Root "runtime\share"
$StatePath = Join-Path $RuntimeDir "share_state.json"

if (!(Test-Path $StatePath)) {
    Write-Host "No active Tianyuan share state found." -ForegroundColor Yellow
    return
}

$state = Get-Content -Raw -Encoding UTF8 $StatePath | ConvertFrom-Json
foreach ($pidValue in @($state.streamlit_pid, $state.cloudflared_pid)) {
    if ($pidValue) {
        Stop-Process -Id ([int]$pidValue) -Force -ErrorAction SilentlyContinue
    }
}
Remove-Item $StatePath -ErrorAction SilentlyContinue
Write-Host "Tianyuan temporary share stopped." -ForegroundColor Green
