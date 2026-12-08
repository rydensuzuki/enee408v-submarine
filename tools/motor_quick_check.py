"""One-shot bench diagnostic using the ESP32's bounded individual-pulse commands."""
import argparse
from itertools import count
import re
import time
import serial

MOTORS = ('HL', 'HR', 'VL', 'VR', 'LAT')
EFFORT = 0.25
DURATION_MS = 900

def send(port, command):
    port.write((command + '\n').encode('ascii'))

def read(port, timeout, accept):
    deadline = time.monotonic() + timeout
    received = []
    while time.monotonic() < deadline:
        line = port.readline().decode('ascii', errors='replace').strip()
        if line:
            received.append(line)
        if line.startswith('# ERROR'):
            raise RuntimeError(line)
        if accept(line):
            return line
    raise RuntimeError(f'Timed out waiting for ESP32 confirmation. Received: {received[-12:]}')

tags = count(101)

def status(port):
    tag=next(tags)
    pattern=re.compile(rf'@{tag} ([01]) ([01])'+r' (-?\d{1,2})'*len(MOTORS)+r'(?=$|[^0-9 ])')
    send(port, f'SNAP {tag}')
    line=read(port, .45, lambda line: bool(pattern.search(line)))
    armed, active, *values = map(int,pattern.search(line).groups())
    return armed, active, dict(zip(MOTORS,values))

def check_stopped(port):
    armed, active, outputs = status(port)
    if armed or active or any(outputs.values()):
        raise RuntimeError(f'Motors did not report stopped: {outputs}')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', default='/dev/ttyUSB0')
    parser.add_argument('--confirm-clear', action='store_true', required=True,
                        help='Confirm the vehicle is secured and everyone is clear of the thrusters')
    args = parser.parse_args()
    with serial.Serial(args.port, 115200, timeout=.08, write_timeout=.2, exclusive=True) as port:
        time.sleep(1.1)
        port.reset_input_buffer()
        try:
            send(port, 'STOP')
            check_stopped(port)
            for name in MOTORS:
                print(f'{name} pulse: {EFFORT:.0%} for {DURATION_MS} ms', flush=True)
                send(port, 'ARM')
                read(port, 0.5, lambda line: '# ARMED' in line)
                send(port, f'MOTOR {name} {EFFORT:.2f} {DURATION_MS}')
                read(port, 0.5, lambda line: f'# PULSE {DURATION_MS} ms' in line)
                time.sleep(.55)
                armed, active, outputs = status(port)
                if not armed or not active or outputs[name]<=0 or any(outputs[m] for m in MOTORS if m!=name):
                    raise RuntimeError(f'Unexpected {name} pulse output: {armed=}, {active=}, {outputs=}')
                time.sleep(.45)
                check_stopped(port)
                print(f'{name} reported {outputs[name]}%; all stopped after pulse.', flush=True)
                time.sleep(1.4)
        finally:
            send(port, 'STOP')


if __name__ == '__main__':
    main()
