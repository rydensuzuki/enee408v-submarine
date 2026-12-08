#!/bin/bash
set -euo pipefail

panel=http://127.0.0.1:8770
folder="$(cd -- "$(dirname -- "$0")/tools/water_panel" && pwd)"
log="${TMPDIR:-/tmp}/enee408v-water-mac-panel.log"
ready() {
    /usr/bin/curl -fsS --max-time 2 "$panel/panel.js" 2>/dev/null | /usr/bin/grep -Fq '/local/reconnect'
}
if ! ready; then
    if [[ -z "${WATER_TEST_PI:-}" ]]; then
        read -r -p 'Pi SSH destination (user@host): ' WATER_TEST_PI
        export WATER_TEST_PI
    fi
    PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 - "$folder/mac_panel.py" "$log" <<'PYTHON'
import subprocess
import sys
with open(sys.argv[2], 'ab') as log:
    subprocess.Popen(['/usr/bin/python3', sys.argv[1]], stdin=subprocess.DEVNULL,
                     stdout=log, stderr=log, start_new_session=True, close_fds=True)
PYTHON
    for _ in {1..10}; do
        if ready; then break; fi
        sleep .2
    done
    if ! ready; then
        printf 'Could not open the local panel. See %s for details.\n' "$log"
        read -r -p 'Press Enter to close. ' || true
        exit 1
    fi
fi
/usr/bin/open "$panel/"
