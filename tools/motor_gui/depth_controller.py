"""Acknowledged, bounded heave-test GUI controller; never sends SET or PING."""
import math
import re
import time
from collections import deque
from controller import Controller, MOTORS

HEADER = 'timestamp_ms,pressure_mbar,temperature_c,depth_m,valid,mode,target_m,vl,vr'

class DepthController(Controller):
    def __init__(self, serial_factory=None):
        self.telemetry = None
        self.ranges = {}
        self.range_rows = deque(maxlen=36000)
        self.range_capable = False
        self.samples = deque(maxlen=1800)
        self.csv_rows = deque(maxlen=36000)
        self.zeroed = False
        self.zeroing = False
        self.command_pending = None
        self.run_until = 0
        super().__init__(serial_factory)

    def connect(self, port):
        # Base class supports injected serial for tests and Mac/Pi USB devices.
        self.samples.clear(); self.csv_rows.clear(); self.telemetry = None
        self.zeroed = self.zeroing = False
        self.ranges.clear(); self.range_rows.clear(); self.range_capable=False
        super().connect(port)

    def _sync(self):
        self.phase = 'syncing'; self.limit = .40
        self.capable = False
        self.deadline = time.monotonic() + 8
        self._write('STOP'); self._write('STATUS')

    def snapshot(self):
        result = super().snapshot()
        with self.lock:
            result.update(profile='depth', telemetry=self.telemetry, samples=list(self.samples),
                          zeroed=self.zeroed, zeroing=self.zeroing,
                          range_capable=self.range_capable,
                          ranges={name:dict(row,age_ms=int((time.monotonic()-row['received_at'])*1000),
                                           valid=row['valid'] and time.monotonic()-row['received_at']<1.5)
                                  for name,row in self.ranges.items()})
        return result

    @staticmethod
    def number(data, key, lo, hi, integer=False):
        value = data.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not lo <= value <= hi or (integer and int(value) != value):
            raise ValueError(f'{key} must be between {lo} and {hi}.')
        return int(value) if integer else value

    def depth_action(self, data):
        with self.lock:
            if self.phase != 'ready' or not self.capable:
                raise ValueError('Connect to heave_test firmware and wait for Ready.')
            action = data.get('action')
            if action == 'init':
                self.zeroed = self.zeroing = False
                self.phase = 'initializing'; self.deadline = time.monotonic()+3
                self._write('INIT'); return
            if action == 'zero':
                if data.get('air_confirmed') is not True:
                    raise ValueError('Confirm the sensing face is in air.')
                self.zeroed = False; self.zeroing = True
                self.phase = 'zeroing'; self.deadline = time.monotonic()+6
                self._write('ZERO'); return
            if data.get('setup_confirmed') is not True:
                raise ValueError('Confirm the wet test fixture and downward thrust direction.')
            if time.monotonic()-self.last_browser > 2:
                raise ValueError('Control page heartbeat missing.')
            if not self.zeroed or not self.telemetry or time.monotonic()-self.last_sample > .35 or not self.telemetry['valid']:
                raise ValueError('Fresh, zeroed depth readings are required.')
            duration = self.number(data, 'duration', 100, 3000 if action=='pulse' else 30000, True)
            if action == 'pulse':
                effort = self.number(data, 'effort', -min(.4, self.limit), min(.4, self.limit))
                command = f'PULSE {effort:.4f} {duration}'
            elif action == 'trigger':
                direction = data.get('direction')
                if direction not in ('ABOVE', 'BELOW'): raise ValueError('Invalid crossing direction.')
                threshold = self.number(data, 'depth', 0, .6)
                effort = self.number(data, 'effort', -min(.4, self.limit), min(.4, self.limit))
                pulse = self.number(data, 'pulse_duration', 100, 3000, True)
                command = f'TRIGGER {direction} {threshold:.4f} {effort:.4f} {pulse} {duration}'
            elif action == 'hold':
                depth = self.number(data, 'depth', .05, .55)
                kp = self.number(data, 'kp', 0, 10); ki = self.number(data, 'ki', 0, 10)
                command = f'HOLD {depth:.4f} {kp:.4f} {ki:.4f} {duration}'
            else: raise ValueError('Unknown depth test.')
            self.command_pending = command
            self.run_until = time.monotonic()+duration/1000+2
            self.phase = 'arming'; self.deadline = time.monotonic()+1.5
            self._write('ARM')

    def stop(self, cancel_show=True):
        with self.lock:
            self.command_pending = None
            super().stop(cancel_show)

    def _line(self, line):
        if line == HEADER:
            self.capable = True
        if line.startswith('# RANGE_CAP '):
            self.range_capable=True
        if line.startswith('# RANGE,'):
            fields=line[2:].split(',')
            if len(fields)==6 and fields[2] in ('FRONT','SIDE','REAR'):
                try:
                    timestamp=int(fields[1]);mm=int(fields[3]);valid=int(fields[4])
                    if timestamp<0 or mm<0 or valid not in (0,1): return
                    if valid and not 20<=mm<=3000: return
                    self.range_capable=True
                    self.ranges[fields[2]]=dict(timestamp_ms=timestamp,distance_mm=mm,
                                               valid=bool(valid),status=fields[5],received_at=time.monotonic())
                    self.range_rows.append(','.join(fields[1:]))
                except ValueError:
                    pass
            return
        if line.startswith('#'):
            self.log('← '+line)
        if line.startswith('# HEAVE:'):
            self.command_pending = None
            self.zeroed = self.zeroing = False
            self.telemetry = None
            self.ranges.clear(); self.range_capable=False
            self.capable = True
            self._sync(); self.capable = True
        elif line.startswith('# ERROR'):
            self.zeroing = False
            self._fault(line)
        elif line == '# SENSOR READY; ZERO in air':
            if self.phase == 'initializing':
                self.phase = 'ready'
        elif line == '# ZERO COMPLETE':
            self.zeroed = True; self.zeroing = False
            self.phase = 'ready'
        elif line == '# ARMED' and self.phase == 'arming' and self.command_pending:
            self._write(self.command_pending); self.command_pending = None
            self.phase = 'starting'; self.deadline = time.monotonic()+1.5
        elif line == '# TEST START' and self.phase == 'starting':
            self.phase = 'running'
        elif line.startswith('# STOP '):
            if self.phase not in ('arming', 'zeroing', 'initializing'):
                self.command_pending = None
            if any(x in line for x in ('sensor failure', 'stale sensor', 'outside fixture', 'invalid command', 'line overflow')):
                self.zeroing = False
                self._fault(line)
            elif self.phase not in ('zeroing', 'initializing', 'arming'):
                # Confirm stopped/disarmed with STATUS; do not infer it from request delivery.
                self.phase = 'stopping'; self.deadline = time.monotonic()+2
                self._write('STATUS')
        else:
            status = re.fullmatch(r'# armed=(\d) mode=(\d) valid=(\d) zeroed=(\d) depth=(\S+) limit=(\S+) max_depth=(\S+)', line)
            if status:
                self.capable = True; self.limit = float(status[6]); self.zeroed = status[4]=='1'
                if self.phase in ('syncing','stopping') and status[1]=='0' and status[2]=='0':
                    self.phase = 'ready'; self.error = ''
            elif not line.startswith('#') and line != HEADER:
                try:
                    fields = line.split(',')
                    if len(fields)!=9: return
                    values = [float(v) for v in fields]
                    if not all(math.isfinite(values[i]) for i in (0,4,5,6,7,8)): return
                    row = dict(zip(('timestamp_ms','pressure_mbar','temperature_c','depth_m','valid','mode','target_m','vl','vr'),
                                   [v if math.isfinite(v) else None for v in values]))
                    self.telemetry = row; self.last_sample = time.monotonic()
                    self.samples.append(row); self.csv_rows.append(line)
                except ValueError:
                    return

    def _tick(self, now):
        if self.phase in ('arming','starting','running'):
            if now-self.last_browser > 2:
                self._fault('Control page lost; STOP requested.'); return
            if now-getattr(self, 'last_sample', 0) > .5:
                self._fault('Depth stream lost; STOP requested.'); return
            if self.phase=='running' and now > self.run_until:
                self._fault('Run deadline exceeded; STOP requested.'); return
        if self.phase not in ('ready','running','fault','disconnected') and now > self.deadline:
            self._fault('No timely firmware acknowledgement; reconnect to retry.')
