@echo off
setlocal
chcp 65001 >nul
title Wartune Reborn - May Chu Web

pushd "%~dp0"
if errorlevel 1 goto :fail_dir

set "PYTHONUTF8=1"
set "PYTHONNOUSERSITE=1"
set "PYTHONHOME="
set "NO_PROXY=127.0.0.1,localhost"
if not defined WARTUNE_LANGUAGE set "WARTUNE_LANGUAGE=vi"
set "PYTHONPATH=%CD%\src;%CD%\.venv\Lib\site-packages"

set "PORTABLE_PY=%CD%\.wartune-tools\python\cpython-3.12.15-windows-x86_64-none\python.exe"
if exist "%PORTABLE_PY%" goto :run_portable

echo [LOI] Khong tim thay Python di kem tai:
echo   "%PORTABLE_PY%"
echo Hay giai nen day du toan bo thu muc (bao gom thu muc an .wartune-tools va .venv).
popd
goto :pause_exit

:run_portable
"%PORTABLE_PY%" "%CD%\tools\run_local.py" %*
set "WARTUNE_EXIT=%ERRORLEVEL%"
popd
if not "%WARTUNE_EXIT%"=="0" goto :on_error
exit /b 0

:fail_dir
echo [LOI] Khong the truy cap thu muc chua game. Hay giai nen file ZIP truoc khi chay (khong chay truc tiep ben trong WinRAR/Explorer ZIP)!
goto :pause_exit

:on_error
echo.
echo ================================================================
echo [LOI] May chu Wartune dung voi ma loi %WARTUNE_EXIT%.
echo Hay chup man hinh dong bao loi phia tren de kiem tra.
echo ================================================================

:pause_exit
if "%~1"=="" (
    echo Nhan phim bat ky de dong cua so...
    pause >nul
)
exit /b 1
