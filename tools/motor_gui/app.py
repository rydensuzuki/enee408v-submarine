#!/usr/bin/env python3
"""Local-only USB motor GUI. Opening the page does not connect or command hardware."""
import json
import secrets
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from controller import Controller

ROOT = Path(__file__).parent


def main():
    import argparse
    import serial.tools.list_ports
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    controller = Controller()
    token = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, body, content_type='application/json'):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def valid_host(self):
            return self.headers.get('Host') == authority

        def do_GET(self):
            if not self.valid_host():
                return self.reply(403, {'error': 'Invalid host'})
            path = urlsplit(self.path).path
            if path == '/':
                return self.reply(200, (ROOT/'index.html').read_bytes(), 'text/html; charset=utf-8')
            if path in ('/style.css', '/ui.js'):
                return self.reply(200, (ROOT/path[1:]).read_bytes(), 'text/css' if path.endswith('css') else 'text/javascript')
            if path == '/api/state':
                return self.reply(200, controller.snapshot())
            if path == '/api/config':
                return self.reply(200, {'token': token})
            if path == '/api/ports':
                return self.reply(200, [{'port': p.device, 'label': p.description} for p in serial.tools.list_ports.comports() if p.device.startswith('/dev/cu.')])
            self.reply(404, {'error': 'Not found'})

        def do_POST(self):
            if not self.valid_host() or self.headers.get('Origin') != origin or self.headers.get('X-Bench-Token') != token:
                return self.reply(403, {'error': 'Request must come from this local app.'})
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 2048:
                    raise ValueError('Invalid request size')
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict):
                    raise ValueError('Invalid request')
                if self.path == '/api/connect':
                    allowed = {p.device for p in serial.tools.list_ports.comports()}
                    if data.get('port') not in allowed:
                        raise ValueError('Selected serial port is unavailable. Refresh ports.')
                    controller.connect(data['port'])
                elif self.path == '/api/heartbeat':
                    controller.heartbeat()
                elif self.path == '/api/show':
                    controller.start_show(data.get('motors'), data.get('effort'))
                elif self.path == '/api/individual':
                    controller.individual(data.get('motor'), data.get('effort'))
                elif self.path == '/api/set':
                    controller.set_outputs(data.get('values'))
                elif self.path == '/api/axis':
                    controller.axis(data.get('axis'), data.get('effort'))
                elif self.path == '/api/run':
                    controller.run(data.get('motor'), data.get('effort'), data.get('duration'))
                elif self.path == '/api/stop':
                    controller.stop()
                elif self.path == '/api/disconnect':
                    controller.disconnect()
                else:
                    return self.reply(404, {'error': 'Not found'})
                self.reply(200, controller.snapshot())
            except Exception as exc:
                self.reply(400, {'error': str(exc)})

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    authority = f'127.0.0.1:{server.server_port}'
    origin = 'http://' + authority
    print('Motor controls: ' + origin, flush=True)
    print('Close Serial Monitor before Connect. Ctrl+C quits and requests STOP.', flush=True)
    if not args.no_browser:
        webbrowser.open(origin)
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        controller.close()
        server.server_close()


if __name__ == '__main__':
    main()
