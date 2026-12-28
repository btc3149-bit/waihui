# 注册 Windows 定时任务：每月 1 日 02:00 运行一次（推送上一个自然月）。
# 用法：powershell -ExecutionPolicy Bypass -File register_task.ps1 -ConnectorDir C:\forex-connector
param(
    [string]$ConnectorDir = "C:\forex-connector",
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path (Join-Path $ConnectorDir "mt5_connector"))) {
    throw "找不到 $ConnectorDir\mt5_connector，请先拷贝 connector 目录"
}

$action = New-ScheduledTaskAction -Execute $Python `
    -Argument "-m mt5_connector push --config config.toml --period auto" `
    -WorkingDirectory $ConnectorDir

$trigger = New-ScheduledTaskTrigger -Daily -At 02:00
# 每天跑，幂等：上月结算单已存在时直接跳过；券商晚入账时后续日期会自动补上
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName "ForexMt5Connector" -Action $action -Trigger $trigger `
    -Settings $settings -Description "MT5 只读 connector：推送 PAMM 业绩费结算单到外汇会员系统" -Force

Write-Host "已注册定时任务 ForexMt5Connector（每日 02:00，推送上一个自然月，幂等）"
Write-Host "环境变量需已设置：MT5_MASTER_PASSWORD、FOREX_CONNECTOR_API_KEY"
