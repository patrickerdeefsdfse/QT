param(
    [int]$Port = 8501,
    [string]$Code = "",
    [int]$WaitSeconds = 60
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

$RuntimeDir = Join-Path $Root "runtime\share"
$ToolsDir = Join-Path $Root "tools"
$StatePath = Join-Path $RuntimeDir "share_state.json"
$StreamlitOutLog = Join-Path $RuntimeDir "streamlit.out.log"
$StreamlitErrLog = Join-Path $RuntimeDir "streamlit.err.log"
$TunnelOutLog = Join-Path $RuntimeDir "cloudflared.out.log"
$TunnelErrLog = Join-Path $RuntimeDir "cloudflared.err.log"

function New-ShareCode {
    $alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    $chars = New-Object System.Collections.Generic.List[char]
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $buffer = New-Object byte[] 1
        while ($chars.Count -lt 6) {
            $rng.GetBytes($buffer)
            $chars.Add($alphabet[[int]$buffer[0] % $alphabet.Length])
        }
    }
    finally {
        $rng.Dispose()
    }
    -join $chars
}

function Stop-OldShare {
    if (!(Test-Path $StatePath)) {
        return
    }
    try {
        $state = Get-Content -Raw -Encoding UTF8 $StatePath | ConvertFrom-Json
        foreach ($pidValue in @($state.streamlit_pid, $state.cloudflared_pid)) {
            if ($pidValue) {
                Stop-Process -Id ([int]$pidValue) -Force -ErrorAction SilentlyContinue
            }
        }
    }
    catch {
    }
    Remove-Item $StatePath -ErrorAction SilentlyContinue
}

function Get-Cloudflared {
    $found = (Get-Command cloudflared -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -ErrorAction SilentlyContinue)
    if (![string]::IsNullOrWhiteSpace($found)) {
        return $found
    }
    New-Item -ItemType Directory -Force -Path $ToolsDir | Out-Null
    $local = Join-Path $ToolsDir "cloudflared.exe"
    if (!(Test-Path $local)) {
        Write-Host "Downloading Cloudflare Tunnel..." -ForegroundColor Cyan
        $url = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
        Invoke-WebRequest -Uri $url -OutFile $local
    }
    return $local
}

New-Item -ItemType Directory -Force -Path $RuntimeDir | Out-Null
Stop-OldShare
Remove-Item $StreamlitOutLog, $StreamlitErrLog, $TunnelOutLog, $TunnelErrLog -ErrorAction SilentlyContinue

if ([string]::IsNullOrWhiteSpace($Code)) {
    $Code = New-ShareCode
}

$Python = (Get-Command python -ErrorAction Stop).Source
$Cloudflared = Get-Cloudflared
$LocalUrl = "http://127.0.0.1:$Port"

$env:TIANYUAN_SHARE_CODE = $Code
$StreamlitArgs = @(
    "-m", "streamlit", "run", "app.py",
    "--server.headless", "true",
    "--server.address", "127.0.0.1",
    "--server.port", "$Port",
    "--server.enableCORS", "false",
    "--server.enableXsrfProtection", "false"
)
$Streamlit = Start-Process `
    -FilePath $Python `
    -ArgumentList $StreamlitArgs `
    -WorkingDirectory $Root `
    -WindowStyle Hidden `
    -RedirectStandardOutput $StreamlitOutLog `
    -RedirectStandardError $StreamlitErrLog `
    -PassThru

$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    try {
        Invoke-WebRequest -Uri $LocalUrl -UseBasicParsing -TimeoutSec 2 | Out-Null
        $ready = $true
        break
    }
    catch {
        Start-Sleep -Seconds 1
    }
}
if (-not $ready) {
    Stop-Process -Id $Streamlit.Id -Force -ErrorAction SilentlyContinue
    throw "Local Streamlit service start timed out."
}

$Tunnel = Start-Process `
    -FilePath $Cloudflared `
    -ArgumentList @("tunnel", "--url", $LocalUrl, "--no-autoupdate") `
    -WorkingDirectory $Root `
    -WindowStyle Hidden `
    -RedirectStandardOutput $TunnelOutLog `
    -RedirectStandardError $TunnelErrLog `
    -PassThru

$PublicUrl = $null
$pattern = "https://[-a-zA-Z0-9.]+\.trycloudflare\.com"
for ($i = 0; $i -lt $WaitSeconds; $i++) {
    $combined = ""
    if (Test-Path $TunnelOutLog) {
        $combined += Get-Content -Raw -Encoding UTF8 $TunnelOutLog
    }
    if (Test-Path $TunnelErrLog) {
        $combined += "`n" + (Get-Content -Raw -Encoding UTF8 $TunnelErrLog)
    }
    $match = [regex]::Match($combined, $pattern)
    if ($match.Success) {
        $PublicUrl = $match.Value
        break
    }
    if ($Tunnel.HasExited) {
        throw "Cloudflare Tunnel exited early. Check $TunnelErrLog"
    }
    Start-Sleep -Seconds 1
}

if ([string]::IsNullOrWhiteSpace($PublicUrl)) {
    throw "Timed out waiting for trycloudflare URL. Check $TunnelErrLog"
}

$state = [ordered]@{
    url = $PublicUrl
    access_code = $Code
    local_url = $LocalUrl
    port = $Port
    streamlit_pid = $Streamlit.Id
    cloudflared_pid = $Tunnel.Id
    started_at = (Get-Date).ToString("s")
}
$state | ConvertTo-Json | Set-Content -Encoding UTF8 $StatePath

Write-Host ""
Write-Host "Tianyuan is shared temporarily." -ForegroundColor Green
Write-Host "URL: $PublicUrl" -ForegroundColor Cyan
Write-Host "Access code: $Code" -ForegroundColor Yellow
Write-Host "Stop sharing: powershell -ExecutionPolicy Bypass -File scripts\stop_tianyuan_share.ps1" -ForegroundColor DarkGray
Write-Host ""
