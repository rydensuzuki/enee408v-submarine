#!/bin/bash
# Run over SSH with motor-driver power physically disconnected.
set -euo pipefail
case "${1:-}" in
    class-suite-[0-9]*) release="$HOME/water-test/releases/$1" ;;
    *) printf 'Pass the staged class-suite release name.\n' >&2; exit 1 ;;
esac
base="$HOME/water-test"
test -s "$release/firmware.bin"
test -c /dev/ttyUSB0
mkdir -p "$base/results" "$base/panel"

# Use the preinstalled offline uploader on the project Pi if available.
offline="$HOME/submarine-code/offline/sub-upload-1203"
if [[ -d "$offline/esptool" ]]; then
    export PYTHONPATH="$offline${PYTHONPATH:+:$PYTHONPATH}"
fi
python3 -c 'import serial, esptool'
(
    flock -n 9 || { printf 'Stop the active test before installing.\n' >&2; exit 1; }
    if fuser /dev/ttyUSB0 >/dev/null 2>&1; then
        printf 'Another process is using the ESP32.\n' >&2; exit 1
    fi
    python3 -m esptool --chip esp32 --port /dev/ttyUSB0 --baud 115200 write_flash 0x10000 "$release/firmware.bin"
) 9>"$base/results/.water-test-serial.lock"

if [[ ! -e "$base/test-settings.json" ]]; then
    install -m 644 "$release/water_test_settings.json" "$base/test-settings.json"
fi
check="$base/results/check-$(date -u +%Y%m%dT%H%M%SZ)"
python3 "$release/water_test.py" --settings "$base/test-settings.json" --output "$check"
if [[ -e "$base/current" && ! -L "$base/current" ]]; then
    mv "$base/current" "$base/releases/prior-$(date -u +%Y%m%dT%H%M%SZ)"
fi
ln -s "$release" "$base/.class-current"
mv -Tf "$base/.class-current" "$base/current"

# Restart only this known panel script if it already owns TCP 8770.
pids="$(fuser -n tcp 8770 2>/dev/null || true)"
for pid in $pids; do
    if tr '\0' '\n' <"/proc/$pid/cmdline" | grep -Fxq "$base/panel/server.py"; then
        kill -TERM "$pid"
    else
        printf 'Port 8770 is held by another program; stop it before restarting the Pi panel.\n' >&2
        exit 1
    fi
done
install -m 644 "$release/panel/"{server.py,index.html,panel.js,panel.css} "$base/panel/"
# Start on the next Reconnect Pi, when the old listener has released the port.
printf 'Class firmware and passive pressure check succeeded. Open the class panel and click Reconnect Pi.\n'
