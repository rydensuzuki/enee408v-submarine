#!/bin/bash
set -euo pipefail
project="$(cd -- "$(dirname -- "$0")" && pwd)"
mode="${1:-panel}"
pi="${WATER_TEST_PI:-}"
if [[ -z "$pi" ]]; then
    read -r -p 'Pi SSH destination (user@host): ' pi
fi
if [[ ! "$pi" =~ ^[a-zA-Z0-9_.-]+@[a-zA-Z0-9_.-]+$ ]]; then
    printf 'Use an SSH destination like user@pi-hostname.\n' >&2
    exit 1
fi
panel="http://127.0.0.1:8772"
log="${TMPDIR:-/tmp}/enee408v-class-panel.log"
case "$mode" in
    panel)
        if ! curl -fsS --max-time 1 "$panel/" >/dev/null 2>&1; then
            PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 - "$project/tools/water_panel/mac_panel.py" "$pi" "$log" <<'PY'
import subprocess
import sys
with open(sys.argv[3], 'ab') as log:
    subprocess.Popen([sys.executable, sys.argv[1], '--pi', sys.argv[2],
                      '--port', '8772', '--tunnel-port', '18772'],
                     stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                     start_new_session=True, close_fds=True)
PY
        fi
        for _ in {1..12}; do
            if curl -fsS --max-time 1 "$panel/" >/dev/null 2>&1; then
                /usr/bin/open "$panel/"
                exit
            fi
            sleep .2
        done
        printf 'Could not start the Mac panel. Check %s for details.\n' "$log" >&2
        exit 1
        ;;
    settings)
        /usr/bin/scp -o BatchMode=yes "$project/tools/water_test_settings.json" "$pi:water-test/.test-settings.new"
        /usr/bin/ssh -o BatchMode=yes "$pi" 'mv ~/water-test/.test-settings.new ~/water-test/test-settings.json'
        printf 'Settings uploaded. The next test reads them when it starts.\n'
        ;;
    install)
        printf 'Disconnect motor-driver power; keep the Pi and ESP32 powered by USB.\n'
        read -r -p 'Type DISCONNECTED once motor power is isolated: ' confirmed
        [[ "$confirmed" == DISCONNECTED ]] || exit 1
        image="$project/firmware.bin"
        if [[ ! -s "$image" ]]; then image="$project/firmware/.pio/build/water_class_suite/firmware.bin"; fi
        test -s "$image" || { printf 'Build the water_class_suite profile first.\n' >&2; exit 1; }
        release="class-suite-$(date -u +%Y%m%dT%H%M%SZ)"
        /usr/bin/ssh -o BatchMode=yes "$pi" "mkdir -p ~/water-test/releases/$release/panel"
        stage="$pi:water-test/releases/$release"
        /usr/bin/scp -o BatchMode=yes "$image" "$stage/firmware.bin"
        /usr/bin/scp -o BatchMode=yes "$project/tools/"{water_test.py,test_suite_settings.py,water_test_settings.json} "$stage/"
        /usr/bin/scp -o BatchMode=yes "$project/tools/water_panel/"{server.py,index.html,panel.js,panel.css} "$stage/panel/"
        /usr/bin/ssh -o BatchMode=yes "$pi" "bash -s -- '$release'" <"$project/tools/install_class_suite_on_pi.sh"
        ;;
    *) printf 'Usage: %s [panel|settings|install]\n' "$0" >&2; exit 1 ;;
esac
