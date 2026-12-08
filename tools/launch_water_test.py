#!/usr/bin/env python3
"""Explicit one-shot launcher; survives SSH loss and never restarts at boot."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys

def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check',action='store_true',help='Check the Bar30 without arming')
    mode.add_argument('--confirm-zero-in-air',action='store_true',help='Launch the wet test with the sensor in air')
    a=p.parse_args()
    base=Path.home()/'water-test'; stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    name=('check-' if a.check else 'run-')+stamp
    out=base/'results'/name; out.parent.mkdir(parents=True,exist_ok=True)
    log=out.parent/(name+'.console.log')
    command=[sys.executable,str(Path(__file__).with_name('water_test.py')),'--output',str(out)]
    if not a.check:
        command.extend(['--run','--confirm-zero-in-air'])
    with log.open('x') as f:
        child=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True,close_fds=True)
    print(f'Launched PID {child.pid}. Results: {out}\nConsole: {log}',flush=True)
    if not a.check:
        print('Keep sensor face in AIR and level until the console says AIR ZERO COMPLETE.\n'
              'Lower and hold the sub level at about 20 cm sensor depth. Release with 10 seconds left.')
    print(f'To stop while connected: kill -TERM {child.pid}',flush=True)
if __name__=='__main__':main()
