#!/usr/bin/env python3
"""Serve the panel on the Mac and reconnect its loopback tunnel on demand."""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import ipaddress
import re
import shutil
import tarfile
import uuid
from http.client import HTTPConnection, HTTPException
from http.server import ThreadingHTTPServer
from pathlib import Path
import os
import subprocess
import threading
import time
import tempfile
from urllib.parse import parse_qs, urlsplit

from server import FILES, RUN_FILES, RUN_NAME, Handler

PROJECT = Path(__file__).resolve().parents[2]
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
        self.known_host = pi.rsplit('@',1)[-1] if pi else ''
        self.child = None
        self.stderr = None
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
        if self.stderr:
            self.stderr.close()
            self.stderr = None

    def ssh_identity(self, destination):
        host=destination.rsplit('@',1)[-1].split('%',1)[0]
        try:
            ipaddress.ip_address(host)
        except ValueError:
            return []
        if self.known_host and self.known_host!=host:
            return ['-o',f'HostKeyAlias={self.known_host}','-o','StrictHostKeyChecking=yes']
        return []

    def reconnect(self, destination=None, force=False):
        with self.lock:
            if destination is not None and destination!=self.pi:
                self.pi=destination
                force=True
            if not force and self.healthy():
                return
            self.close()
            command = ['/usr/bin/ssh', '-T', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5',
                       '-o', 'ExitOnForwardFailure=yes', '-o', 'ServerAliveInterval=5',
                       '-o', 'ServerAliveCountMax=2', '-L',
                       f'127.0.0.1:{self.port}:{REMOTE_HOST}', *self.ssh_identity(self.pi),
                       '--', self.pi, REMOTE_BOOT]
            self.stderr = tempfile.TemporaryFile()
            self.child = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=self.stderr,
                                          stdout=subprocess.DEVNULL, start_new_session=True)
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline and self.child.poll() is None:
                if self.healthy():
                    return
                time.sleep(.25)
            self.stderr.seek(0)
            detail=self.stderr.read().decode(errors='replace').strip()
            self.close()
            raise ConnectionError(detail or 'Pi panel unavailable. Check the Pi address and network. Upload Pi code if the panel has not been installed.')


def ssh_destination(value):
    if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*@[A-Za-z0-9][A-Za-z0-9_.:%-]*', value):
        raise ValueError('Enter an SSH destination such as your-user@your-pi-host.')
    return value


class Maintenance:
    def __init__(self, tunnel, project=PROJECT):
        self.tunnel = tunnel
        self.project = project
        self.lock = threading.Lock()
        self.state = {'busy':False,'message':'','error':None}

    def report(self, message):
        with self.lock:
            self.state.update(message=message)

    def snapshot(self):
        with self.lock:
            return self.state.copy()

    @staticmethod
    def command(args, data=None, timeout=90):
        result=subprocess.run(args,input=data,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout)
        output=result.stdout.decode(errors='replace').strip()
        if result.returncode:
            raise RuntimeError(output[-2400:] or f'Command failed with status {result.returncode}.')
        return output

    def run_remote(self, destination, command, data=None, timeout=90):
        return self.command(['/usr/bin/ssh','-T','-o','BatchMode=yes','-o','ConnectTimeout=6',
                             *self.tunnel.ssh_identity(destination),'--',destination,command], data, timeout)

    def build(self):
        local=Path.home()/'.platformio/penv/bin/pio'
        pio=os.environ.get('WATER_TEST_PIO') or shutil.which('pio') or (str(local) if local.is_file() else None)
        if not pio:
            raise RuntimeError('PlatformIO is needed on the Mac to build ESP32 firmware.')
        self.report('Building the ESP32 firmware…')
        self.command([pio,'run','-d',str(self.project/'firmware'),'-e','water_class_suite'],timeout=180)
        return self.project/'firmware/.pio/build/water_class_suite/firmware.bin'

    def archive(self, image):
        paths=['water_test.py','camera_record.py','test_suite_settings.py','water_test_settings.json']
        panel=['server.py','index.html','panel.js','panel.css']
        stream=io.BytesIO()
        with tarfile.open(fileobj=stream,mode='w:gz') as package:
            for name in paths:
                package.add(self.project/'tools'/name,arcname=name,recursive=False)
            for name in panel:
                package.add(self.project/'tools/water_panel'/name,arcname='panel/'+name,recursive=False)
            if image:
                data=image.read_bytes()
                package.add(image,arcname='firmware.bin',recursive=False)
                checksum=(hashlib.sha256(data).hexdigest()+'  firmware.bin\n').encode()
                info=tarfile.TarInfo('firmware.sha256')
                info.size=len(checksum)
                package.addfile(info,io.BytesIO(checksum))
        return stream.getvalue()

    def start(self, operation, destination, isolated, settings=False):
        with self.lock:
            if self.state['busy']:
                raise ValueError('Wait for the current connection or upload action to finish.')
            if operation in ('firmware','reset-esp') and not isolated:
                raise ValueError('Confirm motor-driver power is physically disconnected.')
            self.state={'busy':True,'message':'Contacting the Pi…','error':None}
        threading.Thread(target=self.worker,args=(operation,destination,settings),daemon=True).start()

    def worker(self, operation, destination, settings):
        try:
            script=(self.project/'tools/maintain_sub_console_on_pi.sh').read_bytes()
            if operation in ('restart','reset-esp'):
                self.run_remote(destination,'bash -s -- '+operation+' isolated',script)
            else:
                image=self.build() if operation=='firmware' else None
                stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
                release='console-'+stamp+'-'+uuid.uuid4().hex[:8]
                self.report('Copying test code to the Pi…')
                remote='"$HOME/water-test/releases/'+release+'"'
                self.run_remote(destination,f'mkdir -p {remote} && tar -xzf - -C {remote}',self.archive(image))
                self.report('Flashing the ESP32…' if image else 'Activating the Pi code…')
                command='bash -s -- upload '+release+(' flash isolated' if image else ' code isolated')+(' settings' if settings else '')
                self.run_remote(destination,command,script)
            self.report('Reconnecting to the Pi panel…')
            self.tunnel.reconnect(destination,force=True)
            labels={'restart':'Pi panel restarted.', 'reset-esp':'ESP32 reset. Motor power remains isolated.',
                    'firmware':'Firmware installed and verified by the uploader.',
                    'upload':'Pi test code uploaded. Motor settings updated.' if settings else 'Pi test code uploaded.'}
            with self.lock:
                self.state={'busy':False,'message':labels[operation],'error':None}
        except (OSError,RuntimeError,ValueError,subprocess.SubprocessError,HTTPException) as error:
            with self.lock:
                self.state={'busy':False,'message':'','error':str(error)}


class MacHandler(Handler):
    def do_GET(self):
        if not self.allowed_host():
            self.json({'error': 'Open the local water-test panel.'}, 403)
            return
        path = urlsplit(self.path).path
        if path in FILES:
            name, content_type = FILES[path]
            self.send(Path(__file__).with_name(name).read_bytes(), content_type + '; charset=utf-8')
        elif path == '/local/status':
            self.json({'pi':self.server.tunnel.pi,**self.server.maintenance.snapshot()})
        elif path=='/camera.mp4':
            self.proxy_video()
        elif path in ('/api/status', '/api/result', '/csv','/run-file','/preview.jpg'):
            self.proxy()
        else:
            self.json({'error': 'Page not found.'}, 404)

    def do_POST(self):
        if not self.allowed_host() or self.headers.get('Origin') != 'http://' + self.headers.get('Host', ''):
            self.json({'error': 'Open the local water-test panel.'}, 403)
            return
        url=urlsplit(self.path)
        options=parse_qs(url.query)
        try:
            if url.path == '/local/reconnect':
                if self.server.maintenance.snapshot()['busy']:
                    raise ValueError('Wait for the current upload or reset.')
                destination=ssh_destination(options.get('pi',[self.server.tunnel.pi])[0])
                self.server.tunnel.reconnect(destination, force=options.get('force')==['1'])
                self.json({'connected': True})
            elif url.path in ('/local/upload','/local/firmware','/local/restart','/local/reset-esp'):
                destination=ssh_destination(options.get('pi',[self.server.tunnel.pi])[0])
                isolated=self.headers.get('X-Motor-Power')=='isolated'
                self.server.maintenance.start(url.path.rsplit('/',1)[1],destination,isolated,options.get('settings')==['1'])
                self.json({'accepted':True},202)
            elif url.path in ('/api/connect', '/api/start', '/api/stop', '/api/sensors/zero'):
                if self.server.maintenance.snapshot()['busy'] and url.path!='/api/stop':
                    raise ValueError('Wait for the current upload or reset.')
                self.proxy()
            else:
                self.json({'error': 'Action not found.'}, 404)
        except ValueError as error:
            self.json({'error': str(error)},409)
        except (OSError, HTTPException) as error:
            self.json({'error': str(error)},503)

    def proxy_video(self):
        link = HTTPConnection('127.0.0.1', self.server.tunnel.port, timeout=12)
        headers = {'Host':REMOTE_HOST}
        if self.headers.get('Range'):
            headers['Range'] = self.headers['Range']
        try:
            link.request('GET', self.path, headers=headers)
            response = link.getresponse()
        except (OSError, HTTPException):
            link.close()
            self.json({'error':'Reconnect to the Pi to play this recording.'}, 503)
            return
        try:
            self.send_response(response.status)
            for name in ('Content-Type','Content-Length','Content-Range','Accept-Ranges'):
                if response.getheader(name):
                    self.send_header(name, response.getheader(name))
            self.end_headers()
            shutil.copyfileobj(response, self.wfile, length=65536)
        except (OSError, HTTPException):
            self.close_connection = True
        finally:
            link.close()

    def proxy(self):
        try:
            status, content_type, body = self.server.tunnel.forward(
                self.command, self.path, self.headers.get('X-Air-Zero') == 'confirmed')
        except (OSError, HTTPException):
            path=urlsplit(self.path).path
            message='Connection to the Pi lost. Reconnect when the sub is above water.'
            if self.command=='POST' and path=='/api/start':
                message='Start could not be confirmed. The test may be running on the Pi. Reconnect and check run status before another Start.'
            elif self.command=='POST' and path=='/api/stop':
                message='Stop could not be confirmed. Treat the motors as active until disarm is verified.'
            self.json({'error':message}, 503)
            return
        run = urlsplit(self.path)
        filename = None
        if status == 200 and run.path in ('/csv','/run-file'):
            query=parse_qs(run.query)
            name=query.get('run',[''])[0]
            key=query.get('file',[''])[0]
            if RUN_NAME.fullmatch(name):
                if run.path=='/csv':
                    filename=name+'.csv'
                elif key in RUN_FILES:
                    filename=name+'-'+RUN_FILES[key][0]
        self.send(body, content_type, status, filename)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8770)
    parser.add_argument('--tunnel-port', type=int, default=18770)
    parser.add_argument('--pi', default=os.environ.get('WATER_TEST_PI'),
                        help='SSH destination (can also be set in WATER_TEST_PI)')
    args = parser.parse_args()
    tunnel = Tunnel(args.tunnel_port, args.pi or '')
    with ThreadingHTTPServer(('127.0.0.1', args.port), MacHandler) as server:
        server.tunnel = tunnel
        server.maintenance = Maintenance(tunnel)
        try:
            server.serve_forever()
        finally:
            tunnel.close()


if __name__ == '__main__':
    main()
