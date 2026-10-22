#!/usr/bin/env python3
"""Local-only USB motor GUI. Opening the page does not connect or command hardware."""
import json
import secrets
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from controller import Controller
from depth_controller import DepthController, HEADER

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT.parent))
from range_sensors import RangeService, discover_ports, require_pi4


def main():
    import argparse
    import serial.tools.list_ports
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--pi-ranges', action='store_true', help='Read three SEN0598 sensors on Pi 4 UART3/4/5')
    parser.add_argument('--depth', action='store_true', help='Open the Depth & Heave screen')
    parser.add_argument('--port', type=int, default=0, help='Local HTTP port (default: choose automatically)')
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error('--port must be between 0 and 65535')
    range_service = None
    if args.pi_ranges:
        try:
            require_pi4()
            range_service = RangeService(discover_ports())
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
    controller = Controller()
    token = secrets.token_urlsafe(32)

    def current_state():
        state = controller.snapshot()
        if range_service:
            state.update(range_service.snapshot())
        else:
            state.update(range_source='disabled', range_capable=False, ranges={}, range_errors={}, range_running=False)
        return state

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
            if path == '/depth':
                return self.reply(200, (ROOT/'depth.html').read_bytes(), 'text/html; charset=utf-8')
            if path == '/api/range.csv':
                if not range_service:
                    return self.reply(400, {'error': 'Start the Pi GUI with --pi-ranges first'})
                return self.reply(200, range_service.csv_text().encode(), 'text/csv')
            if path == '/api/depth.csv':
                if not isinstance(controller, DepthController):
                    return self.reply(400, {'error': 'Connect in depth mode first'})
                with controller.lock:
                    data = HEADER+'\n'+'\n'.join(controller.csv_rows)+'\n'
                return self.reply(200, data.encode(), 'text/csv')
            if path in ('/style.css', '/ui.js', '/depth.js'):
                return self.reply(200, (ROOT/path[1:]).read_bytes(), 'text/css' if path.endswith('css') else 'text/javascript')
            if path == '/api/state':
                return self.reply(200, current_state())
            if path == '/api/config':
                return self.reply(200, {'token': token})
            if path == '/api/ports':
                return self.reply(200, [{'port': p.device, 'label': p.description} for p in serial.tools.list_ports.comports() if p.device.startswith(('/dev/cu.', '/dev/ttyUSB', '/dev/ttyACM'))])
            self.reply(404, {'error': 'Not found'})

        def do_POST(self):
            nonlocal controller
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
                    if controller.device:
                        raise ValueError('Disconnect before changing mode or port.')
                    requested = data.get('profile', 'motor')
                    if requested not in ('motor', 'depth'):
                        raise ValueError('Unknown firmware profile.')
                    cls = DepthController if requested == 'depth' else Controller
                    if type(controller) is not cls:
                        controller.close()
                        controller = cls()
                    controller.connect(data['port'])
                elif isinstance(controller, DepthController) and self.path not in ('/api/depth', '/api/heartbeat', '/api/stop', '/api/disconnect'):
                    raise ValueError('Motor controls are unavailable in depth-test mode.')
                elif self.path == '/api/depth':
                    if not isinstance(controller, DepthController):
                        raise ValueError('Connect in depth-test mode first.')
                    controller.depth_action(data)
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
                self.reply(200, current_state())
            except Exception as exc:
                self.reply(400, {'error': str(exc)})

    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    if range_service:
        range_service.start()
    authority = f'127.0.0.1:{server.server_port}'
    origin = 'http://' + authority
    print('Submarine controls: ' + origin + ('/depth' if args.depth else ''), flush=True)
    print('Close Serial Monitor before Connect. Ctrl+C quits and requests STOP.', flush=True)
    if not args.no_browser:
        webbrowser.open(origin + ('/depth' if args.depth else ''))
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        controller.close()
        if range_service:
            range_service.close()
        server.server_close()


if __name__ == '__main__':
    main()
