#!/usr/bin/env python3
"""Local LSM9DS1 dashboard, reading locally on Pi or through SSH."""
import argparse
import json
import subprocess
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from orientation import Orientation
fusion = Orientation()

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--serial', help='ESP32 USB serial port running imu_test')
parser.add_argument('--ssh', help='Pi SSH destination, e.g. ryden@192.168.77.2')
parser.add_argument('--python', default='python3', help='Python executable on sensor host, with Adafruit libraries installed')
parser.add_argument('--port', type=int, default=8766)
args = parser.parse_args()
lock = threading.Lock()
rows = deque(maxlen=36000)
state = {'error': 'Connecting…', 'sample': None, 'received': None}
retry = threading.Event()
pressure_state = {'error': 'No pressure samples yet', 'sample': None, 'received': None}
pressure_rows = deque(maxlen=9000)

def accept_sample(sample):
    import math
    if not isinstance(sample, dict):
        return
    if sample.get('kind') == 'pressure':
        with lock:
            if sample.get('valid') is not True:
                pressure_state['error'] = str(sample.get('error', 'Invalid pressure sample'))
                return
            if not all(isinstance(sample.get(k), (float,int)) and math.isfinite(sample[k]) for k in ('pressure_mbar','temperature')):
                pressure_state['error'] = 'Malformed pressure sample'
                return
            sample['time'] = time.time()
            pressure_state.update(error=None, sample=sample, received=time.monotonic())
            pressure_rows.append(sample)
        return
    if 'error' in sample:

        with lock:
            state['error'] = str(sample['error'])
        return
    for key in ('acceleration', 'gyro', 'magnetic'):
        if not isinstance(sample.get(key), list) or len(sample[key]) != 3:
            return
    values = sample['acceleration'] + sample['gyro'] + sample['magnetic'] + [sample.get('temperature')]
    if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in values):
        return
    sample.setdefault('time', time.time())
    with lock:
        clock = sample.get('device_ms', sample['time']*1000)/1000
        sample['orientation'] = fusion.update(sample['acceleration'], sample['gyro'], clock)
        state.update(error=None, sample=sample, received=time.monotonic())
        rows.append(sample)

def serial_loop():
    import serial
    while True:
        with lock:
            state.update(error='Connecting USB…', sample=None, received=None)
        try:
            with serial.Serial(args.serial, 115200, timeout=1, exclusive=True) as device:
                while True:
                    line = device.read_until(b'\n', size=2048)
                    if not line or not line.endswith(b'\n'):
                        continue
                    try:
                        accept_sample(json.loads(line))
                    except (ValueError, UnicodeError):
                        pass
        except Exception as exc:
            with lock:
                state['error'] = str(exc)
        retry.wait()
        retry.clear()

def read_loop():
    while True:
        with lock:
            state.update(error='Connecting…', sample=None, received=None)
        import shlex
        command = [args.python, '-u', '-']
        if args.ssh:
            command = ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5', '-o', 'ServerAliveInterval=3', '-o', 'ServerAliveCountMax=2', args.ssh, shlex.join(command)]
        try:
            process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            process.stdin.write((ROOT/'reader.py').read_text())
            process.stdin.close()
            for line in process.stdout:
                try:
                    accept_sample(json.loads(line))
                except (ValueError, TypeError):
                    pass
            error = process.stderr.read().strip()
            process.wait()
            with lock:
                state['error'] = error or state['error'] or 'Reader stopped; retry connection.'
        except Exception as exc:
            with lock:
                state['error'] = str(exc)
        retry.wait()
        retry.clear()

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_GET(self):
        if self.headers.get('Host') != f'127.0.0.1:{args.port}':
            self.send_error(403); return
        path = self.path.split('?')[0]
        mime = 'application/json'
        if path == '/api/state':
            with lock:
                result = dict(state)
                result['age'] = None if state['received'] is None else time.monotonic()-state['received']
                result.pop('received')
                result['pressure'] = dict(pressure_state)
                result['pressure']['age'] = None if pressure_state['received'] is None else time.monotonic()-pressure_state['received']
                result['pressure'].pop('received')
            data = json.dumps(result).encode()
        elif path == '/api/pressure.csv':
            import csv, io
            output = io.StringIO()
            writer = csv.writer(output)
            writer.writerow(['unix_time','device_ms','pressure_mbar','temperature_C'])
            with lock:
                for s in pressure_rows:
                    writer.writerow([s['time'],s['device_ms'],s['pressure_mbar'],s['temperature']])
            data = output.getvalue().encode(); mime='text/csv'
        elif path == '/api/export':
            import csv, io
            output = io.StringIO()
            writer = csv.writer(output)
            writer.writerow(['unix_time','ax_m_s2','ay_m_s2','az_m_s2','gx_rad_s','gy_rad_s','gz_rad_s','mx_uT','my_uT','mz_uT','temperature_C','roll_deg','pitch_deg','relative_yaw_deg'])
            with lock:
                for s in rows:
                    o = s.get('orientation') or {}
                    writer.writerow([s['time']]+s['acceleration']+s['gyro']+s['magnetic']+[s['temperature']]+[o.get(k,'') for k in ('roll','pitch','yaw')])
            data = output.getvalue().encode(); mime='text/csv'
        elif path in ('/', '/ui.js', '/style.css'):
            name = 'index.html' if path == '/' else path[1:]
            data=(ROOT/name).read_bytes()
            mime={'html':'text/html','js':'text/javascript','css':'text/css'}[name.split('.')[-1]]
        else:
            self.send_error(404); return
        self.send_response(200)
        self.send_header('Content-Type', mime)
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers(); self.wfile.write(data)
    def do_POST(self):
        origin=f'http://127.0.0.1:{args.port}'
        if self.headers.get('Origin') != origin or self.headers.get('Host') != f'127.0.0.1:{args.port}' or self.path not in ('/api/retry','/api/calibrate','/api/zero-yaw'):
            self.send_error(403); return
        with lock:
            if self.path == '/api/calibrate': fusion.calibrate()
            elif self.path == '/api/zero-yaw': fusion.zero_yaw()
            else: retry.set()
        self.send_response(204); self.end_headers()

if __name__ == '__main__':
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    threading.Thread(target=serial_loop if args.serial else read_loop,daemon=True).start()
    print(f'IMU dashboard: http://127.0.0.1:{args.port}',flush=True)
    server.serve_forever()
