<#
Research OS 自托管安装器（Windows 原生，GOAL-20261215-126 EC-09）。

与 `infra/selfhost/install.sh` **同键、同退出码语义、同幂等纪律**：
  0 = 成功；1 = 前置检查/安装失败；2 = 未知参数。
四件事，顺序即依赖：依赖检查（docker / docker info / compose >= 2.20 / buildx /
端口 / 磁盘约 10 GB）→ 差量写 `.env.selfhost`（已有值不动）→ 构建并启动
`infra/compose/selfhost.yaml` → 打印访问地址与安全边界。

用法：
  pwsh infra/selfhost/install.ps1
  $env:LLM_MAIN_KEY = "sk-..."; pwsh infra/selfhost/install.ps1
  pwsh infra/selfhost/install.ps1 -DryRun
  pwsh infra/selfhost/install.ps1 -Force
#>
[CmdletBinding()]
param(
    [switch]$Force,
    [switch]$DryRun,
    [switch]$Help
)

$ErrorActionPreference = "Stop"

if ($Help) {
    Get-Help $PSCommandPath -Detailed
    exit 0
}

$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
Set-Location $RootDir

$EnvFile = ".env.selfhost"
$ComposeFile = "infra/compose/selfhost.yaml"
$MinComposeMajor = 2
$MinComposeMinor = 20
$RequiredDiskGb = 10
$RequiredKeys = @(
    "RESEARCHOS_CONTROL_PLANE_TOKEN",
    "LLM_MAIN_KEY",
    "RESEARCHOS_POSTGRES_PASSWORD",
    "WORKER_ENROLLMENT_SECRET"
)
$OptionalDefaults = [ordered]@{
    "RESEARCHOS_IMAGE_TAG"         = "local"
    "RESEARCHOS_API_HOST_PORT"     = "8000"
    "RESEARCHOS_CONSOLE_HOST_PORT" = "5173"
    "RESEARCHOS_POSTGRES_HOST_PORT" = "15432"
    "RESEARCHOS_OTEL_HOST_PORT"    = "4318"
    "RESEARCHOS_OTEL_ENABLED"      = "false"
}
$PortKeys = @(
    "RESEARCHOS_API_HOST_PORT",
    "RESEARCHOS_CONSOLE_HOST_PORT",
    "RESEARCHOS_POSTGRES_HOST_PORT",
    "RESEARCHOS_OTEL_HOST_PORT"
)
$DefaultPorts = @{ 
    "RESEARCHOS_API_HOST_PORT" = 8000
    "RESEARCHOS_CONSOLE_HOST_PORT" = 5173
    "RESEARCHOS_POSTGRES_HOST_PORT" = 15432
    "RESEARCHOS_OTEL_HOST_PORT" = 4318
}

function Say([string]$Message) { Write-Output $Message }
function Fail([string]$Message) {
    [Console]::Error.WriteLine("install: $Message")
    exit 1
}

function Test-Command([string]$Name, [string]$Hint) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        Fail "missing command: $Name ($Hint)"
    }
}

function Read-EnvValue([string]$Key) {
    if (-not (Test-Path $EnvFile)) { return "" }
    $line = Get-Content -Path $EnvFile -Encoding utf8 |
        Where-Object { $_ -match "^$([regex]::Escape($Key))=" } |
        Select-Object -Last 1
    if ($null -eq $line) { return "" }
    return $line.Substring($line.IndexOf("=") + 1)
}

function Get-ConfiguredPort([string]$Key) {
    $fromFile = Read-EnvValue $Key
    if ($fromFile -ne "") { return [int]$fromFile }
    $fromEnv = [Environment]::GetEnvironmentVariable($Key)
    if ($fromEnv -ne "" -and $null -ne $fromEnv) { return [int]$fromEnv }
    return [int]$DefaultPorts[$Key]
}

function New-RandomSecret([int]$Length = 32) {
    $bytes = New-Object byte[] $Length
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes)
    $rng.Dispose()
    $raw = [Convert]::ToBase64String($bytes)
    $safe = ($raw -replace "[^A-Za-z0-9]", "")
    if ($safe.Length -lt $Length) {
        return ($safe + ("a" * $Length)).Substring(0, $Length)
    }
    return $safe.Substring(0, $Length)
}

function Test-StackPortIsOurs {
    $running = docker compose --project-directory . --env-file $EnvFile `
        -f $ComposeFile ps --status running --services 2>$null
    if ($LASTEXITCODE -ne 0) { return $false }
    return ($running -join "`n") -match "host-proxy"
}

function Test-PortListening([int]$Port) {
    try {
        $connections = Get-NetTCPConnection -State Listen -ErrorAction Stop |
            Where-Object { $_.LocalPort -eq $Port }
        return ($null -ne $connections -and @($connections).Count -gt 0)
    } catch {
        $rows = netstat -an | Select-String -Pattern "LISTENING|LISTEN"
        foreach ($row in $rows) {
            if ($row.Line -match ":$Port\s") { return $true }
        }
        return $false
    }
}

function Invoke-DependencyChecks {
    Say "== checking dependencies =="
    Test-Command "docker" "install Docker Desktop first"
    docker info *> $null
    if ($LASTEXITCODE -ne 0) { Fail "docker daemon is not reachable (start Docker Desktop)" }

    $version = (docker compose version --short 2>$null) -replace "^v", ""
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($version)) {
        Fail "docker compose plugin missing (compose v2 required)"
    }
    $parts = $version.Split(".")
    $major = [int]$parts[0]
    $minor = [int]$parts[1]
    if ($major -lt $MinComposeMajor -or ($major -eq $MinComposeMajor -and $minor -lt $MinComposeMinor)) {
        Fail "docker compose $version is too old (need >= $MinComposeMajor.$MinComposeMinor)"
    }
    Say "compose $version ok"

    docker buildx version *> $null
    if ($LASTEXITCODE -ne 0) { Fail "docker buildx missing (the images build with BuildKit)" }
    Say "buildx ok"

    if (-not $DryRun) {
        $ours = Test-StackPortIsOurs
        $busy = @()
        foreach ($key in $PortKeys) {
            $port = Get-ConfiguredPort $key
            if (Test-PortListening $port) {
                if ($ours) {
                    Say "$key=$port already held by this stack (re-run); will reuse"
                    continue
                }
                $busy += "$key=$port"
            }
        }
        if ($busy.Count -gt 0) {
            Fail "ports already in use on the host: $($busy -join ', ') (stop that process or set the *_HOST_PORT vars)"
        }
        Say "ports free ok"
    }

    $rootPath = [System.IO.Path]::GetPathRoot((Get-Location).Path)
    if ($rootPath -match "^([A-Za-z]):") {
        $drive = Get-PSDrive -Name $Matches[1] -ErrorAction SilentlyContinue
        if ($null -ne $drive -and $null -ne $drive.Free) {
            $availableGb = [math]::Floor($drive.Free / 1GB)
            if ($availableGb -lt $RequiredDiskGb) {
                Fail "only $availableGb GB free where Docker keeps volumes (need ~$RequiredDiskGb GB)"
            }
            Say "disk $availableGb GB free ok"
        }
    }
}

function Write-EnvFile {
    $token = Read-EnvValue "RESEARCHOS_CONTROL_PLANE_TOKEN"
    if ($token -eq "") { $token = New-RandomSecret 40 }
    $llmKey = Read-EnvValue "LLM_MAIN_KEY"
    if ($llmKey -eq "") {
        $llmKey = [Environment]::GetEnvironmentVariable("LLM_MAIN_KEY")
        if ([string]::IsNullOrWhiteSpace($llmKey)) {
            Fail "LLM_MAIN_KEY is required (set the environment variable, or put it in $EnvFile before re-running)"
        }
    }
    $pgPassword = Read-EnvValue "RESEARCHOS_POSTGRES_PASSWORD"
    if ($pgPassword -eq "") { $pgPassword = New-RandomSecret 32 }
    $enrollment = Read-EnvValue "WORKER_ENROLLMENT_SECRET"
    if ($enrollment -eq "") { $enrollment = New-RandomSecret 40 }

    $lines = New-Object System.Collections.Generic.List[string]
    $lines.Add("# Research OS 自托管环境（infra/selfhost/install.ps1 生成；gitignored）")
    $lines.Add("# 控制面 token 会经环境传进容器：docker inspect 能看到，轮换即换这一行。")
    $lines.Add("RESEARCHOS_CONTROL_PLANE_TOKEN=$token")
    $lines.Add("LLM_MAIN_KEY=$llmKey")
    $lines.Add("RESEARCHOS_POSTGRES_PASSWORD=$pgPassword")
    $lines.Add("WORKER_ENROLLMENT_SECRET=$enrollment")
    foreach ($key in $OptionalDefaults.Keys) {
        $existing = Read-EnvValue $key
        if ($existing -ne "") {
            $lines.Add("$key=$existing")
        } else {
            $lines.Add("$key=$($OptionalDefaults[$key])")
        }
    }
    $newFile = "$EnvFile.new"
    Set-Content -Path $newFile -Value $lines -Encoding utf8
    Move-Item -Path $newFile -Destination $EnvFile -Force
    Say "wrote $EnvFile"
}

function Check-LlmKey {
    $value = Read-EnvValue "LLM_MAIN_KEY"
    if ($value -eq "") { Fail "LLM_MAIN_KEY is empty in $EnvFile (the relay has no key to send)" }
}

Invoke-DependencyChecks

if ($DryRun) {
    Say "== dry run: would write these keys to $EnvFile (values hidden) =="
    ($RequiredKeys + $OptionalDefaults.Keys) | ForEach-Object { Write-Output $_ }
    Say "== dry run: would run 'docker compose -f $ComposeFile up -d --wait' =="
    exit 0
}

Say "== writing $EnvFile =="
if ((Test-Path $EnvFile) -and -not $Force) {
    Say "existing $EnvFile kept as-is (values are not overwritten; -Force rewrites it)"
    $missing = @()
    foreach ($key in $RequiredKeys) {
        if ((Read-EnvValue $key) -eq "") { $missing += $key }
    }
    if ($missing.Count -gt 0) { Write-EnvFile } else { Check-LlmKey }
} else {
    Write-EnvFile
    Check-LlmKey
}

Say "== starting the stack =="
docker compose --project-directory . --env-file $EnvFile -f $ComposeFile up -d --wait
if ($LASTEXITCODE -ne 0) {
    Fail "docker compose up failed; run 'docker compose --project-directory . --env-file $EnvFile -f $ComposeFile logs' to see why"
}

$consolePort = Read-EnvValue "RESEARCHOS_CONSOLE_HOST_PORT"
if ($consolePort -eq "") { $consolePort = "5173" }
$apiPort = Read-EnvValue "RESEARCHOS_API_HOST_PORT"
if ($apiPort -eq "") { $apiPort = "8000" }
Say ""
Say "Research OS is up:"
Say "  console: http://127.0.0.1:$consolePort"
Say "  api:     http://127.0.0.1:$apiPort"
Say ""
Say "Security boundary:"
Say "  - every published port is bound to 127.0.0.1 only"
Say "  - api reaches the network only through research_egress (relay domains)"
Say "  - the control plane token is visible in 'docker inspect' (rotate by editing $EnvFile)"
Say "  - credentials live only in $EnvFile, never in an image layer"
Say "  - the Docker socket is not mounted into any container"
exit 0
