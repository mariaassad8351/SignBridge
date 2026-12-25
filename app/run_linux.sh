#!/usr/bin/env bash
# The menu of run_windows.bat for Linux. Practice results go to results/live/practice, away from the real measurements.
#   app/run_linux.sh                      laptop camera
#   app/run_linux.sh 192.168.1.5:8080     phone camera (IP Webcam app, same Wi-Fi)
# On a Raspberry Pi use run_pi.sh, which installs everything and then opens this menu.
cd "$(dirname "$0")/.." || exit 1
PY=${PY:-.venv/bin/python}
CAM=0
if [ "$1" = picam ]; then CAM=picam; elif [[ $1 == /dev/video* ]]; then CAM=${1#/dev/video}; elif [ -n "$1" ]; then ip=${1#http://}; CAM="http://${ip%%/*}/video"; fi
live() { "$PY" app/live_test.py --camera "$CAM" --out "${OUT:-results/live/practice}" $TOUCH "$@"; }
trap '[ -n "$SERVER" ] && kill "$SERVER" 2>/dev/null' EXIT

while true; do
  cat <<MENU

 SignBridge test (camera: $CAM)
 1 = Live (try any sign)
 2 = Guided test (10 tries per sign, saves the live accuracy)
 5 = Distance test (2 tries per sign)
 6 = Light test (2 tries per sign)
 7 = Idle test (60 seconds of hands that are NOT signing)
 8 = Camera calibration with a ruler
 Q = Quit
MENU
  read -rp "Type a number and press Enter: " choice || exit 0
  case $choice in
    1) live --speak $([ -f app/cloud.json ] && echo --cloud) ;;      # spoken on the speaker; with cloud.json also sent to the website
    2) live --trials 10 ;;
    5) read -rp "Distance from hand to camera in cm: " v; [ -n "$v" ] && live --trials 2 --condition "distance=$v" ;;
    6) read -rp "Light next to the hand in lux: " v; [ -n "$v" ] && live --trials 2 --condition "light=$v" ;;
    7) live --idle 60 ;;
    8) live --calibrate ;;
    q|Q) exit 0 ;;
  esac
done
