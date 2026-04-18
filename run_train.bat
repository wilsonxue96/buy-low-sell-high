@echo off
:: Training runner with log rotation (max 50 logs)
:: Usage: run_train.bat

setlocal

:: Find next log index
set "LOG_DIR=%~dp0log"
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

:: Count existing logs
set /a COUNT=0
for %%f in ("%LOG_DIR%\log_*.txt") do set /a COUNT+=1

:: If we're at max, delete oldest
if %COUNT% geq 50 (
  for /f "delims=" %%f in ('dir /b /o-d "%LOG_DIR%\log_*.txt" 2^>nul ^| more +%49') do del "%LOG_DIR%\%%f"
)

:: Generate timestamp
for /f "tokens=1-4 delims=/-: " %%a in ("%date% %time%") do (
  set "TS=%%a%%b%%c%%d"
)
set "TS=%TS: =0%"

:: Run training
echo Running training - log: %LOG_DIR%\log_%TS%.txt
python run_train.py > "%LOG_DIR%\log_%TS%.txt" 2>&1
echo Done. Exit code: %ERRORLEVEL%

endlocal
