@echo off
REM Build the sample "black box" binaries on Windows 11 (requires gcc on PATH,
REM e.g. from MSYS2: pacman -S mingw-w64-ucrt-x86_64-gcc).
setlocal
cd /d "%~dp0\.."
if not exist sample_programs\bin mkdir sample_programs\bin
for %%f in (billing totals maximum) do (
    gcc -O1 -o sample_programs\bin\%%f.exe sample_programs\%%f.c
    if errorlevel 1 exit /b 1
    echo built sample_programs\bin\%%f.exe
)
echo Done.
