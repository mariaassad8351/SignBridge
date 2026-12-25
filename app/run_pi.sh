#!/usr/bin/env bash
# Raspberry Pi OS (64-bit). First run: installs everything (internet, a few minutes). Then opens the test menu.
#   bash run_pi.sh                        USB webcam if one is plugged in, otherwise the Pi ribbon camera
#   bash run_pi.sh picam                  Pi ribbon camera, also when a webcam is plugged in
#   bash run_pi.sh 192.168.1.5:8080       phone camera (IP Webcam app, same Wi-Fi)
# Python 3.12 (the version used everywhere else) is put inside this folder by uv; the Pi's own Python is not changed.
cd "$(dirname "$0")" || exit 1
fail() { echo; echo "The installation failed. Send a photo of this screen."; exit 1; }
if [ "$(uname -m)" != aarch64 ]; then echo "This needs the 64-bit Raspberry Pi OS (this one is $(uname -m))."; exit 1; fi
if [ ! -f .venv/installed.txt ]; then
  echo "First run: installing. Keep the Pi plugged in and online..."
  export UV_PYTHON_INSTALL_DIR="$PWD/.python" UV_CACHE_DIR="$PWD/.uv/cache"
  python3 -c "import ensurepip" 2>/dev/null || sudo apt-get install -y python3-venv || fail
  python3 -m venv .uv && .uv/bin/pip install -q --disable-pip-version-check uv==0.7.21 || fail
  rm -rf .venv && .uv/bin/uv venv -q --managed-python --python 3.12 .venv || fail
  .uv/bin/uv pip install --python .venv/bin/python -r requirements.txt || fail
  .venv/bin/python -c "from live_test import Pipeline; Pipeline('model')" || fail      # really starts the hand detector and the model
  rm -rf .uv/cache
  echo ok > .venv/installed.txt
fi
cam=$1
if [ -z "$cam" ]; then
  cam=picam
  for v in /sys/class/video4linux/video*; do      # a USB webcam is found by its driver: /dev/video0 is the ribbon camera
    if [ "$(basename "$(readlink -f "$v/device/driver")")" = uvcvideo ] && [ "$(cat "$v/index")" = 0 ]; then cam=/dev/${v##*/}; break; fi
  done
fi
# Left half of the screen: the camera. Right half: the website, where the patient reads the doctor's words.
SITE=https://signbridge.YOUR-NAME.workers.dev      # the address of your own website (see cloud/README.md)
BAR=36                                            # height of the Pi's taskbar
TOP=$((BAR + 26))                                 # taskbar + title bar of the window
export DISPLAY=${DISPLAY:-:0} XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}
read -r W H < <(WAYLAND_DISPLAY=${WAYLAND_DISPLAY:-wayland-0} wlr-randr 2>/dev/null | sed -n 's/^ *\([0-9]*\)x\([0-9]*\) px.*current.*/\1 \2/p')
TOUCH=--touch
if [ -n "$W" ]; then
  half=$((W / 2))
  TOUCH="--touch --window 0,$TOP,$half,$((H - TOP))"
  if pgrep -x chromium >/dev/null; then
    echo "Chromium is already open: drag its title bar to the right edge of the screen, or close it and start again."
  else
    setsid chromium --app="$SITE" --password-store=basic --ozone-platform=x11 \
      --window-position="$half,$BAR" --window-size="$half,$((H - BAR))" >/dev/null 2>&1 </dev/null &
  fi
fi
PY="$PWD/.venv/bin/python" OUT=results/live TOUCH="$TOUCH" exec bash ./run_linux.sh "$cam"
