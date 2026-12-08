@echo off
cd /d "%~dp0.."
python -m exhibition.server --open
if errorlevel 1 pause
