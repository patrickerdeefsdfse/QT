param(
    [int]$Port = 8501,
    [string]$Code = "",
    [switch]$SkipDownload
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

function New-ShareCode {
    $alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    $chars = New-Object System.Collections.Generic.List[char]
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $buffer = New-Object byte[] 1
        while ($chars.Count -lt 6) {
            $rng.GetBytes($buffer)
            $index = [int]$buffer[0] % $alphabet.Length
            $chars.Add($alphabet[$index])
        }
    }
    finally {
        $rng.Dispose()
    }
    -join $chars
}

if ([string]::IsNullOrWhiteSpace($Code)) {
    $Code = New-ShareCode
}

$Python = (Get-Command python -ErrorAction Stop).Source
$ToolsDir = Join-Path $Root "tools"
$Cloudflared = (Get-Command cloudflared -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -ErrorAction SilentlyContinue)
if ([string]::IsNullOrWhiteSpace($Cloudflared)) {
    New-Item -ItemType Directory -Force -Path $ToolsDir | Out-Null
    $Cloudflared = Join-Path $ToolsDir "cloudflared.exe"
    if (!(Test-Path $Cloudflared)) {
        if ($SkipDownload) {
            throw "cloudflared is not installed and -SkipDownload was specified. Install cloudflared or remove -SkipDownload."
        }
        Write-Host "Downloading Cloudflare Tunnel..." -ForegroundColor Cyan
        $Url = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
        Invoke-WebRequest -Uri $Url -OutFile $Cloudflared
    }
}

Write-Host ""
Write-Host "Tianyuan temporary share mode" -ForegroundColor Magenta
Write-Host "Access code: $Code" -ForegroundColor Yellow
Write-Host "Send your friend the https://*.trycloudflare.com URL below plus the access code." -ForegroundColor Cyan
Write-Host "Press Ctrl+C in this window after the demo; the script will try to stop local Streamlit." -ForegroundColor DarkGray
Write-Host ""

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
    -PassThru

try {
    $LocalUrl = "http://127.0.0.1:$Port"
    Write-Host "Starting local service: $LocalUrl" -ForegroundColor Cyan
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
        throw "Local Streamlit service start timed out."
    }

    Write-Host ""
    Write-Host "Cloudflare Tunnel output follows. Copy the https://*.trycloudflare.com URL:" -ForegroundColor Green
    Write-Host ""
    & $Cloudflared tunnel --url $LocalUrl
}
finally {
    if ($Streamlit -and !$Streamlit.HasExited) {
        Stop-Process -Id $Streamlit.Id -Force -ErrorAction SilentlyContinue
    }
}
