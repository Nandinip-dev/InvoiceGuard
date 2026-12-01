@echo off
cd /d "%~dp0"
title InvoiceGuard - All Services
echo =========================================================
echo Starting InvoiceGuard Full Stack
echo =========================================================
.venv\Scripts\python.exe run_all.py
pause
