#!/usr/bin/env python3
"""Loopback-only control panel for the existing Pi water-test runner."""
import argparse
import csv
import fcntl
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

RUN_NAME = re.compile(r'(?:run|check)-\d{8}T\d{6}(?:\.\d{6})?Z')
AIR_ZERO = 'AIR ZERO COMPLETE'
RUN_FILES = {
    'events': ('events.jsonl','application/x-ndjson'),
    'serial': ('serial.log','text/plain'),
    'configuration': ('configuration.json','application/json'),
    'summary': ('summary.json','application/json'),
}
CHANNEL_ORDER = ('hl','hr','vl','vr','lat')
TESTS = {'bench', 'log', 'direction', 'rise', 'dive', 'hold', 'continuous', 'hold_ascent', 'sensors'}
DEPTH_HOLD_MAX_POWER_PCT = 100
BENCH_MAX_POWER_PCT = 100
MOTORS = {'all', 'HL', 'HR', 'VL', 'VR', 'LAT'}
FILES = {'/': ('index.html', 'text/html'), '/panel.js': ('panel.js', 'text/javascript'),
         '/panel.css': ('panel.css', 'text/css')}


def read_json(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def read_summary(directory):
    return read_json(directory / 'summary.json')


def read_rows(directory):
    try:
        with (directory / 'samples.csv').open(newline='') as source:
            yield from (row for row in csv.DictReader(source) if row.get('vr') is not None)
    except FileNotFoundError:
        return


def latest_sample(directory):
    try:
        with (directory / 'samples.csv').open('rb') as f:
            f.seek(max(0, f.seek(0, 2)-4096))
            lines = f.read().decode('utf8', errors='ignore').splitlines()
        for line in reversed(lines):
            fields = line.split(',')
            if len(fields)>13 and fields[0].replace('.','',1).isdigit():
                return fields

    except FileNotFoundError:
        pass
    return None


def telemetry(fields):
    if not fields:
        return None
    try:
        values = {'pressure': float(fields[7]), 'temperature': float(fields[8]),
                  'depth_cm': 100*float(fields[9]) if fields[10]=='1' else None,
                  't':float(fields[0])}
    except ValueError:
        return None
    if any(value is not None and not math.isfinite(value) for value in values.values()):
        return None
    return values


def motor_outputs(fields):
    if not fields:
        return None
    return {channel:finite(fields[i]) if len(fields)>i else None
            for channel,i in zip(CHANNEL_ORDER,(15,16,13,14,17))}


def finite(value):
    try:
        number=float(value)
        return number if math.isfinite(number) else None
    except (ValueError, TypeError):
        return None


def options_for(test, query):
    if test=='camera_hold':
        test='hold_ascent'
    ranges = {
        'bench': {'power': (5,BENCH_MAX_POWER_PCT), 'pulse': (300,3000),
                  'max_power': (5,BENCH_MAX_POWER_PCT), 'max_pulse': (300,3000)},
        'hold': {'power': (5,DEPTH_HOLD_MAX_POWER_PCT), 'depth': (8,45), 'duration': (5,120)},
        'continuous': {'power': (5,DEPTH_HOLD_MAX_POWER_PCT), 'depth': (8,45)},
        'hold_ascent': {'power': (5,DEPTH_HOLD_MAX_POWER_PCT), 'depth': (8,45)},
        'direction': {'power': (5,DEPTH_HOLD_MAX_POWER_PCT)},
    }
    names = {'power':'--power-pct','pulse':'--pulse-ms','depth':'--depth-cm','duration':'--duration-s','max_power':'--bench-limit-power','max_pulse':'--bench-limit-ms'}
    output = []
    numbers = {}
    for key,(low,high) in ranges.get(test,{}).items():
        if key not in query:
            continue
        raw = query[key][0]
        if not re.fullmatch(r'[0-9]{1,4}',raw) or not low<=int(raw)<=high:
            raise ValueError(f'{key.capitalize()} must be between {low} and {high}.')
        numbers[key]=int(raw)
        output.extend((names[key],str(numbers[key])))
    if test=='bench' and (numbers.get('power',25)>numbers.get('max_power',BENCH_MAX_POWER_PCT) or
                          numbers.get('pulse',900)>numbers.get('max_pulse',3000)):
        raise ValueError('Pulse power or length is greater than your bench limit.')
    for key,arg in [('mass','--vehicle-mass-g'),('ballast','--ballast-g')]:
        raw=query.get(key,[''])[0].strip()
        if raw:
            if not re.fullmatch(r'[0-9]{1,5}(?:\.[0-9]{1,3})?',raw) or float(raw)>50000:
                raise ValueError('Vehicle mass and ballast must be between 0 and 50000 g.')
            output.extend((arg,raw))
    for key,arg,limit in [('label','--label',48),('notes','--notes',240)]:
        raw=query.get(key,[''])[0].strip()
        if len(raw)>limit or any(ord(c)<32 for c in raw):
            raise ValueError(f'{key.capitalize()} is limited to {limit} characters on one line.')
        if raw:
            output.append(arg+'='+raw)
    return output


class Panel:
    def __init__(self, base, serial_port):
        self.base = base
        self.results = base / 'results'
        self.results.mkdir(parents=True, exist_ok=True)
        self.port = serial_port
        self.lock = threading.Lock()
        self.job = None
        self.connected = False
        self.settings = base / 'test-settings.json'

    def active(self):
        return self.job is not None and self.job['process'].poll() is None

    def serial_busy(self):
        with (self.results / '.water-test-serial.lock').open('a') as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
        return False

    def stop_sensors(self):
        if self.active() and self.job['test']=='sensors':
            self.job['process'].terminate()
            try:
                self.job['process'].wait(timeout=2)
            except subprocess.TimeoutExpired as error:
                raise ValueError('Sensor reader is still shutting down. Try again.') from error

    def launch(self, run, test="hold", motor="all", sign="1", options=None):
        options = options or []
        with_camera = test=='camera_hold'
        if with_camera:
            test='hold_ascent'
        if test not in ('sensors','camera'):
            self.stop_sensors()
        if self.active() or self.serial_busy():
            raise ValueError('A check or test is already using the ESP32.')
        if test!='camera' and not self.port.exists():
            self.connected = False
            raise ValueError('The ESP32 USB device is missing. Plug it in, then click Connect.')
        suite = self.settings.is_file()
        if test not in TESTS | {'camera'} or motor not in MOTORS or sign not in ('1','-1'):
            raise ValueError('Unknown test or motor selection.')
        if test not in ('hold','sensors','camera') and not suite:
            raise ValueError('Install the classroom test suite first.')
        name = ('run-' if run else 'check-') + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
        runner = self.base / 'current' / 'water_test.py'
        cmd = [sys.executable, str(runner), '--port', str(self.port), '--output', str(self.results / name)]
        if suite:
            cmd += ['--settings', str(self.settings)]
        if run:
            cmd += ['--run', '--test', test]
            if test=='bench':
                cmd += ['--confirm-bench-clear', '--motor', motor, '--sign='+sign]
            elif test!='sensors':
                cmd += ['--confirm-zero-in-air']
            cmd += options
        if with_camera:
            cmd.append('--record-camera')
        if test=='camera':
            cmd=[sys.executable, str(runner.with_name('camera_record.py')), str(self.results / name), '--dry']
        with (self.results / (name + '.console.log')).open('x') as log:
            process = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                       start_new_session=True, close_fds=True)
        self.job = {'name': name, 'run': run, 'test': test if run else 'check', 'process': process, 'started': time.monotonic()}
        if not run:
            self.connected = False

    def status(self):
        live = self.active()
        job = self.job
        suite = self.settings.is_file()
        result = {'connected': self.connected, 'active': live, 'run': None,
                  'phase': 'idle', 'seconds': None, 'summary': None,
                  'test': None, 'suite': suite, 'hold_ascent_available': suite,
                  'depth_hold_max_power_pct': DEPTH_HOLD_MAX_POWER_PCT,
                  'bench_max_power_pct': BENCH_MAX_POWER_PCT,
                  'camera_available': (self.base / 'current/camera_record.py').is_file(),
                  'console': 2, 'usb': self.port.exists(), 'telemetry': None}
        if job:
            name = job['name']
            directory = self.results / name
            summary = read_summary(directory)
            result['camera']=read_json(directory / 'camera.json')
            result['preview_available']=(directory / 'preview.jpg').is_file()
            result.update(run=name, summary=summary, test=job.get("test"))
            if not live and summary is None:
                console = (self.results / (name + '.console.log')).read_text(errors='replace').splitlines()
                result['summary'] = {'status': 'aborted', 'error': console[-1] if console else 'Runner exited before recording data.'}
            if not job['run'] and not live and not job.get('check_read'):
                self.connected = bool(summary and summary.get('status') == 'completed')
                job['check_read'] = True
            if live:
                fields=latest_sample(directory)
                phase=fields[1] if fields else 'startup'
                result['telemetry']=telemetry(fields)
                result['motor_outputs']=motor_outputs(fields)
                result['elapsed_s']=max(0, int(time.monotonic()-job['started']))
                result['phase'] = phase if job['run'] else 'checking'
                if job.get('test')=='hold_ascent':
                    result['seconds']=None if phase in ('startup','passive_check','air_zero') else 0
                elif job['run'] and job.get('test') not in ('bench','sensors') and phase in ('startup','passive_check','air_zero','launch_delay'):
                    try:
                        for line in (directory / 'events.jsonl').read_text().splitlines():
                            event = json.loads(line)
                            if event['event'].startswith(AIR_ZERO):
                                result['seconds'] = max(0, math.ceil(job['started'] + event['t'] + 35 - time.monotonic()))
                                break
                    except (FileNotFoundError, ValueError):
                        pass
                elif job['run']:
                    result['seconds']=0
        if not self.port.exists():
            self.connected = False
        result['connected'] = self.connected
        result['busy'] = live or self.serial_busy()
        result['runs'] = [p.name for p in sorted(self.results.glob('run-*'), reverse=True)
                          if RUN_NAME.fullmatch(p.name) and p.is_dir()][:20]
        return result

    def result_directory(self, run):
        if not RUN_NAME.fullmatch(run):
            raise ValueError('Unknown run.')
        directory = self.results / run
        if not directory.is_dir():
            raise ValueError('Unknown run.')
        return directory

    def result(self, directory):
        points=[]
        motor_points=[]
        pressure_range=[None,None]
        stride,index=1,0
        for row in read_rows(directory):
            t=finite(row.get('pi_monotonic_s'))
            if t is None:
                continue
            p=finite(row.get('pressure_mbar'))
            if p is not None:
                pressure_range[0]=p if pressure_range[0] is None else min(p,pressure_range[0])
                pressure_range[1]=p if pressure_range[1] is None else max(p,pressure_range[1])
            if index%stride==0:
                depth=finite(row.get('depth_m')) if row.get('valid')=='1' else None
                target=finite(row.get('host_target_m'))
                points.append([t,depth,target])
                motor_points.append([t,[finite(row.get(c)) for c in CHANNEL_ORDER],
                                     [finite(row.get('cmd_'+c)) for c in CHANNEL_ORDER]])
                if len(points)>=3000:
                    points=points[::2]
                    motor_points=motor_points[::2]
                    stride*=2
            index+=1
        files=[key for key,(name,_) in RUN_FILES.items() if (directory/name).is_file()]
        camera=read_json(directory / 'camera.json') or {}
        config=read_json(directory / 'configuration.json') or {}
        if 'first_frame_monotonic' in camera and 'start_monotonic' in config:
            camera['runner_start_in_video_s']=config['start_monotonic']-camera['first_frame_monotonic']
        return {'camera':camera, 'video':(directory / 'camera.mp4').is_file(),
                'summary':read_summary(directory),'points':points,'motor_points':motor_points,
                'sample_count':index,'pressure_range':pressure_range,'files':files}


class Handler(BaseHTTPRequestHandler):
    def send(self, body, media, status=HTTPStatus.OK, filename=None):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(status)
        self.send_header('Content-Type', media)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        if filename:
            self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def video(self, directory):
        with (directory / 'camera.mp4').open('rb') as clip:
            size = clip.seek(0, 2)
            start, end = 0, size-1
            requested = self.headers.get('Range')
            if requested:
                match = re.fullmatch(r'bytes=(\d*)-(\d*)', requested)
                if match and any(match.groups()):
                    left, right = match.groups()
                    start = int(left) if left else max(0, size-int(right))
                    end = min(end, int(right)) if left and right else end
                else:
                    start = size
                if start > end:
                    self.send_response(416)
                    self.send_header('Content-Range', f'bytes */{size}')
                    self.end_headers()
                    return
            self.send_response(206 if requested else 200)
            self.send_header('Content-Type', 'video/mp4')
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('Content-Length', str(end-start+1))
            if requested:
                self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
            self.end_headers()
            clip.seek(start)
            remaining = end-start+1
            while remaining:
                chunk = clip.read(min(65536, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def json(self, value, status=HTTPStatus.OK):
        self.send(json.dumps(value), 'application/json; charset=utf-8', status)

    def allowed_host(self):
        return self.headers.get('Host') in {f'127.0.0.1:{self.server.server_port}',
                                            f'localhost:{self.server.server_port}'}

    def do_GET(self):
        if not self.allowed_host():
            self.json({'error': 'Open the panel through its local SSH tunnel.'}, HTTPStatus.FORBIDDEN)
            return
        url = urlsplit(self.path)
        panel = self.server.panel
        if url.path in FILES:
            path, media = FILES[url.path]
            self.send(Path(__file__).with_name(path).read_bytes(), media + '; charset=utf-8')
            return
        if url.path == '/api/status':
            with panel.lock:
                status = panel.status()
            self.json(status)
            return
        if url.path in ('/api/result', '/csv','/run-file','/camera.mp4','/preview.jpg'):
            try:
                directory = panel.result_directory(parse_qs(url.query).get('run', [''])[0])
                if url.path=='/camera.mp4':
                    self.video(directory)
                elif url.path=='/preview.jpg':
                    self.send((directory/'preview.jpg').read_bytes(), 'image/jpeg')
                elif url.path == '/csv':
                    self.send((directory / 'samples.csv').read_bytes(), 'text/csv; charset=utf-8',
                              filename=directory.name + '.csv')
                elif url.path=='/run-file':
                    key=parse_qs(url.query).get('file',[''])[0]
                    if key not in RUN_FILES:
                        raise ValueError('Unknown result file.')
                    name,media=RUN_FILES[key]
                    self.send((directory/name).read_bytes(),media+'; charset=utf-8',
                              filename=directory.name+'-'+name)
                else:
                    self.json(panel.result(directory))
            except (BrokenPipeError, ConnectionResetError):
                pass
            except (OSError, ValueError) as err:
                self.json({'error': str(err)}, HTTPStatus.NOT_FOUND)
            return
        self.json({'error': 'Page not found.'}, HTTPStatus.NOT_FOUND)

    def do_POST(self):
        origin = self.headers.get('Origin')
        if not self.allowed_host() or origin != 'http://' + self.headers.get('Host', ''):
            self.json({'error': 'Open the panel through its local SSH tunnel.'}, HTTPStatus.FORBIDDEN)
            return
        url = urlsplit(self.path)
        if url.path not in ('/api/connect', '/api/start', '/api/stop', '/api/sensors/zero'):
            self.json({'error': 'Action not found.'}, HTTPStatus.NOT_FOUND)
            return
        options = parse_qs(url.query)
        test = options.get('test',['hold'])[0]
        needs_confirmation = url.path=='/api/sensors/zero' or (url.path=='/api/start' and test not in ('sensors','camera'))
        if needs_confirmation and self.headers.get('X-Air-Zero') != 'confirmed':
            self.json({'error': 'Confirm the selected test setup before starting.'}, HTTPStatus.BAD_REQUEST)
            return
        panel = self.server.panel
        try:
            with panel.lock:
                if url.path == '/api/stop':
                    if panel.active() and panel.job['run']:
                        panel.job['process'].terminate()
                elif url.path=='/api/sensors/zero':
                    if not (panel.active() and panel.job['test']=='sensors'):
                        raise ValueError('Start Live Sensors before zeroing the Bar30.')
                    request=panel.results/panel.job['name']/'zero.request'
                    request.touch()
                else:
                    run = url.path == '/api/start'
                    panel.launch(run, test=test if run else 'hold',
                                 motor=options.get('motor',['all'])[0], sign=options.get('sign',['1'])[0],
                                 options=options_for(test,options) if run else [])
                response = panel.status()
            self.json(response)
        except (OSError, ValueError) as err:
            self.json({'error': str(err)}, HTTPStatus.CONFLICT)

    def log_message(self, fmt, *args):
        if args and ' /api/status ' in args[0]:
            return
        super().log_message(fmt, *args)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8770)
    parser.add_argument('--base', type=Path, default=Path.home() / 'water-test')
    parser.add_argument('--serial', type=Path, default=Path('/dev/ttyUSB0'))
    args = parser.parse_args()
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    server.panel = Panel(args.base, args.serial)
    server.serve_forever()


if __name__ == '__main__':
    main()
