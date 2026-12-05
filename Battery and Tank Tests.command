#!/bin/zsh
cd "${0:A:h}"
if [[ ! -x .venv/bin/python ]]; then
  python3 -m venv .venv || exit 1
fi
.venv/bin/python -c 'import serial' 2>/dev/null || .venv/bin/python -m pip install -r tools/requirements.txt || exit 1
.venv/bin/python tools/motor_gui/app.py --integration
