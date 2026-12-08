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

RUN_NAME = re.compile(r'(?:run|check)-\d{8}T\d{6}Z')
AIR_ZERO = 'AIR ZERO COMPLETE'
FILES = {'/': ('index.html', 'text/html'), '/panel.js': ('panel.js', 'text/javascript'),
         '/panel.css': ('panel.css', 'text/css')}


def read_summary(directory):
    try:
        return json.loads((directory / 'summary.json').read_text())
    except (OSError, ValueError):
        return None


def read_rows(directory):
    try:
        with (directory / 'samples.csv').open(newline='') as source:
            return [row for row in csv.DictReader(source) if row.get('vr') is not None]
    except FileNotFoundError:
        return []


class Panel:
    def __init__(self, base, serial_port):
        self.base = base
        self.results = base / 'results'
        self.results.mkdir(parents=True, exist_ok=True)
        self.port = serial_port
        self.lock = threading.Lock()
        self.job = None
        self.connected = False

    def active(self):
        return self.job is not None and self.job['process'].poll() is None

    def serial_busy(self):
        with (self.results / '.water-test-serial.lock').open('a') as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
        return False

    def launch(self, run):
        if self.active() or self.serial_busy():
            raise ValueError('A check or test is already using the ESP32.')
        if not self.port.exists():
            self.connected = False
            raise ValueError('The ESP32 USB device is missing. Plug it in, then click Connect.')
        if run and not self.connected:
            raise ValueError('Click Connect and wait for the sensor check first.')
        name = ('run-' if run else 'check-') + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        runner = self.base / 'current' / 'water_test.py'
        cmd = [sys.executable, str(runner), '--port', str(self.port), '--output', str(self.results / name)]
        if run:
            cmd += ['--run', '--confirm-zero-in-air']
        with (self.results / (name + '.console.log')).open('x') as log:
            process = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                       start_new_session=True, close_fds=True)
        self.job = {'name': name, 'run': run, 'process': process, 'started': time.monotonic()}
        if not run:
            self.connected = False

    def status(self):
        live = self.active()
        job = self.job
        result = {'connected': self.connected, 'active': live, 'run': None,
                  'phase': 'idle', 'seconds': None, 'summary': None}
        if job:
            name = job['name']
            directory = self.results / name
            summary = read_summary(directory)
            result.update(run=name, summary=summary)
            if not live and summary is None:
                console = (self.results / (name + '.console.log')).read_text(errors='replace').splitlines()
                result['summary'] = {'status': 'aborted', 'error': console[-1] if console else 'Runner exited before recording data.'}
            if not job['run'] and not live and not job.get('check_read'):
                self.connected = bool(summary and summary.get('status') == 'completed')
                job['check_read'] = True
            if live:
                rows = read_rows(directory)
                phase = rows[-1]['phase'] if rows else 'startup'
                result['phase'] = phase if job['run'] else 'checking'
                if job['run']:
                    try:
                        for line in (directory / 'events.jsonl').read_text().splitlines():
                            event = json.loads(line)
                            if event['event'].startswith(AIR_ZERO):
                                result['seconds'] = max(0, math.ceil(job['started'] + event['t'] + 35 - time.monotonic()))
                                break
                    except (FileNotFoundError, ValueError):
                        pass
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
        points = []
        for row in read_rows(directory):
            try:
                t, d = float(row['pi_monotonic_s']), float(row['depth_m'])
                target = float(row['host_target_m']) if row['host_target_m'] else None
            except (KeyError, ValueError):
                continue
            if row['valid'] == '1' and math.isfinite(t) and math.isfinite(d):
                points.append([t, d, target if target is not None and math.isfinite(target) else None])
        return {'summary': read_summary(directory), 'points': points}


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
        if url.path in ('/api/result', '/csv'):
            try:
                directory = panel.result_directory(parse_qs(url.query).get('run', [''])[0])
                if url.path == '/csv':
                    self.send((directory / 'samples.csv').read_bytes(), 'text/csv; charset=utf-8',
                              filename=directory.name + '.csv')
                else:
                    self.json(panel.result(directory))
            except (OSError, ValueError) as err:
                self.json({'error': str(err)}, HTTPStatus.NOT_FOUND)
            return
        self.json({'error': 'Page not found.'}, HTTPStatus.NOT_FOUND)

    def do_POST(self):
        origin = self.headers.get('Origin')
        if not self.allowed_host() or origin != 'http://' + self.headers.get('Host', ''):
            self.json({'error': 'Open the panel through its local SSH tunnel.'}, HTTPStatus.FORBIDDEN)
            return
        if self.path not in ('/api/connect', '/api/start', '/api/stop'):
            self.json({'error': 'Action not found.'}, HTTPStatus.NOT_FOUND)
            return
        if self.path == '/api/start' and self.headers.get('X-Air-Zero') != 'confirmed':
            self.json({'error': 'Confirm that the sensor is dry and the sub is level.'}, HTTPStatus.BAD_REQUEST)
            return
        panel = self.server.panel
        try:
            with panel.lock:
                if self.path == '/api/stop':
                    if panel.active() and panel.job['run']:
                        panel.job['process'].terminate()
                else:
                    panel.launch(run=self.path == '/api/start')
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
