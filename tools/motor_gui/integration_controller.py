"""Combined Bar30/LSM9DS1 checkout and bounded depth hold over one USB link."""
import json
import math
import sys
import time
from collections import deque
from pathlib import Path
from depth_controller import DepthController
from controller import MOTORS
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'imu_gui'))
from orientation import Orientation


class IntegrationController(DepthController):
    def __init__(self, serial_factory=None):
        self.integration_capable = False
        self.imu = None
        self.imu_received = 0
        self.imu_rows = deque(maxlen=72000)
        self.raw_lines = deque(maxlen=180000)
        self.orientation = Orientation()
        super().__init__(serial_factory)

    def connect(self, port):
        self.integration_capable = False
        self.imu = None
        self.imu_received = 0
        self.imu_rows.clear(); self.raw_lines.clear()
        self.orientation = Orientation()
        super().connect(port)

    def snapshot(self):
        result = super().snapshot()
        with self.lock:
            result.update(profile='integration', integration_capable=self.integration_capable,
                          imu=self.imu, imu_age_ms=(time.monotonic()-self.imu_received)*1000 if self.imu else None,
                          depth_age_ms=(time.monotonic()-getattr(self,'last_sample',0))*1000 if self.telemetry else None)
        return result

    def depth_action(self, data):
        with self.lock:
            if not self.integration_capable:
                raise ValueError('Upload integration_test firmware first; older images cannot combine sensors and motors.')
            action = data.get('action')
            if action == 'gyro_bias':
                if self.phase != 'ready': raise ValueError('Stop motors before gyro calibration.')
                self.orientation.calibrate(); return
            if action == 'yaw_zero':
                self.orientation.zero_yaw(); return
            if action not in ('init', 'zero'):
                if not self.imu or time.monotonic()-self.imu_received > .25:
                    raise ValueError('Fresh IMU readings are required.')
            if action == 'motor':
                motor = data.get('motor')
                if motor not in MOTORS: raise ValueError('Choose a motor.')
                # Use the existing validated pulse/ARM acknowledgement path.
                super().depth_action(dict(data, action='pulse'))
                self.command_pending = f'MOTOR {motor} {data["effort"]:.4f} {int(data["duration"])}'
            else:
                super().depth_action(data)

    def _line(self, line):
        self.raw_lines.append(line)
        if line == '# CAP INTEGRATION1 lease_ms=1000':
            self.integration_capable = True
            return
        if line.startswith('# HEAVE:'):
            self.imu = None; self.imu_received = 0; self.orientation = Orientation()
        if line.startswith('# OUTPUTS '):
            try:
                values = [float(x) for x in line.split()[2:]]
                if len(values)==5 and all(math.isfinite(v) and abs(v)<=.401 for v in values):
                    self.actual = dict(zip(MOTORS, values))
            except ValueError: pass
            return
        if line.startswith('{'):
            try:
                row = json.loads(line)
                if 'error' in row:
                    self.imu = None
                    self.log('IMU: '+str(row['error']))
                    if self.phase in ('arming','starting','running'): self._fault('IMU connection lost')
                    return
                for key in ('acceleration','gyro','magnetic'):
                    if len(row[key])!=3 or not all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) for v in row[key]): return
                if not math.isfinite(row['device_ms']) or not math.isfinite(row['temperature']): return
                self.imu_received = time.monotonic()
                row['orientation'] = self.orientation.update(row['acceleration'],row['gyro'],row['device_ms']/1000)
                self.imu = row
                self.imu_rows.append(json.dumps(row, allow_nan=False))
            except (ValueError, TypeError, KeyError): pass
            return
        super()._line(line)

    def _tick(self, now):
        if self.device and self.integration_capable and now-self.last_browser <= 1 and now-self.last_ping >= .2:
            self._write('PING'); self.last_ping=now
        if self.phase in ('arming','starting','running') and now-self.imu_received > .3:
            self._fault('IMU telemetry stale; STOP requested.'); return
        super()._tick(now)
