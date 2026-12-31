<#
  local-backup.ps1 - Windows 本机数据库自动备份（复用 scripts/backup.sh：pg_dump -Fc → openssl AES-256-CBC 加密 → 保留策略 → 可选 R2 上传）

  Actions:
    run            立即执行一次备份（默认）
    status         查看最近备份、计划任务、口令来源与日志位置
    install-task   注册每日计划任务 ForexBackup（默认 03:15；关机/睡眠错过会在下次可用时补跑）
    remove-task    删除计划任务 ForexBackup
    restore-test   恢复演练：把备份（默认最新一份）恢复到临时库 forex_restore_test，核对行数后删除临时库（绝不碰生产库）

  口令来源（按优先级，均不入库）：
    1) 环境变量 BACKUP_PASSPHRASE
    2) %USERPROFILE%\.capy\work\updusk_backup_pass.txt（仅本机文件，权限仅当前用户）
  丢失口令则备份无法解密——请另外抄一份到密码管理器。

  例：
    powershell -ExecutionPolicy Bypass -File scripts\local-backup.ps1 run
    powershell -ExecutionPolicy Bypass -File scripts\local-backup.ps1 restore-test
    powershell -ExecutionPolicy Bypass -File scripts\local-backup.ps1 install-task
#>
param(
  [Parameter(Position = 0)]
  [ValidateSet('run', 'status', 'install-task', 'remove-task', 'restore-test')]
  [string]$Action = 'run',
  [string]$BackupDir = '',
  [string]$PgContainer = $(if ($env:FOREX_PG_CONTAINER) { $env:FOREX_PG_CONTAINER } else { 'forex-pg' }),
  [string]$R2Remote = $(if ($env:FOREX_R2_REMOTE) { $env:FOREX_R2_REMOTE } else { '' }),
  [string]$PassFile = (Join-Path $env:USERPROFILE '.capy\work\updusk_backup_pass.txt'),
  [string]$LogFile = (Join-Path $env:USERPROFILE '.capy\work\updusk_backup.log'),
  [string]$BackupFile = '',
  [string]$TaskName = 'ForexBackup',
  [string]$At = '03:15'
)

# 注：不用 Stop，原生命令（bash/docker）写 stderr 在 PS 5.1 下会被当成终止错误；统一靠 $LASTEXITCODE 判断。
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

$RepoRoot = Split-Path -Parent $PSScriptRoot
if (-not $BackupDir) { $BackupDir = Join-Path $RepoRoot 'backups' }
$LogDir = Split-Path -Parent $LogFile
if ($LogDir -and -not (Test-Path $LogDir)) { New-Item -ItemType Directory -Force -Path $LogDir | Out-Null }

function Write-Log([string]$Line) {
  $ts = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
  $text = "[$ts] $Line"
  try {
    # 日志超过 1MB 轮转一次，避免无限增长
    if ((Test-Path $LogFile) -and ((Get-Item $LogFile).Length -gt 1MB)) {
      Move-Item -Path $LogFile -Destination ($LogFile + '.old') -Force -ErrorAction SilentlyContinue
    }
    Add-Content -Path $LogFile -Value $text -Encoding UTF8
  } catch { }
  Write-Host $text
}

function Get-BashPath {
  $cands = @(
    (Join-Path $env:ProgramFiles 'Git\bin\bash.exe'),
    (Join-Path ${env:ProgramFiles(x86)} 'Git\bin\bash.exe')
  )
  foreach ($c in $cands) { if ($c -and (Test-Path $c)) { return $c } }
  $cmd = Get-Command bash.exe -ErrorAction SilentlyContinue
  if ($cmd) { return $cmd.Source }
  return ''
}

function Get-Passphrase {
  if ($env:BACKUP_PASSPHRASE -and $env:BACKUP_PASSPHRASE.Trim()) { return $env:BACKUP_PASSPHRASE.Trim() }
  if (Test-Path $PassFile) {
    $v = (Get-Content -Path $PassFile -Encoding UTF8 -ErrorAction SilentlyContinue | Select-Object -First 1)
    if ($v -and $v.Trim()) { return $v.Trim() }
  }
  return ''
}

function Convert-ToMsysPath([string]$WinPath) {
  # D:\a\b -> /d/a/b（仅用于把 -BackupDir 传给 Git Bash）
  $p = $WinPath -replace '\\', '/'
  if ($p -match '^([A-Za-z]):/(.*)$') { return '/' + $Matches[1].ToLower() + '/' + $Matches[2] }
  return $p
}

function Test-ContainerRunning {
  $state = (& docker inspect -f '{{.State.Running}}' $PgContainer 2>$null | Select-Object -First 1)
  return ("$state".Trim() -eq 'true')
}

function Confirm-Container {
  if (Test-ContainerRunning) { return $true }
  Write-Log "[backup] 容器 $PgContainer 未运行，尝试 docker start ..."
  & docker start $PgContainer 2>&1 | Out-Null
  for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep -Seconds 1
    if (Test-ContainerRunning) { return $true }
  }
  Write-Log "[backup] 错误：容器 $PgContainer 无法启动，备份中止"
  return $false
}

function Get-LatestBackup {
  if (-not (Test-Path $BackupDir)) { return $null }
  return Get-ChildItem -Path $BackupDir -Filter 'forex-*.dump.enc' -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1
}

function Invoke-Backup {
  $bash = Get-BashPath
  if (-not $bash) { Write-Log '[backup] 错误：找不到 Git Bash（bash.exe），无法调用 scripts/backup.sh'; exit 1 }
  $pass = Get-Passphrase
  if (-not $pass) { Write-Log "[backup] 错误：未设置 BACKUP_PASSPHRASE 且找不到口令文件 $PassFile"; exit 1 }
  if (-not (Confirm-Container)) { exit 1 }

  # R2 异地备份：未显式给 -R2Remote / FOREX_R2_REMOTE 时，若 rclone 里配了专用 remote `r2updusk` 则自动上传
  # （rclone config 新建 remote：name=r2updusk → s3 → Cloudflare → access_key_id/secret_access_key → endpoint=https://<account_id>.r2.cloudflarestorage.com）
  if (-not $R2Remote) {
    $rc = Get-Command rclone -ErrorAction SilentlyContinue
    if ($rc) {
      $remotes = (& rclone listremotes 2>$null) -join "`n"
      if ($remotes -match '(?m)^r2updusk:\s*$') { $R2Remote = 'r2updusk:updusk-backups/forex' }
    }
  }

  # backup.sh 在 Git Bash 里按相对路径 ./backups 落盘，避开 Windows↔MSYS 中文路径编码问题
  if ($BackupDir -ieq (Join-Path $RepoRoot 'backups')) { $relDir = './backups' } else { $relDir = Convert-ToMsysPath $BackupDir }
  $env:BACKUP_PASSPHRASE = $pass
  $env:PG_CONTAINER = $PgContainer
  $env:PG_USER = 'forex'
  $env:PG_DB = 'forex'
  $env:BACKUP_DIR = $relDir
  $env:PYTHONIOENCODING = 'utf-8'
  if ($R2Remote) { $env:R2_REMOTE = $R2Remote } else { Remove-Item Env:R2_REMOTE -ErrorAction SilentlyContinue }

  $start = Get-Date
  Write-Log "[backup] 开始：container=$PgContainer dir=$BackupDir"
  Push-Location $RepoRoot
  try {
    $out = & $bash 'scripts/backup.sh' 2>&1 | Out-String
    $code = $LASTEXITCODE
  } finally {
    Pop-Location
  }
  foreach ($line in ($out -split "`r?`n")) { if ($line.Trim()) { Write-Log "[backup] $($line.Trim())" } }

  $latest = Get-LatestBackup
  $ok = ($null -ne $latest) -and ($latest.LastWriteTime -ge $start.AddSeconds(-2)) -and ($latest.Length -gt 0)
  if ($code -eq 0 -and $ok) {
    $kb = [math]::Round($latest.Length / 1KB, 1)
    Write-Log "[backup] 成功：$($latest.FullName)（$kb KB）"
    exit 0
  } elseif ($ok) {
    # 本地备份已生成但脚本非 0（多半是 R2 上传失败/清理失败）：本地备份仍算成功，但明确告警
    $kb = [math]::Round($latest.Length / 1KB, 1)
    Write-Log "[backup] 本地备份已生成：$($latest.FullName)（$kb KB），但 backup.sh 退出码 $code（检查上面的输出，常见为 R2 上传失败）"
    exit 0
  } else {
    Write-Log "[backup] 失败：未生成新的备份文件（backup.sh 退出码 $code）"
    exit 1
  }
}

function Show-Status {
  $bash = Get-BashPath
  Write-Log "== local-backup status =="
  Write-Log "repo=$RepoRoot  backupDir=$BackupDir  container=$PgContainer"
  Write-Log "bash=$(if ($bash) { $bash } else { '未找到' })"
  $pass = Get-Passphrase
  $src = '无'
  if ($env:BACKUP_PASSPHRASE -and $env:BACKUP_PASSPHRASE.Trim()) { $src = '环境变量 BACKUP_PASSPHRASE' }
  elseif ($pass) { $src = "口令文件 $PassFile" }
  Write-Log "口令来源：$src（长度 $($pass.Length)）"
  $files = @()
  if (Test-Path $BackupDir) { $files = @(Get-ChildItem -Path $BackupDir -Filter 'forex-*.dump.enc' -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending) }
  Write-Log "备份文件数：$($files.Count)"
  foreach ($f in ($files | Select-Object -First 5)) {
    Write-Log ("  {0}  {1} KB  {2}" -f $f.Name, [math]::Round($f.Length / 1KB, 1), $f.LastWriteTime.ToString('yyyy-MM-dd HH:mm:ss'))
  }
  $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  if ($task) {
    $info = Get-ScheduledTaskInfo -TaskName $TaskName -ErrorAction SilentlyContinue
    Write-Log "计划任务 '$TaskName'：存在，状态 $($task.State)，上次运行 $($info.LastRunTime)，上次结果 $($info.LastTaskResult)，下次运行 $($info.NextRunTime)"
  } else {
    Write-Log "计划任务 '$TaskName'：未注册"
  }
  $rc = Get-Command rclone -ErrorAction SilentlyContinue
  if ($rc) {
    $remotes = (& rclone listremotes 2>$null) -join ' '
    Write-Log "rclone：已安装；remotes=[$($remotes.Trim())]；R2_REMOTE=$($R2Remote)"
  } else {
    Write-Log 'rclone：未安装（R2 上传不可用）'
  }
  Write-Log "日志：$LogFile"
}

function Install-Task {
  $scriptPath = $PSCommandPath
  $psExe = (Get-Process -Id $PID).Path
  if (-not $psExe) { $psExe = 'powershell.exe' }
  # 默认备份目录不在参数里传绝对路径（中文路径经 Windows→Git Bash 环境变量易乱码），脚本内部默认落到 <repo>\backups
  $extra = ''
  if ($BackupDir -ine (Join-Path $RepoRoot 'backups')) { $extra = " -BackupDir `"$BackupDir`"" }
  $argLine = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$scriptPath`" run -PgContainer `"$PgContainer`" -TaskName `"$TaskName`"$extra"
  $action = New-ScheduledTaskAction -Execute $psExe -Argument $argLine -WorkingDirectory $RepoRoot
  $trigger = New-ScheduledTaskTrigger -Daily -At $At
  $principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
  # StartWhenAvailable：到点关机/睡眠错过时，下次开机或登录后补跑；限时 15 分钟
  $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 15) -MultipleInstances IgnoreNew
  Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Daily encrypted PostgreSQL backup (forex-pg -> backups/forex-*.dump.enc)' -Force | Out-Null
  Write-Log "[backup] 已注册计划任务 '$TaskName'：每日 $At 运行（错过则开机/登录后补跑）"
}

function Remove-Task {
  $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  if ($task) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Log "[backup] 计划任务 '$TaskName' 已删除"
  } else {
    Write-Log "[backup] 计划任务 '$TaskName' 不存在"
  }
}

function Invoke-RestoreTest {
  # 恢复演练：只恢复到临时库 forex_restore_test，核对后删除；绝不触碰生产库 forex
  $bash = Get-BashPath
  if (-not $bash) { Write-Log '[restore-test] 错误：找不到 Git Bash'; exit 1 }
  $pass = Get-Passphrase
  if (-not $pass) { Write-Log "[restore-test] 错误：未找到备份口令（$PassFile）"; exit 1 }
  if (-not (Confirm-Container)) { exit 1 }
  $file = $null
  if ($BackupFile) { $file = Get-Item -Path $BackupFile -ErrorAction SilentlyContinue } else { $file = Get-LatestBackup }
  if (-not $file) { Write-Log '[restore-test] 错误：找不到备份文件'; exit 1 }
  $tmpDb = 'forex_restore_test'
  if ($tmpDb -eq 'forex') { Write-Log '[restore-test] 拒绝：临时库名不能是生产库 forex'; exit 1 }
  # restore.sh 以仓库根为 cwd；默认备份目录直接给相对路径 backups/<name>，其他位置转 MSYS 绝对路径
  $argPath = if ($file.DirectoryName -ieq (Join-Path $RepoRoot 'backups')) { 'backups/' + $file.Name } else { Convert-ToMsysPath $file.FullName }

  Write-Log "[restore-test] 备份文件：$($file.FullName)（$([math]::Round($file.Length / 1KB, 1)) KB） -> 临时库 $tmpDb"
  & docker exec $PgContainer psql -U forex -d postgres -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS $tmpDb" 2>&1 | Out-Null
  & docker exec $PgContainer psql -U forex -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $tmpDb OWNER forex" 2>&1 | Out-Null

  $env:BACKUP_PASSPHRASE = $pass
  $env:PG_CONTAINER = $PgContainer
  $env:PG_USER = 'forex'
  $env:PG_DB = $tmpDb
  Push-Location $RepoRoot
  try {
    $out = & $bash 'scripts/restore.sh' $argPath 2>&1 | Out-String
    $code = $LASTEXITCODE
  } finally {
    Pop-Location
  }
  foreach ($line in ($out -split "`r?`n")) { if ($line.Trim() -and $line -notmatch '^pg_restore: warning') { Write-Log "[restore-test] $($line.Trim())" } }
  if ($code -ne 0) { Write-Log "[restore-test] 失败：restore.sh 退出码 $code"; & docker exec $PgContainer psql -U forex -d postgres -c "DROP DATABASE IF EXISTS $tmpDb" 2>&1 | Out-Null; exit 1 }

  function Query-Scalar([string]$db, [string]$sql) {
    $v = (& docker exec $PgContainer psql -U forex -d $db -tAc $sql 2>$null | Select-Object -First 1)
    return "$v".Trim()
  }
  $checks = [ordered]@{
    'public 表数量' = "select count(*) from information_schema.tables where table_schema='public'"
    'tenants' = 'select count(*) from tenants'
    'users' = 'select count(*) from users'
    'member_nodes' = 'select count(*) from member_nodes'
    'settlements' = 'select count(*) from settlements'
    'settlement_items' = 'select count(*) from settlement_items'
    'commission_entries' = 'select count(*) from commission_entries'
    'period_summaries' = 'select count(*) from period_summaries'
    'audit_logs' = 'select count(*) from audit_logs'
  }
  $mismatch = 0
  $lines = @()
  try {
    foreach ($k in $checks.Keys) {
      $a = Query-Scalar 'forex' $checks[$k]
      $b = Query-Scalar $tmpDb $checks[$k]
      $mark = if ($a -eq $b) { 'OK' } else { 'DIFF'; }
      if ($a -ne $b) { $mismatch++ }
      $line = "  {0,-20} 生产={1,-5} 恢复={2,-5} {3}" -f $k, $a, $b, $mark
      $lines += $line
      Write-Log "[restore-test]$line"
    }
  } finally {
    & docker exec $PgContainer psql -U forex -d postgres -c "DROP DATABASE IF EXISTS $tmpDb" 2>&1 | Out-Null
    $left = Query-Scalar 'postgres' "select count(*) from pg_database where datname='$tmpDb'"
    Write-Log "[restore-test] 已删除临时库 $tmpDb（残留数=$left）"
  }
  if ($mismatch -eq 0) {
    Write-Log '[restore-test] 结果：全部一致（恢复演练通过）'
    exit 0
  } else {
    Write-Log "[restore-test] 结果：$mismatch 项不一致（若演练期间生产库有写入属正常漂移，可重跑）"
    exit 1
  }
}

switch ($Action) {
  'run' { Invoke-Backup }
  'status' { Show-Status }
  'install-task' { Install-Task }
  'remove-task' { Remove-Task }
  'restore-test' { Invoke-RestoreTest }
}
