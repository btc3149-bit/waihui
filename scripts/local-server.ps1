<#
  local-server.ps1 - run this repo as a small always-on local server (Windows).

  Actions:
    start            build frontend if needed, launch uvicorn detached, wait for /health
    stop             stop the uvicorn instance started from this repo (pid file + port owner)
    restart          stop then start
    status           show pid / port / health / log paths
    logs             tail the uvicorn log (-Follow to keep watching)
    install-task     register a Windows scheduled task that runs `start` at user logon
    remove-task      delete that scheduled task

  Optional switches (start / restart):
    -Build           force `npm install && npm run build` before starting
    -Port 8000       listen port (default 8000)
    -BindHost 0.0.0.0  bind address; 0.0.0.0 makes it reachable from the LAN, 127.0.0.1 local only
    -StateDir <dir>  where pid file and logs live (default %USERPROFILE%\.capy\work\local-server)
    -Python <exe>    python executable that has backend requirements installed (default: python on PATH)
    -TaskName <name> scheduled task name (default ForexLocalServer)

  Examples:
    powershell -ExecutionPolicy Bypass -File scripts\local-server.ps1 start
    powershell -ExecutionPolicy Bypass -File scripts\local-server.ps1 status
    powershell -ExecutionPolicy Bypass -File scripts\local-server.ps1 logs -Follow
    powershell -ExecutionPolicy Bypass -File scripts\local-server.ps1 install-task

  Requirements on the machine:
    - backend\.env (copy backend\.env.example and fill it in); never committed
    - PostgreSQL reachable at the URL in backend\.env, RLS/bootstrap already applied
      (`python -m app.seed` and `python -m app.migrate_rls` once)
    - Python 3.12 + backend requirements, Node.js + npm for the frontend build
#>
param(
  [Parameter(Position = 0)]
  [ValidateSet('start', 'stop', 'restart', 'status', 'logs', 'install-task', 'remove-task')]
  [string]$Action = 'status',
  [int]$Port = 8000,
  [string]$BindHost = '0.0.0.0',
  [string]$StateDir = $(if ($env:FOREX_SERVER_STATE_DIR) { $env:FOREX_SERVER_STATE_DIR } else { Join-Path $env:USERPROFILE '.capy\work\local-server' }),
  [string]$Python = $(if ($env:FOREX_PYTHON) { $env:FOREX_PYTHON } else { 'python' }),
  [switch]$Build,
  [int]$Lines = 60,
  [switch]$Follow,
  [string]$TaskName = 'ForexLocalServer'
)

$ErrorActionPreference = 'Stop'

$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RepoRoot 'backend'
$FrontendDir = Join-Path $RepoRoot 'frontend'
$EnvFile = Join-Path $BackendDir '.env'
$DistIndex = Join-Path $FrontendDir 'dist\index.html'
$PidFile = Join-Path $StateDir 'server.pid'
$OutLog = Join-Path $StateDir 'uvicorn.log'
$ErrLog = Join-Path $StateDir 'uvicorn.err.log'
$HealthUrl = "http://127.0.0.1:$Port/health"

function Get-ListenerPid {
  $conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($conn) { return [int]$conn.OwningProcess }
  return 0
}

function Get-CommandLine([int]$ProcessId) {
  try {
    $p = Get-CimInstance Win32_Process -Filter "ProcessId=$ProcessId" -ErrorAction Stop
    if ($p) { return [string]$p.CommandLine }
  } catch { }
  return ''
}

function Test-IsOurs([int]$ProcessId) {
  $cmd = Get-CommandLine $ProcessId
  return ($cmd -match 'uvicorn' -and $cmd -match 'app\.main:app')
}

function Test-Health {
  try {
    $resp = Invoke-WebRequest -Uri $HealthUrl -UseBasicParsing -TimeoutSec 2
    return ($resp.StatusCode -eq 200)
  } catch {
    return $false
  }
}

function Show-Tail([string]$Path, [int]$Count) {
  if (Test-Path $Path) {
    Get-Content -Path $Path -Tail $Count -Encoding UTF8 -ErrorAction SilentlyContinue
  }
}

function Invoke-Build {
  $npm = Get-Command npm -ErrorAction SilentlyContinue
  if (-not $npm) { throw 'npm not found in PATH; cannot build frontend (install Node.js or use -Build:$false with an existing frontend\dist).' }
  Push-Location $FrontendDir
  try {
    if (-not (Test-Path (Join-Path $FrontendDir 'node_modules'))) {
      Write-Host '[local-server] npm install ...'
      & npm install
      if ($LASTEXITCODE -ne 0) { throw "npm install failed (exit $LASTEXITCODE)" }
    }
    Write-Host '[local-server] npm run build ...'
    & npm run build
    if ($LASTEXITCODE -ne 0) { throw "npm run build failed (exit $LASTEXITCODE)" }
  } finally {
    Pop-Location
  }
}

function Repair-ProcessEnv {
  # Git Bash 等宿主注入的环境块里可能出现大小写重复的键（如 PATH 与 Path 并存），
  # PowerShell 5.1 的 Start-Process 复制环境时会对重复键抛「字典中的关键字已添加」。
  # 这里把重复键合并成一个（保留首个键名里的值），只影响本进程，不落盘。
  $vars = [Environment]::GetEnvironmentVariables('Process')
  $dups = $vars.Keys | Group-Object { $_.ToUpperInvariant() } | Where-Object { $_.Count -gt 1 }
  foreach ($g in @($dups)) {
    $names = @($g.Group)
    $val = [string]$vars[$names[0]]
    foreach ($n in $names) { [Environment]::SetEnvironmentVariable($n, $null, 'Process') }
    [Environment]::SetEnvironmentVariable($names[0], $val, 'Process')
    Write-Host "[local-server] repaired duplicated env key: $($names -join ' / ')"
  }
}

function Start-Server {
  if (-not (Test-Path $EnvFile)) {
    throw "backend\.env not found at $EnvFile. Copy backend\.env.example to backend\.env and fill in DATABASE_URL / JWT_SECRET / ADMIN_PASSWORD / PAYOUT_ENC_KEY first."
  }
  Repair-ProcessEnv
  if ($Build -or -not (Test-Path $DistIndex)) {
    Invoke-Build
  }
  $listener = Get-ListenerPid
  if ($listener -ne 0) {
    Write-Host "[local-server] port $Port is already in use by PID $listener; nothing to start."
    return
  }
  New-Item -ItemType Directory -Force -Path $StateDir | Out-Null

  $env:PYTHONUTF8 = '1'
  $env:PYTHONIOENCODING = 'utf-8'
  $uvArgs = @('-m', 'uvicorn', 'app.main:app', '--host', $BindHost, '--port', "$Port")
  $proc = Start-Process -FilePath $Python -ArgumentList $uvArgs -WorkingDirectory $BackendDir `
    -RedirectStandardOutput $OutLog -RedirectStandardError $ErrLog -WindowStyle Hidden -PassThru
  Set-Content -Path $PidFile -Value $proc.Id -Encoding ASCII

  $ok = $false
  for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 1
    if ($proc.HasExited) { break }
    if (Test-Health) { $ok = $true; break }
  }
  if (-not $ok) {
    Write-Host "[local-server] failed to become healthy on $HealthUrl"
    Write-Host '--- last stderr ---'
    Show-Tail $ErrLog 30
    throw "start failed (pid $($proc.Id))"
  }
  Write-Host "[local-server] started: PID $($proc.Id) on ${BindHost}:$Port"
  Write-Host "[local-server] local URL:   http://127.0.0.1:$Port/"
  Write-Host "[local-server] health:      $HealthUrl"
  Write-Host "[local-server] logs:        $OutLog / $ErrLog"
}

function Stop-Server {
  $stopped = @()
  if (Test-Path $PidFile) {
    $raw = (Get-Content -Path $PidFile -ErrorAction SilentlyContinue | Select-Object -First 1)
    $savedPid = 0
    if ($raw -and [int]::TryParse([string]$raw.Trim(), [ref]$savedPid)) {
      $p = Get-Process -Id $savedPid -ErrorAction SilentlyContinue
      # 只杀确认是我们这个 uvicorn 的进程：pid 文件可能是旧的，PID 被系统复用后不能误杀别的进程
      if ($p -and (Test-IsOurs $savedPid)) {
        Stop-Process -Id $savedPid -Force -ErrorAction SilentlyContinue
        $stopped += $savedPid
      }
    }
  }
  Start-Sleep -Milliseconds 500
  $listener = Get-ListenerPid
  if ($listener -ne 0 -and (Test-IsOurs $listener)) {
    Stop-Process -Id $listener -Force -ErrorAction SilentlyContinue
    $stopped += $listener
  }
  Start-Sleep -Milliseconds 300
  Remove-Item -Path $PidFile -Force -ErrorAction SilentlyContinue
  $stopped = $stopped | Select-Object -Unique
  if ($stopped.Count -gt 0) {
    Write-Host "[local-server] stopped PID(s): $($stopped -join ', ')"
  } else {
    Write-Host '[local-server] no running instance found'
  }
  $left = Get-ListenerPid
  if ($left -ne 0 -and -not (Test-IsOurs $left)) {
    Write-Warning "port $Port is still held by PID $left, which does not look like this app's uvicorn"
  }
}

function Show-Status {
  Write-Host "[local-server] repo:      $RepoRoot"
  Write-Host "[local-server] bind:      ${BindHost}:$Port"
  $savedPid = 0
  if (Test-Path $PidFile) {
    $raw = (Get-Content -Path $PidFile -ErrorAction SilentlyContinue | Select-Object -First 1)
    if ($raw) { [void][int]::TryParse([string]$raw.Trim(), [ref]$savedPid) }
  }
  if ($savedPid -ne 0 -and (Get-Process -Id $savedPid -ErrorAction SilentlyContinue)) {
    Write-Host "[local-server] pid file:  $savedPid (running)"
  } elseif ($savedPid -ne 0) {
    Write-Host "[local-server] pid file:  $savedPid (stale)"
  } else {
    Write-Host '[local-server] pid file:  none'
  }
  $listener = Get-ListenerPid
  if ($listener -ne 0) {
    $pname = (Get-Process -Id $listener -ErrorAction SilentlyContinue).ProcessName
    Write-Host "[local-server] listener:  PID $listener ($pname) on port $Port"
  } else {
    Write-Host "[local-server] listener:  none on port $Port"
  }
  if (Test-Health) {
    Write-Host "[local-server] health:    200 OK ($HealthUrl)"
  } else {
    Write-Host "[local-server] health:    FAILED ($HealthUrl)"
  }
  if (Test-Path $DistIndex) {
    Write-Host "[local-server] frontend:  built ($DistIndex)"
  } else {
    Write-Host "[local-server] frontend:  not built ($DistIndex missing)"
  }
  Write-Host "[local-server] logs:      $ErrLog (stderr) / $OutLog (stdout)"
  $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  if ($task) {
    Write-Host "[local-server] autostart: scheduled task '$TaskName' present (state: $($task.State))"
  } else {
    Write-Host "[local-server] autostart: scheduled task '$TaskName' not registered"
  }
}

function Install-Task {
  $scriptPath = $PSCommandPath
  $psExe = (Get-Process -Id $PID).Path
  if (-not $psExe) { $psExe = 'powershell.exe' }
  $taskArgs = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$scriptPath`" start -Port $Port -BindHost $BindHost -StateDir `"$StateDir`""
  $action = New-ScheduledTaskAction -Execute $psExe -Argument $taskArgs -WorkingDirectory $RepoRoot
  $trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
  $principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
  $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
  Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Start the local forex server (uvicorn) at logon' -Force | Out-Null
  Write-Host "[local-server] scheduled task '$TaskName' registered (runs at logon): $psExe $taskArgs"
}

function Remove-Task {
  $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  if ($task) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "[local-server] scheduled task '$TaskName' removed"
  } else {
    Write-Host "[local-server] scheduled task '$TaskName' not found"
  }
}

switch ($Action) {
  'start' { Start-Server }
  'stop' { Stop-Server }
  'restart' { Stop-Server; Start-Server }
  'status' { Show-Status }
  'logs' {
    if (Test-Path $ErrLog) { Get-Content -Path $ErrLog -Tail $Lines -Encoding UTF8 }
    if (Test-Path $OutLog) { Get-Content -Path $OutLog -Tail $Lines -Encoding UTF8 }
    if ($Follow) {
      Write-Host '[local-server] following logs, press Ctrl+C to stop ...'
      while ($true) {
        if (Test-Path $ErrLog) { Get-Content -Path $ErrLog -Wait -Encoding UTF8 }
        Start-Sleep -Seconds 1
      }
    }
  }
  'install-task' { Install-Task }
  'remove-task' { Remove-Task }
}
