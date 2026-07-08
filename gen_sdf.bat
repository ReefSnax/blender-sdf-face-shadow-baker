@echo off
:: Runs ShadowThresholdMap.exe on .\input -> .\output
:: Place this .bat next to ShadowThresholdMap.exe.
:: Masks in .\input are processed in ascending filename order
:: (mask_00_... -> mask_08_..., so the bake script's naming already sorts right).

setlocal
cd /d "%~dp0"

if not exist "input\" (
    echo No .\input folder found next to this .bat.
    pause
    exit /b 1
)

"%~dp0ShadowThresholdMap.exe" -i "%~dp0input" -o "%~dp0output" -n "face_sdf" -b 16 -c "gray" -f "gaussian" -k 5

if errorlevel 1 (
    echo.
    echo ShadowThresholdMap.exe failed. Check that .\input contains ONLY the mask PNGs.
    pause
    exit /b 1
)

echo.
echo Done. Output in .\output\face_sdf.png
pause
