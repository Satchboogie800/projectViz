@echo off
rem Local test (institute PC): solve and extract setups one after another, without a cluster.
rem Folders: defaults from lhs_job.py, or add options to ARGS, e.g.
rem   set ARGS=--work C:\Users\teds\Documents\ProjectData\lhs_test\work --archive C:\Users\teds\Documents\ProjectData\lhs_test\archive

set FIRST=1
set LAST=2
set CORES=4
set ARGS=
set PY=%~dp0..\..\..\.venv\Scripts\python.exe

for /L %%i in (%FIRST%,1,%LAST%) do (
    echo ===== setup%%i
    "%PY%" "%~dp0solve_one.py" %%i %CORES% %ARGS% && "%PY%" "%~dp0extract_one.py" %%i %ARGS%
)
