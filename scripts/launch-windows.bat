@echo off
setlocal
set "ROOT=%~dp0.."
set "PY=python"
if exist "%ROOT%\toolset\python\python.exe" set "PY=%ROOT%\toolset\python\python.exe"
"%PY%" "%ROOT%\tools\dra_launcher.py" %*
