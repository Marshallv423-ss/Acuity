@echo off
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat" >nul 2>nul
cd /d "%~dp0"
set "R=%~dp0..\ext\reshade"
set "S=%~dp0..\ext\spirv-headers\include\spirv\unified1"
cl /nologo /std:c++17 /O2 /EHsc /MP /DNDEBUG /I. /I"%R%\source" /I"%R%\include" /I"%S%" ^
  "%R%\tools\fxc.cpp" "%R%\source\effect_codegen_dxbc.cpp" "%R%\source\effect_codegen_hlsl.cpp" ^
  "%R%\source\effect_codegen_glsl.cpp" "%R%\source\effect_codegen_spirv.cpp" "%R%\source\effect_expression.cpp" ^
  "%R%\source\effect_lexer.cpp" "%R%\source\effect_parser_exp.cpp" "%R%\source\effect_parser_stmt.cpp" ^
  "%R%\source\effect_preprocessor.cpp" "%R%\source\effect_symbol_table.cpp" d3dcompiler.lib /Fe:reshadefxc.exe >build.log 2>&1
if errorlevel 1 (type build.log & exit /b 1)
echo BUILD_OK
