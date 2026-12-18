@echo off
cd /d "%~dp0"
python run_certledger.py
if errorlevel 1 pause
