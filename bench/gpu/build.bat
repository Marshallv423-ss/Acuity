@echo off
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat" >nul 2>nul
cd /d "%~dp0"
cl /nologo /O2 /EHsc gpurun.cpp /Fe:gpurun.exe >build.log 2>&1
if errorlevel 1 (type build.log & exit /b 1)
echo BUILD_OK
