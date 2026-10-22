#!/usr/bin/env python3
"""Interactive serial commands plus complete timestamped device log. No auto ARM/ZERO."""
import argparse
from pathlib import Path
import threading
import serial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    done = threading.Event()
    with args.output.open('x') as log, serial.Serial(args.port, 115200, timeout=0.2) as device:
        def read():
            try:
                while not done.is_set():
                    line = device.readline().decode('utf-8', errors='replace')
                    if line:
                        log.write(line)
                        log.flush()
                        print(line, end='', flush=True)
            except serial.SerialException as exc:
                print(f'Serial disconnected: {exc}')
                done.set()
        thread = threading.Thread(target=read, daemon=True)
        thread.start()
        print('Enter firmware commands; EXIT or Ctrl+C sends STOP. Opening serial may reset board.')
        try:
            while not done.is_set():
                command = input().strip()
                if command == 'EXIT':
                    break
                if command:
                    device.write((command + '\n').encode('ascii'))
        except (KeyboardInterrupt, EOFError, serial.SerialException):
            pass
        finally:
            try:
                device.write(b'STOP\n')
                device.flush()
            except serial.SerialException:
                pass
            done.set()
            thread.join(timeout=1)


if __name__ == '__main__':
    main()
