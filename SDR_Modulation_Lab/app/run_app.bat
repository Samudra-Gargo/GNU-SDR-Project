@ECHO OFF
:: Starts SDR Modulation Lab inside the radioconda (GNU Radio) environment.
:: Usage: run_app.bat "C:\path\to\radioconda"   (the .exe passes this automatically)
SETLOCAL ENABLEDELAYEDEXPANSION
SET "PREFIX=%~1"
IF "%PREFIX%"=="" SET "PREFIX=%USERPROFILE%\radioconda"
SET "LOGDIR=%~dp0..\work"
IF NOT EXIST "%LOGDIR%" MKDIR "%LOGDIR%"
FOR /F "usebackq tokens=*" %%i IN (`""%PREFIX%\_conda.exe" shell.cmd.exe activate "%PREFIX%""`) DO SET "ACTIVATOR=%%i"
CALL "%ACTIVATOR%"
CD /D "%~dp0"
SET "LOG=%LOGDIR%\launch.log"
2>NUL (>>"%LOG%" (CALL )) || SET "LOG=%LOGDIR%\launch_%RANDOM%.log"
"%PREFIX%\python.exe" "%~dp0sdr_lab.py" > "%LOG%" 2>&1
