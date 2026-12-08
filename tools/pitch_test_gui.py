#!/usr/bin/env python3
"""Local Pi GUI for the SEN0140 proportional pitch experiment."""
import json, secrets, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import serial

PORT = 8766
ORIGIN = f'http://127.0.0.1:{PORT}'
TOKEN = secrets.token_urlsafe(32)
lock = threading.RLock()
device = None
state = {'connected': False, 'reason': 'Connecting'}
last_rx = 0.0
browser_seen = 0.0
last_ping = 0.0
log = None

def send(command):
    with lock:
        if device is None:
            raise RuntimeError('ESP32 not connected')
        device.write((command+'\n').encode())

def worker():
    global device, state, last_rx, last_ping
    try:
        device = serial.Serial('/dev/ttyUSB0', 115200, timeout=.05, write_timeout=.2, exclusive=True)
        # Opening USB can reset the board. No automatic start or calibration.
        time.sleep(2)
        send('STOP')
        buf = b''
        while True:
            buf += device.read(1024)
            while b'\n' in buf:
                raw, buf = buf.split(b'\n', 1)
                try:
                    row = json.loads(raw)
                    if row.get('protocol') != 'PITCH_P1':
                        continue
                    with lock:
                        now = time.monotonic()
                        if last_rx and row['device_ms'] < state.get('device_ms', 0):
                            send('STOP')
                        last_rx = now
                        state = dict(row, connected=True)
                        log.write(json.dumps(dict(received_utc=time.time(), **row))+'\n')
                        log.flush()
                except (ValueError, UnicodeDecodeError):
                    continue
            if len(buf) > 16384:
                buf = b''
            with lock:
                now = time.monotonic()
                if state.get('running'):
                    if now-browser_seen > .8 or now-last_rx > .4:
                        send('STOP')
                    elif now-last_ping > .2:
                        send('PING'); last_ping = now
    except Exception as exc:
        with lock:
            state = dict(connected=False, running=False, reason=str(exc))
        try:
            send('STOP')
        except Exception:
            pass

HTML = '''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>IMU pitch proportional test</title>
<style>body{font:18px system-ui;max-width:850px;margin:36px auto;padding:20px;background:#101923;color:#edf5ff}button{font:inherit;padding:14px;margin:8px 8px 8px 0;border:0;border-radius:8px}#stop{background:#d83d3d;color:white;font-weight:bold}#pitch,#output{font-size:42px}section{background:#1c2a39;padding:20px;margin:18px 0;border-radius:12px}small{color:#bac9d8}button:disabled{opacity:.4}</style>
<h1>IMU → vertical motors</h1><p>Positive nose-up tilt increases VL and VR together. 1% PWM per degree; maximum 30%. At or below zero: 0%.</p>
<button id="stop">STOP ALL</button><strong id="status">Connecting…</strong><section><div>Pitch from saved zero: <span id="pitch">—</span></div><div>Target: <span id="output">0%</span> · VL <span id="vl">0%</span> · VR <span id="vr">0%</span></div><p id="reason"></p></section>
<section><h2>1. Calibrate while stopped</h2><p>Hold the vehicle still at its starting attitude. Capture zero takes one second. Then tilt the nose up by 5–60°, hold still, and capture the nose-up direction. Return to zero and verify positive pitch when lifting the nose. Calibration does not actuate motors.</p><button id="zero">Capture zero</button><button id="ref">Capture nose-up direction</button></section>
<section><h2>2. Run the test</h2><p>Use the normal verified power arrangement. If changing power restarts the Pi or ESP32, reconnect and repeat calibration. Return within 3° of zero before Start. Keep the vehicle supported and the power disconnect accessible.</p><label><input type="checkbox" id="confirm"> Direction checked, vehicle secured, and ready for motor actuation</label><br><button id="start">Start 60-second test</button><p>No automatic restart. Closing this page, lost heartbeat, missing IMU data, or excessive tilt stops the test. Spacebar stops.</p></section><small>Quasi-static tilt from the SEN0140 accelerometer; movement/acceleration affects the estimate. PWM values are commanded outputs, not measured thrust. This is a tilt-to-output experiment, not pitch stabilization.</small>
<script src="/ui.js"></script>'''

JS = '''let token='',s={},pending=false,busy=false;const $=id=>document.getElementById(id);const pct=x=>(100*(x||0)).toFixed(1)+'%';
function render(){const fresh=s.connected;$('status').textContent=!fresh?'Disconnected':s.running?'RUNNING':s.capturing?'Capturing…':'Stopped';$('reason').textContent=s.reason||'';$('pitch').textContent=fresh?Number(s.pitch||0).toFixed(1)+'°':'—';$('output').textContent=pct(s.target);$('vl').textContent=pct(s.vl);$('vr').textContent=pct(s.vr);$('zero').disabled=!fresh||s.running||!!s.capturing||busy;$('ref').disabled=!fresh||!s.zeroed||s.running||!!s.capturing||busy;$('start').disabled=!fresh||!s.referenced||s.running||!!s.capturing||Math.abs(s.pitch)>=3||!$('confirm').checked||busy;}
async function req(path,data={}){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Pitch-Token':token},body:JSON.stringify(data),signal:AbortSignal.timeout(1500)});if(!r.ok)throw Error((await r.json()).error);}
async function command(cmd){busy=true;render();try{await req('/command',{command:cmd});}catch(e){$('reason').textContent=e.message;}finally{busy=false;render();}}
$('zero').onclick=()=>command('ZERO');$('ref').onclick=()=>command('REF');$('start').onclick=()=>command('START');$('stop').onclick=()=>command('STOP');$('confirm').onchange=()=>{if(!$('confirm').checked)command('STOP');render();};document.addEventListener('keydown',e=>{if(e.code==='Space'&&e.target.tagName!=='INPUT'){e.preventDefault();command('STOP');}});
window.addEventListener('pagehide',()=>fetch('/command',{method:'POST',headers:{'Content-Type':'application/json','X-Pitch-Token':token},body:JSON.stringify({command:'STOP'}),keepalive:true}).catch(()=>{}));
async function poll(){if(pending)return;pending=true;try{const r=await fetch('/state',{signal:AbortSignal.timeout(1500)});s=await r.json();if(!token){token=(await(await fetch('/config')).json()).token;}await req('/heartbeat');render();}catch(e){token='';s={connected:false,reason:'Connection lost; stop requested. '+e.message};$('confirm').checked=false;render();}finally{pending=false;}}poll();setInterval(poll,200);'''

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, body, mime='application/json'):
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'unsafe-inline'; script-src 'self'; frame-ancestors 'none'")
        self.end_headers(); self.wfile.write(data)

    def do_GET(self):
        if self.headers.get('Host') != f'127.0.0.1:{PORT}':
            return self.reply(403, {'error': 'Invalid host'})
        if self.path == '/':
            return self.reply(200, HTML, 'text/html; charset=utf-8')
        if self.path == '/ui.js':
            return self.reply(200, JS, 'application/javascript')
        if self.path == '/config':
            return self.reply(200, dict(token=TOKEN))
        if self.path == '/state':
            with lock:
                row = dict(state)
                row['connected'] = bool(last_rx and time.monotonic()-last_rx < .5)
            return self.reply(200, row)
        self.reply(404, {})

    def do_POST(self):
        global browser_seen
        if (self.headers.get('Host') != f'127.0.0.1:{PORT}' or
            self.headers.get('Origin') != ORIGIN or self.headers.get('X-Pitch-Token') != TOKEN):
            return self.reply(403, {'error': 'Refresh this page to reconnect'})
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size < 256:
                raise ValueError('Invalid request size')
            data = json.loads(self.rfile.read(size))
            with lock:
                if self.path == '/heartbeat':
                    browser_seen = time.monotonic()
                elif self.path == '/command':
                    cmd = data.get('command')
                    if cmd not in ('ZERO', 'REF', 'START', 'STOP'):
                        raise ValueError('Unknown command')
                    if cmd != 'STOP' and (time.monotonic()-last_rx > .4 or not state.get('connected')):
                        raise ValueError('Sensor data unavailable')
                    if cmd == 'START' and time.monotonic()-browser_seen > .5:
                        raise ValueError('Page heartbeat missing')
                    send(cmd)
                else:
                    raise ValueError('Unknown endpoint')
            self.reply(200, {})
        except Exception as exc:
            self.reply(400, {'error': str(exc)})

if __name__ == '__main__':
    folder = Path.home()/'submarine-test-runs'
    folder.mkdir(exist_ok=True)
    log = (folder/time.strftime('pitch-%Y%m%d-%H%M%S.jsonl')).open('a')
    server = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    threading.Thread(target=worker, daemon=True).start()
    print(ORIGIN, flush=True)
    try:
        server.serve_forever()
    finally:
        try: send('STOP')
        except Exception: pass
        server.server_close()
