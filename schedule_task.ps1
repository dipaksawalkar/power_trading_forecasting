# Registers a Windows Task Scheduler job that runs run_daily.bat every day.
# Run ONCE from the project folder:
#     powershell -ExecutionPolicy Bypass -File .\schedule_task.ps1
# Change the time below if you like (24-hour clock, your laptop's local time).

$RunTime  = "19:00"
$TaskName = "PowerPriceDailyPipeline"
$Folder   = $PSScriptRoot
$Bat      = Join-Path $Folder "run_daily.bat"

if (-not (Test-Path $Bat)) { Write-Error "run_daily.bat not found next to this script."; exit 1 }

$action   = New-ScheduledTaskAction -Execute $Bat -WorkingDirectory $Folder
$trigger  = New-ScheduledTaskTrigger -Daily -At $RunTime
# StartWhenAvailable: if the laptop was off at 19:00, run as soon as it is on again
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 1)

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Write-Host "Done. Task '$TaskName' will run every day at $RunTime."
Write-Host "Test it now:   Start-ScheduledTask -TaskName $TaskName"
Write-Host "Remove it:     Unregister-ScheduledTask -TaskName $TaskName -Confirm:`$false"
