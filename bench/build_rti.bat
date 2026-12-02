@echo off
REM Builds CeeJayDK's ReShade Testing Initiative (RTI) tools with MSVC (no MinGW on this machine).
REM Sources (pinned, cloned into the ignored bench\ext):
REM   bench\ext\ReShade-Testing-Initiative  11e4e05d80120f77335c339721a7f2618c3d36c0 (BSD-3)
REM   reshade v6.8.0 (RTI's RESHADE_VERSION) in RTI\.deps\reshade-v6.8.0, RTI patches applied
REM   SPIRV-Tools + SPIRV-Headers (Khronos, Apache-2.0) in bench\ext\SPIRV-Tools, revisions printed below
REM Output: bench\ext\rti-bin\{reshadefx_cli_fixed,reshadefx_rga,reshadefx_coverage,fxstat}.exe
setlocal enabledelayedexpansion
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
set "PATH=C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin;C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja;%PATH%"
set "EXT=%~dp0ext"
set "RTI=%EXT%\ReShade-Testing-Initiative"
set "OUT=%EXT%\rti-bin"
set /p REF=<"%RTI%\RESHADE_VERSION"
for /f "tokens=* delims= " %%a in ("%REF%") do set "REF=%%a"
set "R=%RTI%\.deps\reshade-%REF%"
set "ST=%EXT%\SPIRV-Tools"
if not exist "%OUT%" mkdir "%OUT%"

if not exist "%R%\source\effect_parser.hpp" (
  git -c advice.detachedHead=false clone --quiet --depth 1 --branch %REF% https://github.com/crosire/reshade.git "%R%" || exit /b 1
)
for %%P in ("%RTI%\patches\*.patch") do (
  git -C "%R%" apply --ignore-whitespace --reverse --check "%%~fP" >nul 2>nul
  if errorlevel 1 ( echo Applying %%~nxP & git -C "%R%" apply --ignore-whitespace "%%~fP" || exit /b 1 )
)
if not exist "%R%\deps\spirv\include\spirv\unified1\spirv.hpp" git -C "%R%" submodule update --quiet --init --depth 1 deps/spirv || exit /b 1

if not exist "%ST%\CMakeLists.txt" (
  git clone --quiet --depth 1 https://github.com/KhronosGroup/SPIRV-Tools.git "%ST%" || exit /b 1
  git clone --quiet --depth 1 https://github.com/KhronosGroup/SPIRV-Headers.git "%ST%\external\spirv-headers" || exit /b 1
)
for /f %%h in ('git -C "%ST%" rev-parse HEAD') do echo SPIRV-Tools %%h
for /f %%h in ('git -C "%ST%\external\spirv-headers" rev-parse HEAD') do echo SPIRV-Headers %%h
if not exist "%ST%\build\source\opt\SPIRV-Tools-opt.lib" (
  cmake -G Ninja -S "%ST%" -B "%ST%\build" -DCMAKE_BUILD_TYPE=Release -DSPIRV_SKIP_TESTS=ON -DSPIRV_SKIP_EXECUTABLES=ON -DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded >nul || exit /b 1
  cmake --build "%ST%\build" --target SPIRV-Tools-opt SPIRV-Tools-static || exit /b 1
)

REM version.h as RTI's script generates it
set "W=%EXT%\rti-work"
if not exist "%W%\res" mkdir "%W%\res"
for /f "tokens=1,2,3 delims=." %%a in ("%REF:~1%") do ( set MA=%%a& set MI=%%b& set RV=%%c )
set /a VER_NUM=MA*10000+MI*100+RV
> "%W%\res\version.h" echo #pragma once
>>"%W%\res\version.h" echo #define VERSION_MAJOR %MA%
>>"%W%\res\version.h" echo #define VERSION_MINOR %MI%
>>"%W%\res\version.h" echo #define VERSION_REVISION %RV%
>>"%W%\res\version.h" echo #define VERSION_STRING_PRODUCT "ReShade %MA%.%MI%.%RV% (ReShade Testing Initiative build, MSVC)"

set "INC=/I"%R%\source" /I"%W%\res" /I"%R%\deps\spirv\include\spirv\unified1""
set "FX="%R%\source\effect_lexer.cpp" "%R%\source\effect_preprocessor.cpp" "%R%\source\effect_parser_exp.cpp" "%R%\source\effect_parser_stmt.cpp" "%R%\source\effect_symbol_table.cpp" "%R%\source\effect_expression.cpp""
set "CG="%R%\source\effect_codegen_hlsl.cpp" "%R%\source\effect_codegen_glsl.cpp" "%R%\source\effect_codegen_spirv.cpp" "%R%\source\effect_codegen_dxbc.cpp""
set "CL=/nologo /std:c++17 /O2 /EHsc /MT /MP /DNDEBUG /w"

if not exist "%W%\fixed\tools" mkdir "%W%\fixed\tools"
copy /y "%R%\tools\fxc.cpp" "%W%\fixed\tools\fxc.cpp" >nul
python "%RTI%\tools\fxc-fix.py" "%W%\fixed" || exit /b 1
pushd "%W%"
cl %CL% %INC% %FX% %CG% "%W%\fixed\tools\fxc.cpp" d3dcompiler.lib /Fe:"%OUT%\reshadefx_cli_fixed.exe" >"%W%\cli.log" 2>&1 || ( type "%W%\cli.log" & exit /b 1 )
cl %CL% /DRESHADEFX_VERSION_NUM=%VER_NUM% %INC% %FX% %CG% "%RTI%\cli\coverage.cpp" d3dcompiler.lib /Fe:"%OUT%\reshadefx_coverage.exe" >"%W%\cov.log" 2>&1 || ( type "%W%\cov.log" & exit /b 1 )
cl %CL% /DRESHADEFX_VERSION_NUM=%VER_NUM% /DRESHADEFX_HAVE_SPIRV_TOOLS %INC% /I"%ST%\include" /I"%RTI%\fxstat\src\core" %FX% "%R%\source\effect_codegen_spirv.cpp" "%RTI%\rga\reshadefx_rga.cpp" "%RTI%\rga\spirv_optimize.cpp" "%RTI%\fxstat\src\core\spirv_patch.cpp" "%ST%\build\source\opt\SPIRV-Tools-opt.lib" "%ST%\build\source\SPIRV-Tools.lib" /Fe:"%OUT%\reshadefx_rga.exe" >"%W%\rga.log" 2>&1 || ( type "%W%\rga.log" & exit /b 1 )
popd

cmake -G Ninja -S "%RTI%\fxstat" -B "%W%\fxstat-build" -DCMAKE_BUILD_TYPE=Release -DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded -DRESHADE_DIR="%R%" -DSPIRV_HEADERS_DIR="%R%\deps\spirv" -DRESHADEFX_VERSION_NUM=%VER_NUM% -DSPIRV_TOOLS_INCLUDE_DIR="%ST%\include" -DSPIRV_TOOLS_OPT_LIB="%ST%\build\source\opt\SPIRV-Tools-opt.lib" -DSPIRV_TOOLS_LIB="%ST%\build\source\SPIRV-Tools.lib" >"%W%\fxstat-cfg.log" 2>&1 || ( type "%W%\fxstat-cfg.log" & exit /b 1 )
cmake --build "%W%\fxstat-build" >"%W%\fxstat.log" 2>&1 || ( type "%W%\fxstat.log" & exit /b 1 )
copy /y "%W%\fxstat-build\fxstat.exe" "%OUT%\fxstat.exe" >nul
echo RTI_BUILD_OK
