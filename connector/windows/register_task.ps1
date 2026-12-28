# Register a Windows Scheduled Task for the MT5 read-only connector.
# Runs daily at 02:00 and pushes the previous calendar month (idempotent, so
# deals posted late by the broker are picked up on a later run).
# Usage: powershell -ExecutionPolicy Bypass -File register_task.ps1 -ConnectorDir C:\forex-connector
param(
    [string]$ConnectorDir = "C:\forex-connector",
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path (Join-Path $ConnectorDir "mt5_connector"))) {
    throw "Cannot find $ConnectorDir\mt5_connector, copy the connector directory first"
}
$ConfigPath = Join-Path $ConnectorDir "config.toml"
if (-not (Test-Path $ConfigPath)) {
    throw "Cannot find $ConfigPath, copy config.example.toml to config.toml and fill it in"
}

$PythonCmd = Get-Command $Python -ErrorAction SilentlyContinue
if (-not $PythonCmd) {
    throw "Python executable not found: $Python"
}
$PythonPath = $PythonCmd.Source

$action = New-ScheduledTaskAction -Execute $PythonPath `
    -Argument "-m mt5_connector push --config `"$ConfigPath`" --period auto" `
    -WorkingDirectory $ConnectorDir

$trigger = New-ScheduledTaskTrigger -Daily -At 02:00
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName "ForexMt5Connector" -Action $action -Trigger $trigger `
    -Settings $settings -Description "MT5 read-only connector: push PAMM performance fee settlements" -Force

Write-Host "Registered scheduled task ForexMt5Connector (daily 02:00, previous month, idempotent)"
Write-Host "Python: $PythonPath"
Write-Host "Config: $ConfigPath"
Write-Host "Environment variables must be set for this user: MT5_MASTER_PASSWORD, FOREX_CONNECTOR_API_KEY"
Write-Host "If they were just set with setx, sign out and back in (or restart the Task Scheduler service) before the first run."
