"""Pi 4 hardware-UART SEN0598 acquisition. Does not control or communicate with motors."""
import csv
import io
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

NAMES = ('FRONT', 'SIDE', 'REAR')
# DT peripheral addresses, not assumed ttyAMA numbering. UART3/4/5 on BCM2711.
NODES = dict(zip(NAMES, ('serial@7e201600', 'serial@7e201800', 'serial@7e201a00')))
FIELDS = ('utc_time', 'timestamp_ms', 'sensor', 'distance_mm', 'valid', 'status')


def discover_ports(sys_tty=Path('/sys/class/tty')):
    found = {}
    for entry in sys_tty.glob('ttyAMA*'):
        node = entry / 'device/of_node'
        if not node.exists():
            continue
        target = node.resolve().name
        for name, expected in NODES.items():
            if target == expected:
                found[name] = '/dev/' + entry.name
    missing = set(NAMES) - set(found)
    if missing:
        raise ValueError('Missing Pi 4 UART overlays for ' + ', '.join(sorted(missing)) +
                         '. Enable uart3/uart4/uart5, reboot, then run tools/pi_ranges.py --list.')
    return found


def require_pi4(model_path=Path('/proc/device-tree/model')):
    model = model_path.read_text().rstrip('\0') if model_path.exists() else ''
    if not model.startswith('Raspberry Pi 4 Model B'):
        raise ValueError('This pinout requires Raspberry Pi 4 Model B; detected: ' + (model or 'not a Raspberry Pi'))


class Parser:
    def __init__(self):
        self.window = bytearray()
        self.bad_checksum = False

    def feed(self, chunk):
        for byte in chunk:
            self.window.append(byte)
            if len(self.window) > 4:
                del self.window[0]
            if len(self.window) == 4 and self.window[0] == 0xff:
                if sum(self.window[:3]) & 0xff == self.window[3]:
                    return (self.window[1] << 8) | self.window[2]
                self.bad_checksum = True
        return None


class RangeService:
    def __init__(self, ports, serial_factory=None, on_result=None):
        if set(ports) != set(NAMES) or len(set(ports.values())) != 3:
            raise ValueError('Assign three distinct UART devices to FRONT, SIDE and REAR.')
        self.ports = dict(ports)
        self.factory = serial_factory
        self.on_result = on_result
        self.lock = threading.RLock()
        self.shutdown = threading.Event()
        self.devices = {}
        self.retry_at = {}
        self.errors = {}
        self.readings = {}
        self.rows = deque(maxlen=36000)
        self.origin = time.monotonic()
        self.thread = None

    def start(self):
        if self.thread:
            raise ValueError('Range reader already started.')
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def _record(self, name, mm, status):
        now = time.monotonic()
        row = dict(utc_time=datetime.now(timezone.utc).isoformat(),
                   timestamp_ms=int((now-self.origin)*1000), sensor=name,
                   distance_mm=mm, valid=status == 'OK', status=status)
        with self.lock:
            self.readings[name] = dict(row, received_at=now)
            self.rows.append(row)
        if self.on_result:
            self.on_result(dict(row))

    def poll_once(self, name):
        if name not in NAMES:
            raise ValueError('Unknown range sensor.')
        device = self.devices.get(name)
        if device is None:
            if time.monotonic() < self.retry_at.get(name, 0):
                self._record(name, None, 'OPEN_ERROR')
                return
            try:
                if self.factory is None:
                    import serial
                    self.factory = serial.Serial
                device = self.factory(self.ports[name], 115200, bytesize=8, parity='N', stopbits=1,
                                      timeout=0, write_timeout=.05, exclusive=True,
                                      rtscts=False, dsrdtr=False, xonxoff=False)
                self.devices[name] = device
            except Exception as exc:
                with self.lock:
                    self.errors[name] = str(exc)
                self.retry_at[name] = time.monotonic()+5
                self._record(name, None, 'OPEN_ERROR')
                return
        try:
            device.reset_input_buffer()
            if device.write(b'\x55') != 1:
                raise OSError('Short UART command write')
            parser = Parser()
            deadline = time.monotonic()+.1
            while not self.shutdown.is_set() and time.monotonic() < deadline:
                chunk = device.read(64)  # timeout=0; bounded work, no blocking readline.
                if chunk:
                    mm = parser.feed(chunk)
                    if mm is not None:
                        status = 'NO_ECHO' if mm == 0 else 'OK' if 20 <= mm <= 3000 else 'OUT_OF_RANGE'
                        with self.lock:
                            self.errors.pop(name, None)
                        self._record(name, mm, status)
                        return
                self.shutdown.wait(.002)
            if not self.shutdown.is_set():
                self._record(name, None, 'CHECKSUM' if parser.bad_checksum else 'TIMEOUT')
        except Exception as exc:
            with self.lock:
                self.errors[name] = str(exc)
            try:
                device.close()
            except Exception:
                pass
            self.devices.pop(name, None)
            self.retry_at[name] = time.monotonic()+5
            self._record(name, None, 'IO_ERROR')

    def _loop(self):
        try:
            if self.shutdown.wait(.6):
                return
            index = 0
            while not self.shutdown.is_set():
                started = time.monotonic()
                self.poll_once(NAMES[index])
                index = (index+1) % len(NAMES)
                # One command at a time, >=200 ms between slots in normal operation.
                self.shutdown.wait(max(0, .2-(time.monotonic()-started)))
        except Exception as exc:
            with self.lock:
                self.errors['reader'] = str(exc)
        finally:
            for device in self.devices.values():
                try:
                    device.close()
                except Exception:
                    pass
            self.devices.clear()

    def snapshot(self):
        now = time.monotonic()
        with self.lock:
            rows = {}
            for name, row in self.readings.items():
                age = int((now-row['received_at'])*1000)
                rows[name] = {k:v for k,v in row.items() if k != 'received_at'}
                rows[name].update(age_ms=age, valid=row['valid'] and age < 1500)
            return dict(ranges=rows, range_errors=dict(self.errors), range_capable=True,
                        range_source='pi', range_running=bool(self.thread and self.thread.is_alive()))

    def csv_text(self):
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        with self.lock:
            writer.writerows(list(self.rows))
        return stream.getvalue()

    def close(self):
        self.shutdown.set()
        if self.thread:
            self.thread.join(timeout=2)
        else:
            for device in self.devices.values():
                device.close()
            self.devices.clear()
