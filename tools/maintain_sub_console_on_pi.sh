#!/bin/bash
# Called only by the Mac console's connection and upload tools.
set -euo pipefail
base="$HOME/water-test"
mkdir -p "$base/results" "$base/panel"
exec 9>"$base/results/.water-test-serial.lock"
flock -n 9 || { printf 'Stop the active test before resetting or uploading.\n' >&2; exit 1; }

restart_panel() {
    local pid
    for pid in $(fuser -n tcp 8770 2>/dev/null || true); do
        if ! tr '\0' '\n' <"/proc/$pid/cmdline" | grep -Fxq "$base/panel/server.py"; then
            printf 'TCP 8770 is in use by another application.\n' >&2; exit 1
        fi
        kill -TERM "$pid"
    done
    for _ in {1..20}; do
        if ! fuser -n tcp 8770 >/dev/null 2>&1; then break; fi
        sleep .1
    done
    test -s "$base/panel/server.py"
    nohup python3 "$base/panel/server.py" >>"$base/panel/server.log" 2>&1 </dev/null 9>&- &
}

case "${1:-}" in
    restart)
        restart_panel
        ;;
    reset-esp)
        [[ "${2:-}" == isolated ]] || exit 1
        if fuser /dev/ttyUSB0 >/dev/null 2>&1; then exit 1; fi
        python3 - <<'PY'
import serial
import time
board=serial.Serial(port=None,baudrate=115200,exclusive=True)
board.port='/dev/ttyUSB0'
board.dtr=False
board.rts=False
with board:
    board.rts=True
    time.sleep(.15)
    board.rts=False
PY
        ;;
    upload)
        [[ "${2:-}" =~ ^console-[0-9TZ]+-[0-9a-f]{8}$ ]] || exit 1
        release="$base/releases/$2"
        test -s "$release/water_test.py"
        test -s "$release/panel/server.py"
        python3 -c 'import serial'
        PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$release" python3 - "$release/water_test_settings.json" <<'PY'
from pathlib import Path
import ast
import sys
from test_suite_settings import load_settings
settings = Path(sys.argv[1])
load_settings(settings)
for filename in ('water_test.py', 'camera_record.py', 'panel/server.py'):
    source = settings.parent / filename
    ast.parse(source.read_text(), filename=str(source))
PY
        if [[ "${3:-}" == flash ]]; then
            [[ "${4:-}" == isolated ]] || exit 1
            if fuser /dev/ttyUSB0 >/dev/null 2>&1; then exit 1; fi
            offline="$HOME/submarine-code/offline/sub-upload-1203"
            if [[ -d "$offline/esptool" ]]; then
                export PYTHONPATH="$offline${PYTHONPATH:+:$PYTHONPATH}"
            fi
            (cd "$release" && sha256sum -c firmware.sha256)
            python3 -m esptool --chip esp32 --port /dev/ttyUSB0 --baud 115200 write_flash 0x10000 "$release/firmware.bin"
        fi
        if [[ ! -e "$base/test-settings.json" || "${5:-}" == settings ]]; then
            install -m 644 "$release/water_test_settings.json" "$base/.console-settings.new"
            mv -f "$base/.console-settings.new" "$base/test-settings.json"
        fi
        if [[ -e "$base/current" && ! -L "$base/current" ]]; then
            mv "$base/current" "$base/releases/prior-$(date -u +%Y%m%dT%H%M%SZ)"
        fi
        ln -s "$release" "$base/.$2.current"
        mv -Tf "$base/.$2.current" "$base/current"
        for file in server.py index.html panel.js panel.css; do
            install -m 644 "$release/panel/$file" "$base/panel/.$file.new"
            mv -f "$base/panel/.$file.new" "$base/panel/$file"
        done
        restart_panel
        ;;
    *) exit 2 ;;
esac
