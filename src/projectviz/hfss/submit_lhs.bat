@echo off
rem Queue one HPC job per LHS setup. Each job runs:  python run_one.py setup<i> <cores>
rem Adjust FIRST/LAST/CORES and replace the SUBMIT line with your cluster's submit command.

set FIRST=1
set LAST=50
set CORES=4
set SCRIPT=%~dp0run_one.py

for /L %%i in (%FIRST%,1,%LAST%) do (
    echo submitting setup%%i
    rem SUBMIT: e.g.  job submit /numcores:%CORES% python "%SCRIPT%" setup%%i %CORES%
    python "%SCRIPT%" setup%%i %CORES%
)
