#!/bin/bash
set -euo pipefail
project="$(cd -- "$(dirname -- "$0")" && pwd)"
url=http://127.0.0.1:8773
log="${TMPDIR:-/tmp}/enee408v-submarine-control.log"
if ! /usr/bin/curl -fsS --max-time 2 "$url/local/status" >/dev/null 2>&1; then
    PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 - "$project/tools/water_panel/mac_panel.py" "$log" <<'PY'
import os
import subprocess
import sys
with open(sys.argv[2], 'ab') as log:
    subprocess.Popen([sys.executable,sys.argv[1],'--port','8773','--tunnel-port','18773',
                      '--pi',os.environ.get('WATER_TEST_PI','')],stdin=subprocess.DEVNULL,
                     stdout=log,stderr=log,start_new_session=True,close_fds=True)
PY
fi
for _ in {1..15}; do
    if /usr/bin/curl -fsS --max-time 1 "$url/local/status" >/dev/null 2>&1; then
        /usr/bin/open "$url/"
        exit
    fi
    sleep .2
done
printf 'The Mac app could not start. See %s\n' "$log" >&2
exit 1
