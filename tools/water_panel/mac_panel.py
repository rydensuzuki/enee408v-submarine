#!/usr/bin/env python3
"""Serve the panel on the Mac and reconnect its loopback tunnel on demand."""
import argparse
from http.client import HTTPConnection, HTTPException
from http.server import ThreadingHTTPServer
from pathlib import Path
import os
import subprocess
import threading
import time
from urllib.parse import parse_qs, urlsplit

from server import FILES, RUN_NAME, Handler

REMOTE_HOST = '127.0.0.1:8770'
REMOTE_BOOT = """
if ! curl -fsS --max-time 2 http://127.0.0.1:8770/api/status >/dev/null 2>&1; then
    panel="$HOME/water-test/panel"
    nohup python3 "$panel/server.py" >"$panel/server.log" 2>&1 </dev/null &
fi
exec cat >/dev/null
"""


class Tunnel:
    def __init__(self, port, pi):
        self.port = port
        self.pi = pi
        self.child = None
        self.lock = threading.Lock()

    def forward(self, method, path, confirmed=False):
        link = HTTPConnection('127.0.0.1', self.port, timeout=2)
        headers = {'Host': REMOTE_HOST}
        if method == 'POST':
            headers['Origin'] = 'http://' + REMOTE_HOST
            if confirmed:
                headers['X-Air-Zero'] = 'confirmed'
        try:
            link.request(method, path, headers=headers)
            response = link.getresponse()
            return response.status, response.getheader('Content-Type', 'application/json'), response.read()
        finally:
            link.close()

    def healthy(self):
        try:
            return self.forward('GET', '/api/status')[0] == 200
        except (OSError, HTTPException):
            return False

    def close(self):
        if self.child is None:
            return
        if self.child.poll() is None:
            self.child.terminate()
            try:
                self.child.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.child.kill()
                self.child.wait()
        self.child.stdin.close()
        self.child = None

    def reconnect(self):
        with self.lock:
            if self.healthy():
                return
            self.close()
            command = ['/usr/bin/ssh', '-T', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5',
                       '-o', 'ExitOnForwardFailure=yes', '-o', 'ServerAliveInterval=5',
                       '-o', 'ServerAliveCountMax=2', '-L',
                       f'127.0.0.1:{self.port}:{REMOTE_HOST}', '--', self.pi, REMOTE_BOOT]
            self.child = subprocess.Popen(command, stdin=subprocess.PIPE,
                                          stdout=subprocess.DEVNULL, start_new_session=True)
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline and self.child.poll() is None:
                if self.healthy():
                    return
                time.sleep(.25)
            self.close()
            raise ConnectionError('Pi unreachable. Bring it above water, check the hotspot, then click Reconnect Pi again.')


class MacHandler(Handler):
    def do_GET(self):
        if not self.allowed_host():
            self.json({'error': 'Open the local water-test panel.'}, 403)
            return
        path = urlsplit(self.path).path
        if path in FILES:
            name, content_type = FILES[path]
            self.send(Path(__file__).with_name(name).read_bytes(), content_type + '; charset=utf-8')
        elif path in ('/api/status', '/api/result', '/csv'):
            self.proxy()
        else:
            self.json({'error': 'Page not found.'}, 404)

    def do_POST(self):
        if not self.allowed_host() or self.headers.get('Origin') != 'http://' + self.headers.get('Host', ''):
            self.json({'error': 'Open the local water-test panel.'}, 403)
            return
        if self.path == '/local/reconnect':
            try:
                self.server.tunnel.reconnect()
                self.json({'connected': True})
            except (OSError, HTTPException) as error:
                self.json({'error': str(error)}, 503)
        elif self.path in ('/api/connect', '/api/start', '/api/stop'):
            self.proxy()
        else:
            self.json({'error': 'Action not found.'}, 404)

    def proxy(self):
        try:
            status, content_type, body = self.server.tunnel.forward(
                self.command, self.path, self.headers.get('X-Air-Zero') == 'confirmed')
        except (OSError, HTTPException):
            self.json({'error': 'Connection to the Pi lost. Click Reconnect Pi when the sub is back above water.'}, 503)
            return
        run = urlsplit(self.path)
        filename = None
        if status == 200 and run.path == '/csv':
            name = parse_qs(run.query).get('run', [''])[0]
            if RUN_NAME.fullmatch(name):
                filename = name + '.csv'
        self.send(body, content_type, status, filename)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8770)
    parser.add_argument('--tunnel-port', type=int, default=18770)
    parser.add_argument('--pi', default=os.environ.get('WATER_TEST_PI'),
                        help='SSH destination (can also be set in WATER_TEST_PI)')
    args = parser.parse_args()
    if not args.pi:
        parser.error('Set WATER_TEST_PI or provide --pi with your SSH destination')
    tunnel = Tunnel(args.tunnel_port, args.pi)
    with ThreadingHTTPServer(('127.0.0.1', args.port), MacHandler) as server:
        server.tunnel = tunnel
        try:
            server.serve_forever()
        finally:
            tunnel.close()


if __name__ == '__main__':
    main()
