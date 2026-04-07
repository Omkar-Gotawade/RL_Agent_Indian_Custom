param(
    [Parameter(Mandatory=$true)]
    [string]$PingUrl,
    [Parameter(Mandatory=$false)]
    [string]$RepoDir = "."
)

$ErrorActionPreference = "Stop"
$DockerBuildTimeoutSeconds = 600
$passCount = 0

function Log([string]$msg) {
    Write-Host "[$(Get-Date -Format 'HH:mm:ss')] $msg"
}

function Pass([string]$msg) {
    Log "PASSED -- $msg"
    $script:passCount += 1
}

function Fail([string]$msg) {
    Log "FAILED -- $msg"
}

function Hint([string]$msg) {
    Write-Host "  Hint: $msg"
}

function Stop-At([string]$step) {
    Write-Host ""
    Write-Host "Validation stopped at $step. Fix the above before continuing."
    exit 1
}

if (-not (Test-Path $RepoDir)) {
    Write-Host "Error: directory '$RepoDir' not found"
    exit 1
}

$resolvedRepo = (Resolve-Path $RepoDir).Path
$PingUrl = $PingUrl.TrimEnd('/')

Write-Host ""
Write-Host "========================================"
Write-Host "  OpenEnv Submission Validator"
Write-Host "========================================"
Log "Repo:     $resolvedRepo"
Log "Ping URL: $PingUrl"
Write-Host ""

Log "Step 1/3: Pinging HF Space ($PingUrl/reset) ..."

$headers = @{ "Content-Type" = "application/json" }
if ($env:HF_TOKEN) {
    $headers["Authorization"] = "Bearer $($env:HF_TOKEN)"
}

try {
    $response = Invoke-WebRequest -Method Post -Uri "$PingUrl/reset" -Headers $headers -Body "{}" -TimeoutSec 30
    if ($response.StatusCode -eq 200) {
        Pass "HF Space is live and responds to /reset"
    } else {
        Fail "HF Space /reset returned HTTP $($response.StatusCode) (expected 200)"
        Stop-At "Step 1"
    }
}
catch {
    $statusCode = $null
    if ($_.Exception.Response -and $_.Exception.Response.StatusCode) {
        $statusCode = [int]$_.Exception.Response.StatusCode
    }

    if ($statusCode) {
        Fail "HF Space /reset returned HTTP $statusCode (expected 200)"
        if ($statusCode -eq 401 -or $statusCode -eq 403) {
            Hint "Set HF_TOKEN in your shell before running the validator."
        }
    } else {
        Fail "HF Space not reachable (connection failed or timed out)"
        Hint "Check your network connection and that the Space is running."
    }
    Stop-At "Step 1"
}

Log "Step 2/3: Running docker build ..."

$docker = Get-Command docker -ErrorAction SilentlyContinue
if (-not $docker) {
    Fail "docker command not found"
    Hint "Install Docker: https://docs.docker.com/get-docker/"
    Stop-At "Step 2"
}

if (Test-Path (Join-Path $resolvedRepo "Dockerfile")) {
    $dockerContext = $resolvedRepo
}
elseif (Test-Path (Join-Path $resolvedRepo "server/Dockerfile")) {
    $dockerContext = Join-Path $resolvedRepo "server"
}
else {
    Fail "No Dockerfile found in repo root or server/ directory"
    Stop-At "Step 2"
}

Log "  Found Dockerfile in $dockerContext"

$job = Start-Job -ScriptBlock {
    param($ctx)
    docker build $ctx 2>&1 | Out-String
} -ArgumentList $dockerContext

if (-not (Wait-Job $job -Timeout $DockerBuildTimeoutSeconds)) {
    Stop-Job $job | Out-Null
    Receive-Job $job | Out-Null
    Remove-Job $job | Out-Null
    Fail "Docker build failed (timeout=${DockerBuildTimeoutSeconds}s)"
    Stop-At "Step 2"
}

$buildOutput = Receive-Job $job
$buildState = $job.State
Remove-Job $job | Out-Null

if ($buildState -eq "Completed") {
    Pass "Docker build succeeded"
} else {
    Fail "Docker build failed"
    $buildOutput -split "`n" | Select-Object -Last 20 | ForEach-Object { Write-Host $_ }
    Stop-At "Step 2"
}

Log "Step 3/3: Running openenv validate ..."

$openenvCmd = $null
$candidate1 = Join-Path $resolvedRepo ".venv/Scripts/openenv.exe"
if (Test-Path $candidate1) {
    $openenvCmd = $candidate1
} else {
    $globalOpenenv = Get-Command openenv -ErrorAction SilentlyContinue
    if ($globalOpenenv) {
        $openenvCmd = $globalOpenenv.Source
    }
}

if (-not $openenvCmd) {
    Fail "openenv command not found"
    Hint "Install it: .venv/Scripts/python.exe -m pip install openenv-core"
    Stop-At "Step 3"
}

Push-Location $resolvedRepo
try {
    $validateOutput = & $openenvCmd validate 2>&1 | Out-String
    if ($LASTEXITCODE -eq 0) {
        Pass "openenv validate passed"
        if ($validateOutput.Trim()) {
            Log "  $validateOutput"
        }
    } else {
        Fail "openenv validate failed"
        Write-Host $validateOutput
        Stop-At "Step 3"
    }
}
finally {
    Pop-Location
}

Write-Host ""
Write-Host "========================================"
Write-Host "  All 3/3 checks passed!"
Write-Host "  Your submission is ready to submit."
Write-Host "========================================"
Write-Host ""

exit 0
