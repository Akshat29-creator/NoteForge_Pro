@echo off
setlocal
set PY=C:\Users\aksha\anaconda3\envs\noteforge\python.exe
if not exist "%PY%" set PY=python
"%PY%" "%~dp0evals\run.py" %*
