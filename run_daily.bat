@echo off
rem Runs the whole daily pipeline and writes a log file: logs\run_YYYY-MM-DD.log
rem Double-click it to test, or let Windows Task Scheduler start it (see schedule_task.ps1).

cd /d "%~dp0"
if not exist logs mkdir logs

for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd"') do set TODAY=%%i
set LOG=logs\run_%TODAY%.log

rem fewer math threads = less memory (fixes the OpenBLAS "memory allocation failed" error)
set OPENBLAS_NUM_THREADS=1
set OMP_NUM_THREADS=1

echo ===== started %date% %time% ===== >> "%LOG%"
".venv\Scripts\python.exe" run_daily.py >> "%LOG%" 2>&1
set CODE=%errorlevel%
echo ===== finished %date% %time% exit code %CODE% ===== >> "%LOG%"

exit /b %CODE%
