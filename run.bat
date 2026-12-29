@echo off
rem Windows launcher. Linux keeps using run.py directly.
rem   run.bat                  web view (http://127.0.0.1:5030)
rem   run.bat ask "question"   any run.py command, with --agent %AEC_AGENT%
rem   run.bat pipeline --only corpus
rem   run.bat load_graph       fill the FalkorDB graph
rem   run.bat test             python -m pytest -q
rem   run.bat setup            install what is missing again
rem Python: AEC_PYTHON if set, else the conda env venv_lmm, else .venv made here.
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
if not defined AEC_AGENT set AEC_AGENT=road-local

if not defined AEC_PYTHON if exist "%USERPROFILE%\.conda\envs\venv_lmm\python.exe" set AEC_PYTHON=%USERPROFILE%\.conda\envs\venv_lmm\python.exe
if defined AEC_PYTHON (set VPY=%AEC_PYTHON%) else (set VPY=.venv\Scripts\python.exe)
if /i "%~1"=="setup" goto setup
if not exist "%VPY%" goto setup
goto run

:setup
rem A shared environment only gets what it lacks; its own versions are kept.
if defined AEC_PYTHON (
  "%VPY%" -m pip install -r requirements.txt || goto fail
  if /i "%~1"=="setup" goto end
  goto run
)
set PY=
where py >nul 2>nul && py -3.12 -c "" >nul 2>nul && set PY=py -3.12
if not defined PY set PY=python
echo Creating .venv with %PY%
%PY% -m venv .venv || goto fail
".venv\Scripts\python.exe" -m pip install --upgrade pip || goto fail
".venv\Scripts\python.exe" -m pip install -r requirements-debug.txt || goto fail
if /i "%~1"=="setup" goto end

:run
if "%~1"=="" (
  "%VPY%" run.py --agent %AEC_AGENT% web
) else if /i "%~1"=="test" (
  "%VPY%" -m pytest -q
) else if /i "%~1"=="load_graph" (
  "%VPY%" deploy\load_graph.py
) else (
  "%VPY%" run.py --agent %AEC_AGENT% %*
)
goto end

:fail
echo Setup failed.
endlocal
exit /b 1

:end
endlocal
