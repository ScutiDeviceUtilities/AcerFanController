@echo off
rem Gives the fans back to Acer's firmware and removes the engine's task.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0engine.ps1" -Stop
