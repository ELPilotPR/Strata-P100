@echo off
setlocal EnableExtensions
for %%R in ("%~dp0..\..") do set "ROOT=%%~fR"
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
if not exist "%VSWHERE%" (echo Se requiere Visual Studio Build Tools con C++ y CMake.& exit /b 1)
for /f "usebackq delims=" %%i in (`"%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VS=%%i"
if not defined VS (echo No se encontro MSVC de x64.& exit /b 1)
if not defined CUDA_PATH (echo CUDA_PATH debe apuntar a CUDA 12.x.& exit /b 1)
if not exist "%CUDA_PATH%\bin\nvcc.exe" (echo No se encontro nvcc en CUDA_PATH.& exit /b 1)
set "CMAKE=%VS%\Common7\IDE\CommonExtensions\Microsoft\CMake"
call "%VS%\VC\Auxiliary\Build\vcvars64.bat" || exit /b 1
set "PATH=%CMAKE%\Ninja;%CUDA_PATH%\bin;%PATH%"
set "BUILD=%ROOT%\build-scream-dflash2"
if not exist "%ROOT%\Scream-DFlash2\engine\src\host_io.hpp" (echo Aplica las modificaciones Windows de pascal primero.& exit /b 1)
"%CMAKE%\CMake\bin\cmake.exe" -S "%ROOT%\Scream-DFlash2" -B "%BUILD%" -G Ninja -DCMAKE_BUILD_TYPE=Release "-DSTRATA_GGML_DIR=%ROOT%/deps/llama.cpp" "-DCMAKE_CUDA_COMPILER=%CUDA_PATH%/bin/nvcc.exe" -DCMAKE_CUDA_ARCHITECTURES=60 -DSTRATA_SPLIT_ARCH=60 -DSCREAM_MODEL=q35 -DSTRATA_SPLIT_PF_JOB=96 -DSTRATA_SPLIT_CARDS=2 || exit /b 1
"%CMAKE%\CMake\bin\cmake.exe" --build "%BUILD%" --target strata-split-2 --parallel 6
exit /b %ERRORLEVEL%
