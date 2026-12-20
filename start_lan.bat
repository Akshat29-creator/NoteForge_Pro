@echo off
title NoteForge Pro — LAN Mode (Login Required)
echo WARNING: Binding to 0.0.0.0 exposes NoteForge Pro to devices on your local network.
echo Make sure you created your admin account and enabled "Allow other devices on my network" in Settings ^> Privacy.
echo.
set NOTEFORGE_HOST=0.0.0.0
"C:\Users\aksha\anaconda3\envs\noteforge\python.exe" -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
pause
