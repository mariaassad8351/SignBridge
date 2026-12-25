@echo off
setlocal
title SignBridge test
cd /d "%~dp0"
if not exist live_test.py goto notextracted
if exist ".venv\installed.txt" goto camera

echo First run: installing. This needs internet and takes a few minutes...
echo.
set "PY="
py -3.12 -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY=py -3.12"
if defined PY goto makeenv
python -c "import sys; sys.exit(sys.version_info[:2] != (3, 12))" >nul 2>&1
if not errorlevel 1 set "PY=python"
if not defined PY goto nopython

:makeenv
%PY% -m venv .venv
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "import cv2, mediapipe, ai_edge_litert.interpreter"
if errorlevel 1 goto noload
echo ok> ".venv\installed.txt"

:camera
echo.
echo Type the address shown by the IP Webcam app, for example 192.168.1.5:8080
echo (phone and laptop on the same Wi-Fi). Just press Enter for the laptop camera.
set "IP="
set "CAM="
set "CAMNAME=laptop camera"
set /p "IP=Camera: "
if not defined IP goto menu
set "IP=%IP:http://=%"
set "IP=%IP:/video=%"
set "IP=%IP:/=%"
set "CAM=--camera http://%IP%/video"
set "CAMNAME=phone %IP%"

:menu
echo.
echo  SignBridge test, camera: %CAMNAME%
echo  ---------------
echo  1 = Live (try any sign)
echo  2 = Guided test (10 tries per sign, saves the live accuracy)
echo  3 = Change the camera
echo  5 = Distance test (one distance at a time, 2 tries per sign)
echo  6 = Light test (one light level at a time, 2 tries per sign)
echo  7 = Idle test (60 seconds of hands that are NOT signing)
echo  8 = Camera calibration with a ruler
echo  R = Open the results folder
echo  Q = Quit
echo.
set "CHOICE="
set /p "CHOICE=Type a number and press Enter: "
if /i "%CHOICE%"=="1" ".venv\Scripts\python.exe" live_test.py %CAM%
if /i "%CHOICE%"=="2" ".venv\Scripts\python.exe" live_test.py --trials 10 %CAM%
if /i "%CHOICE%"=="3" goto camera
if /i "%CHOICE%"=="5" goto distance
if /i "%CHOICE%"=="6" goto light
if /i "%CHOICE%"=="7" ".venv\Scripts\python.exe" live_test.py --idle 60 %CAM%
if /i "%CHOICE%"=="8" ".venv\Scripts\python.exe" live_test.py --calibrate %CAM%
if /i "%CHOICE%"=="R" goto results
if /i "%CHOICE%"=="Q" exit /b 0
goto menu

:distance
set "VALUE="
set /p "VALUE=Distance from hand to camera in cm (ruler), for example 50 (just Enter = back): "
if not defined VALUE goto menu
".venv\Scripts\python.exe" live_test.py --trials 2 --condition distance=%VALUE% %CAM%
goto distance

:light
set "VALUE="
set /p "VALUE=Light next to the hand in lux (phone light-meter app), for example 120 (just Enter = back): "
if not defined VALUE goto menu
".venv\Scripts\python.exe" live_test.py --trials 2 --condition light=%VALUE% %CAM%
goto light

:results
if not exist "results\live" mkdir "results\live"
start "" "results\live"
goto menu


:notextracted
echo Right-click the zip, choose "Extract All", then run this file from the extracted folder.
goto end
:nopython
echo Python 3.12 was not found. Install it from python.org (tick "Add python.exe to PATH"), then run this file again.
goto end
:noload
echo The packages are installed but Windows cannot load them.
echo Install this from Microsoft, then run this file again: https://aka.ms/vs/17/release/vc_redist.x64.exe
goto end
:failed
echo.
echo The installation failed. Send a screenshot of this window.
:end
echo.
pause
