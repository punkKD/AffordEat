#!/usr/bin/env bash
set -euo pipefail

export DISPLAY=:99
export QT_QPA_PLATFORM=xcb

pids=()
cleanup() {
    if (("${#pids[@]}")); then
        kill "${pids[@]}" 2>/dev/null || true
        wait "${pids[@]}" 2>/dev/null || true
    fi
}
trap cleanup EXIT
trap 'exit 143' TERM
trap 'exit 130' INT

Xvfb "$DISPLAY" -screen 0 1280x800x24 -nolisten tcp &
pids+=("$!")

for attempt in {1..100}; do
    if xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then
        break
    fi
    sleep 0.1
done
xdpyinfo -display "$DISPLAY" >/dev/null

openbox &
pids+=("$!")
x11vnc -display "$DISPLAY" -rfbport 5900 -localhost -nopw -forever -shared -noxdamage &
pids+=("$!")
websockify --web=/usr/share/novnc 0.0.0.0:6080 127.0.0.1:5900 &
pids+=("$!")
python -u main_gui.py &
pids+=("$!")

# Stop the display services when Smart-Grocer closes or a service fails.
wait -n "${pids[@]}"
