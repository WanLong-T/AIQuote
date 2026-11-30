[CmdletBinding()]
param(
    [ValidateRange(1024, 65535)][int]$PortalPort = 3000,
    [ValidateRange(1024, 65535)][int]$ModulePort = 3003,
    [ValidateRange(1024, 65535)][int]$ApiPort = 9103
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$localSettings = Join-Path $root 'module3.local.ps1'
if (Test-Path -LiteralPath $localSettings) { . $localSettings }
$business = Join-Path $root 'modules\module-3\runtime'
$python = if ($env:AIQUOTE_PYTHON) { $env:AIQUOTE_PYTHON } else { Join-Path $root '.venv\Scripts\python.exe' }
$apiEntry = Join-Path $root 'modules\module-3\backend\workbench_api.py'
if (-not (Test-Path -LiteralPath (Join-Path $root 'node_modules') -PathType Container)) {
    throw 'Dependencies missing. Run npm install in this directory.'
}
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Local Python runtime is missing.' }
if ($PortalPort -eq $ModulePort) { throw 'Portal and module ports must differ.' }
if (Get-NetTCPConnection -LocalPort $PortalPort -State Listen -ErrorAction SilentlyContinue) {
    $PortalPort = 3010
    while (Get-NetTCPConnection -LocalPort $PortalPort -State Listen -ErrorAction SilentlyContinue) { $PortalPort++ }
    Write-Host "Portal port was busy. Using $PortalPort."
}
if (Get-NetTCPConnection -LocalPort $ModulePort -State Listen -ErrorAction SilentlyContinue) {
    $ModulePort = 3013
    while (Get-NetTCPConnection -LocalPort $ModulePort -State Listen -ErrorAction SilentlyContinue) { $ModulePort++ }
    Write-Host "Module port was busy. Using $ModulePort."
}
if ($PortalPort -eq $ModulePort) { throw 'Portal and module ports must differ.' }
if (Get-NetTCPConnection -LocalPort $ApiPort -State Listen -ErrorAction SilentlyContinue) { throw "API port $ApiPort is already in use." }

$npm = (Get-Command npm.cmd -ErrorAction Stop).Source
$env:AIQUOTE_BUSINESS_ROOT = $business
$env:QCLI_BID_TEMPLATE_ANALYSIS_API_BASE = "http://127.0.0.1:$ApiPort/api/module3"
$env:QCLI_BID_TEMPLATE_ANALYSIS_URL = "http://127.0.0.1:$ModulePort"
$env:VITE_DEV_PORT = [string]$PortalPort
$api = Start-Process -FilePath $python -ArgumentList @('-B', '-X', 'utf8', $apiEntry, '--port', [string]$ApiPort) -WorkingDirectory $root -WindowStyle Hidden -PassThru
$portal = Start-Process -FilePath $npm -ArgumentList @('--workspace', '@aiquote/portal', 'run', 'dev') -WorkingDirectory $root -WindowStyle Hidden -PassThru
function Stop-ProjectListener([int]$port) {
    $listeners = @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
    foreach ($listener in $listeners) {
        $process = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)" -ErrorAction SilentlyContinue
        if ($process -and $process.CommandLine -like "*$root*quasar.js*") {
            Stop-Process -Id $listener.OwningProcess -Force -ErrorAction SilentlyContinue
        }
    }
}
try {
    Write-Host "Portal: http://127.0.0.1:$PortalPort/#/template"
    Write-Host "Module 3: http://127.0.0.1:$ModulePort/#/"
    Write-Host 'Press Ctrl+C to stop.'
    $env:VITE_DEV_PORT = [string]$ModulePort
    & $npm --workspace '@aiquote/bid-template-analysis' run dev
} finally {
    if ($portal -and -not $portal.HasExited) { Stop-Process -Id $portal.Id -ErrorAction SilentlyContinue }
    if ($api -and -not $api.HasExited) { Stop-Process -Id $api.Id -ErrorAction SilentlyContinue }
    Stop-ProjectListener $PortalPort
    Stop-ProjectListener $ModulePort
}
