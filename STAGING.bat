@echo off
rem Ban staging: bam dup la chay ca bo (may chu, portal, trinh duyet). Du lieu rieng: data\staging.db
setlocal
cd /d "%~dp0"
set "UV_PYTHON_INSTALL_DIR=%CD%\.wartune-tools\python"
set "PORTABLE_PY=%UV_PYTHON_INSTALL_DIR%\cpython-3.12.15-windows-x86_64-none\python.exe"

if exist "%PORTABLE_PY%" if exist ".venv\Lib\site-packages" goto :assets
echo Lan dau: dang tai Python va thu vien, can Internet...
powershell -NoProfile -ExecutionPolicy Bypass -File "tools\setup_uv.ps1" -Destination "%CD%\.wartune-tools"
if errorlevel 1 goto :fail
".wartune-tools\uv.exe" python install 3.12.15
if errorlevel 1 goto :fail
".wartune-tools\uv.exe" sync --locked --python "%PORTABLE_PY%"
if errorlevel 1 goto :fail

:assets
if exist "data\templates\tempinfos.xml" goto :run
for /d %%D in ("%CD%\..\*CDN*") do if exist "%%D\s134-bmclas-sq.7road.net\xml\tempinfos.xml" (
    if not exist "data\templates" mkdir "data\templates"
    copy /y "%%D\s134-bmclas-sq.7road.net\xml\tempinfos.xml" "data\templates\" >nul
)

:run
if not exist "portal\public\fonts" mkdir "portal\public\fonts"
for %%F in (arial.ttf arialbd.ttf) do if not exist "portal\public\fonts\%%F" copy /y "%WINDIR%\Fonts\%%F" "portal\public\fonts\" >nul
set "WARTUNE_DATABASE_URL=sqlite+aiosqlite:///data/staging.db"
set "WARTUNE_LOG_DIR=logs/staging"
call "%~dp0CHAY_WARTUNE.bat" %*
exit /b %ERRORLEVEL%

:fail
echo [LOI] Khong cai duoc moi truong. Xem dong bao loi phia tren.
pause
exit /b 1
