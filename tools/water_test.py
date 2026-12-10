#!/usr/bin/env python3
"""One-shot Bar30 depth experiment. Defaults to passive check; --run requires explicit air-zero confirmation."""
from contextlib import ExitStack
import argparse
import csv
from collections import deque
import fcntl
import json
import math
import os
import re
import signal
from pathlib import Path
import statistics
import time
from time import time as wall_time

from test_suite_settings import MAX_BENCH_EFFORT, MAX_EFFORT, MAX_WET_EFFORT, MOTORS, TESTS, load_settings

FIELDS = ['pi_monotonic_s','phase','requested_effort','host_target_m','hover_bias','filtered_velocity_m_s','esp_ms','pressure_mbar','temperature_c','depth_m','valid','mode','target_m','vl','vr','hl','hr','lat',
          'cmd_hl','cmd_hr','cmd_vl','cmd_vr','cmd_lat','observed_velocity_m_s','output_source',
          'vehicle_mass_g','ballast_g']
SETTLE_SECONDS, SETTLE_WINDOWS = 6, 3
HOLD_BASELINE_SECONDS = 2
TARGET_DEPTH, HOLD_SECONDS, HOLD_DEADBAND = .20, 30, .02
HOLD_ASCENT_SECONDS, ASCENT_LIMIT_SECONDS = 10, 5
IMMERSION_TIMEOUT_SECONDS, RELEASE_CLEARANCE_SECONDS = 35, 10
IMMERSION_TRIGGER_M, MIN_ARM_DEPTH_M = .04, .03
DEPTH_HOLD_TESTS = ('hold', 'continuous', 'hold_ascent')
# Positive effort on the installed vertical motors raises the sub.
HOLD_DIRECTION = -1
TEST_EFFORT = .15

class Abort(RuntimeError):
    pass

class Surfaced(Abort):
    pass

def firmware_effort_limit(capabilities, mode, fallback, maximum):
    value=re.search(rf'\b{mode}_limit=(\S+)',capabilities)
    if value is None:
        return fallback
    try:
        limit=float(value.group(1))
    except ValueError:
        raise Abort(f'Invalid firmware {mode} motor ceiling') from None
    if not 0 < limit <= maximum:
        raise Abort(f'Invalid firmware {mode} motor ceiling')
    return limit

def clamp(x, a, b):
    return max(a, min(b, x))

def slope(rows):
    if len(rows)<3:
        raise Abort('Not enough samples to estimate motion')
    ts=[r['t'] for r in rows]; ds=[r['depth'] for r in rows]
    mt=statistics.mean(ts); md=statistics.mean(ds)
    den=sum((t-mt)**2 for t in ts)
    if den<.01: raise Abort('Motion sample window too short')
    return sum((t-mt)*(d-md) for t,d in zip(ts,ds))/den

def identify(plus, minus, noise):
    # Displacements after subtracting immediately preceding motors-off drift.
    threshold=max(.015, 4*noise)
    if abs(plus)<threshold or abs(minus)<threshold or plus*minus>=0:
        return None
    return 1 if plus>0 else -1

class Experiment:
    def __init__(self, port, out, run=False, test="hold", settings=None, motor="all", sign=1, overrides=None, metadata=None, before_serial=None):
        import serial
        out.mkdir(parents=True, exist_ok=False)
        self.lock=(out.parent/'.water-test-serial.lock').open('a')
        try: fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise Abort('Another water-test process owns the serial device')
        if before_serial:
            before_serial(out)
        self.test = test if run else 'check'
        self.settings = settings
        overrides = overrides or {}
        self.bench_ms = overrides.get('pulse_ms', 900)
        self.bench_limit_ms = overrides.get('bench_limit_ms', 3000)
        self.bench_limit_power = overrides.get('bench_limit_power', round(100*MAX_BENCH_EFFORT))
        self.firmware_bench_max_ms = 900
        self.firmware_bench_max_effort = MAX_EFFORT
        self.firmware_wet_max_effort = MAX_EFFORT
        self.bench_effort = overrides.get('power', settings['bench_effort'] if settings else .25)
        self.motor = motor
        self.sign = sign
        self.suite = False
        self.live = False
        self.max_runtime = 240 if settings else 145
        self.snapshot = None
        self.snapshot_id = 0
        self.motor_signs = settings['motor_direction'] if settings else dict.fromkeys(MOTORS,1)
        self.metadata = metadata or {}
        self.commands = dict.fromkeys(MOTORS,0.0)
        self.depth_history = deque(maxlen=7)
        self.peaks = {}
        self.target_depth = overrides.get('depth_cm',settings['target_cm'] if settings else 100*TARGET_DEPTH)/100
        self.hold_seconds = overrides.get('duration_s',settings['hold_seconds'] if settings else HOLD_SECONDS)
        if self.test == 'hold_ascent':
            self.hold_seconds = HOLD_ASCENT_SECONDS
        self.deadband = settings['deadband_cm']/100 if settings else HOLD_DEADBAND
        default_direction = settings['direction_effort'] if settings else TEST_EFFORT
        self.direction_effort = overrides.get('power',default_direction) if self.test=='direction' else default_direction
        self.hold_effort = overrides.get('power',settings['hold_effort'] if settings else TEST_EFFORT)
        self.out=out; self.run=run; self.phase='startup'; self.request=0; self.target=None; self.bias=0; self.velocity=0
        self.raw=(out/'serial.log').open('x', buffering=1)
        self.events=(out/'events.jsonl').open('x',buffering=1)
        self.csvfile=(out/'samples.csv').open('x',newline='',buffering=1)
        self.writer=csv.writer(self.csvfile); self.writer.writerow(FIELDS)
        self.ser=serial.Serial(port=None,baudrate=115200,timeout=.03,write_timeout=.15,exclusive=True)
        # Keep the CP210x reset and boot-control lines deasserted when opening.
        self.ser.port=port
        self.ser.dtr=False
        self.ser.rts=False
        self.ser.open()
        self.start=time.monotonic(); self.last_rx=self.start; self.last_ping=0; self.last_status=0
        camera_clock = {'start_monotonic': time.clock_gettime(time.CLOCK_MONOTONIC)} if before_serial else {}
        self.last=None; self.cap=False; self.zeroed=False; self.armed=False; self.active=False
        self.serial_fragment=b''
        self.discard_frame=False
        self.esp_ms=None; self.summary={'status':'started','run':run,'test':self.test,'motor_direction':self.motor_signs,
                                        'configuration':self.metadata,'run_settings':{
                                            'target_cm':100*self.target_depth,'hold_seconds':self.hold_seconds,
                                            'bench_effort':self.bench_effort,'bench_pulse_ms':self.bench_ms,
                                            'bench_limit_ms':self.bench_limit_ms,'bench_limit_power_pct':self.bench_limit_power,
                                            'direction_effort':self.direction_effort,'hold_effort':self.hold_effort}}
        if self.test == 'hold_ascent':
            self.summary['run_settings']['ascent_limit_s'] = ASCENT_LIMIT_SECONDS
        with (out/'configuration.json').open('x') as f:
            json.dump({'configuration':self.metadata,'test':self.test,'motor_direction':self.motor_signs,
                       'settings':self.summary['run_settings'], **camera_clock},f,indent=2)
            f.flush()
            os.fsync(f.fileno())
    def event(self, what, **kw):
        self.events.write(json.dumps({'t':time.monotonic()-self.start,'event':what,**kw})+'\n')
        print(what,kw,flush=True)
    def send(self, cmd):
        self.ser.write((cmd+'\n').encode()); self.event('command',command=cmd)
        if cmd=='STOP':
            self.request=0
            self.commands=dict.fromkeys(MOTORS,0.0)

    def append_sample(self, values, output, source, velocity=None):
        for channel,pwm in output.items():
            self.peaks[channel]=max(self.peaks.get(channel,0),abs(pwm))
        self.writer.writerow([
            f'{time.monotonic()-self.start:.4f}',self.phase,self.request,self.target,self.bias,self.velocity,
            *values,*[output.get(channel,'') for channel in ('VL','VR','HL','HR','LAT')],
            *[self.commands[channel] for channel in MOTORS],
            '' if velocity is None else f'{velocity:.5f}',source,
            self.metadata.get('vehicle_mass_g',''),self.metadata.get('ballast_g','')
        ])
    def tick(self):
        now=time.monotonic()
        if not self.live and now-self.start>self.max_runtime: raise Abort('Overall runtime exceeded')
        if now-self.last_ping>.15:
            self.ser.write(b'PING\n'); self.last_ping=now
        if now-self.last_status>.5:
            self.ser.write(b'STATUS\n'); self.last_status=now
        b=self.ser.readline(256)
        if not b: return None
        if self.discard_frame:
            self.discard_frame=not b.endswith(b'\n')
            return None
        self.serial_fragment+=b
        if len(self.serial_fragment)>256:
            if self.active:
                raise Abort('Oversized serial frame')
            self.serial_fragment=b''
            self.discard_frame=not b.endswith(b'\n')
            return None
        if not b.endswith(b'\n'):
            return None
        line=self.serial_fragment.decode('utf8',errors='replace').strip()
        self.serial_fragment=b''
        self.raw.write(f'{now-self.start:.4f} {line}\n')
        capability=re.match(r'# CAP WATER4 pressure_only=1 lease_ms=750 limit=(0\.50|1\.00)(?= |$)',line)
        if capability:
            self.cap=True
            self.suite = self.suite or 'suite=1' in line
            fallback=float(capability.group(1))
            limit=re.search(r'bench_max_ms=(\d+)',line)
            if limit:
                self.firmware_bench_max_ms=min(3000,int(limit.group(1)))
            self.firmware_wet_max_effort=firmware_effort_limit(line,'wet',fallback,MAX_WET_EFFORT)
            self.firmware_bench_max_effort=firmware_effort_limit(line,'bench',fallback,MAX_BENCH_EFFORT)
        snap=re.fullmatch(r'@(\d+) ([012])'+r' (-?\d{1,3})'*5,line)
        if snap and int(snap.group(1))==self.snapshot_id:
            self.snapshot=(int(snap.group(2)),dict(zip(MOTORS,(int(v)/100 for v in snap.groups()[2:]))))
        if line=='# ZERO COMPLETE': self.zeroed=True
        if line=='# ARMED': self.armed=True
        if line.startswith('# STOP'):
            self.armed=False
            if self.active:
                if line.startswith('# STOP surfaced'):
                    raise Surfaced('Bar30 detected surfacing; all outputs stopped')
                raise Abort('Firmware stopped: '+line)
            if self.test=='hold_ascent' and self.phase in ('air_zero','await_immersion','release_clearance','settle','arming'):
                raise Abort('Firmware stopped before the hold: '+line)
        if self.active and line.startswith('# ERROR'): raise Abort(line)
        if line.startswith('#') or not line: return None
        f=line.split(',')
        if len(f) not in (9,12): return None
        try:
            ms,p,temp,d,valid,mode,target,vl,vr,*dry_outputs=map(float,f)
        except ValueError: return None
        if not all(math.isfinite(v) and abs(v)<=self.firmware_bench_max_effort+.001 for v in dry_outputs):
            raise Abort('Invalid horizontal motor telemetry')
        output={'VL':vl,'VR':vr}
        output.update(zip(('HL','HR','LAT'),dry_outputs))
        if (not all(math.isfinite(v) for v in (ms,p,temp,valid,mode,target,vl,vr)) or
            not (ms>=0 and ms.is_integer() and 700<=p<=2000 and 0<=temp<=50 and valid in (0,1)) or
            (valid and not math.isfinite(d))):
            if self.active: raise Abort('Invalid pressure telemetry')
            return None
        if self.esp_ms is not None and ms<self.esp_ms: raise Abort('ESP32 restarted; no automatic rearm')
        if ms==self.esp_ms: return None
        self.esp_ms=ms
        self.last_rx=time.monotonic()
        row={'t':ms/1000,'depth':d,'pressure':p,'temperature':temp,'valid':bool(valid),'mode':mode,'vl':vl,'vr':vr}
        self.last=row
        observed_speed=None
        if valid:
            self.depth_history.append(row)
            if len(self.depth_history)>=4 and self.depth_history[-1]['t']-self.depth_history[0]['t']>=.25:
                observed_speed=slope(self.depth_history)
        else:
            self.depth_history.clear()
        self.append_sample(f[:7],output,'pressure_frame',observed_speed)
        if self.suite and self.test in DEPTH_HOLD_TESTS:
            if (self.active or (self.phase=='arming' and self.armed)) and mode!=1:
                raise Abort('ESP32 left wet mode during the hold sequence')
            if self.phase in ('passive_check','air_zero','launch_delay','await_immersion','release_clearance','settle'):
                if mode!=0 or vl or vr:
                    raise Abort('ESP32 must be idle with zero motor output before arming')
            if self.active and max(abs(vl),abs(vr))>self.hold_effort+.001:
                raise Abort('Reported output exceeds the selected hold power')
        if self.active and valid!=1: raise Abort('Invalid Bar30 depth data')
        if self.active and max(abs(vl),abs(vr))>self.firmware_wet_max_effort+.001:
            raise Abort('Output exceeds the firmware wet motor ceiling')
        if self.run and self.test!='bench' and any(abs(v)>.005 for v in dry_outputs):
            raise Abort('Unexpected horizontal motor output during a wet or sensor-only test')
        return row
    def drive(self, effort):
        self.request=effort
        if self.suite:
            left=effort*self.motor_signs['VL']
            right=effort*self.motor_signs['VR']
            self.ser.write(f'DRIVE {left:.4f} {right:.4f}\n'.encode())
        else:
            left=right=effort
            self.ser.write(f'DRIVE {effort:.4f}\n'.encode())
        self.commands.update(VL=left,VR=right)
    def wait(self, seconds, drive=None, after_zero=False):
        end=time.monotonic()+seconds; rows=[]; last_drive=0
        while time.monotonic()<end:
            now=time.monotonic()
            if self.active and now-self.last_rx>.4: raise Abort('Telemetry stale')
            if drive is not None and now-last_drive>=.1:
                self.drive(drive); last_drive=now
            row=self.tick()
            if row and (not after_zero or self.zeroed): rows.append(row)
        return rows
    def settle(self):
        self.phase='settle'
        holding=self.test in DEPTH_HOLD_TESTS
        seconds,minimum_samples=(HOLD_BASELINE_SECONDS,12) if holding else (SETTLE_SECONDS,35)
        for attempt in range(1, SETTLE_WINDOWS + 1):
            rows=self.wait(seconds)
            if len(rows)<minimum_samples or time.monotonic()-self.last_rx>.3:
                raise Abort('Lost live Bar30 readings before arming')
            if any(row['vl'] or row['vr'] for row in rows):
                raise Abort('Unexpected motor output during settle')
            if not all(row['valid'] for row in rows):
                raise Abort('Invalid Bar30 reading during settle')
            if self.test == 'hold_ascent' and any(row['depth']<MIN_ARM_DEPTH_M for row in rows):
                raise Abort('Sub came too close to the surface during settling')
            depths=[row['depth'] for row in rows]
            depth=statistics.median(depths)
            drift=slope(rows)
            center=statistics.mean(row['t'] for row in rows)
            noise=statistics.pstdev(row['depth']-drift*(row['t']-center) for row in rows)
            reason=None
            if noise>.008:
                reason='Sub did not settle: too much depth noise'
            elif not holding and abs(drift)>.015:
                reason='Sub did not settle: too much rise/sink speed'
            self.event('settle_window',attempt=attempt,median_depth_m=depth,last_depth_m=depths[-1],
                       drift_m_s=drift,noise_m=noise,reason=reason)
            if reason is None:
                return depth, drift, noise
        raise Abort(reason)

    def air_zero(self):
        self.phase='air_zero'
        self.zeroed=False
        self.send('ZERO')
        # Buffered telemetry may still refer to the previous pressure zero.
        rows=self.wait(5, after_zero=True)
        air=[row for row in rows if row['valid']]
        if not self.zeroed or len(air)<12: raise Abort('Air zero did not produce valid readings')
        if max(abs(row['depth']) for row in air)>.015:
            raise Abort('Air-zero readings were unstable')
        self.summary['air_zero_mbar']=statistics.median(row['pressure']-row['depth']*(997*9.80665)/100 for row in air)

    def autonomous_launch(self):
        self.phase='await_immersion'
        self.event('AIR ZERO COMPLETE: lower the level sub to the target depth, release it and keep clear',
                   immersion_timeout_s=IMMERSION_TIMEOUT_SECONDS, clearance_seconds=RELEASE_CLEARANCE_SECONDS)
        deadline=time.monotonic()+IMMERSION_TIMEOUT_SECONDS
        consecutive=0
        previous=None
        while time.monotonic()<deadline:
            row=self.tick()
            if row is None:
                continue
            if row['vl'] or row['vr']:
                raise Abort('Unexpected motor output while waiting for immersion')
            if previous is not None and row['t']-previous>.4:
                consecutive=0
            previous=row['t']
            consecutive=consecutive+1 if row['valid'] and row['depth']>=IMMERSION_TRIGGER_M else 0
            if consecutive>=10:
                break
        else:
            raise Abort('No sustained immersion after air zero; start the test again')

        self.phase='release_clearance'
        self.event('immersion_confirmed',depth_m=row['depth'],clearance_seconds=RELEASE_CLEARANCE_SECONDS)
        deadline=time.monotonic()+RELEASE_CLEARANCE_SECONDS
        while time.monotonic()<deadline:
            if time.monotonic()-self.last_rx>.4:
                raise Abort('Lost live Bar30 readings before arming')
            row=self.tick()
            if row is None:
                continue
            if row['vl'] or row['vr']:
                raise Abort('Unexpected motor output during release clearance')
            if not row['valid'] or row['depth']<MIN_ARM_DEPTH_M:
                raise Abort('Sub came too close to the surface or lost valid depth before settling')

    def timed_launch(self):
        self.event('AIR ZERO COMPLETE: lower the level sub, release with about 10 seconds left, and keep clear',
                   launch_seconds=35,release_at_seconds_remaining=10)
        self.phase='launch_delay'
        submerged_run=0
        for row in self.wait(35):
            submerged_run=submerged_run+1 if row['valid'] and row['depth']>=.02 else 0
            if submerged_run>=10:
                return
        raise Abort('No sustained pressure increase during launch; lower the sub before the countdown expires')

    def begin(self):
        self.wait(4)
        if not self.cap: raise Abort('Bar30 firmware not detected')
        if self.settings and not self.suite and self.test not in ('check','sensors'):
            raise Abort('ESP32 firmware does not support motor testing here. Use Build & install ESP32 firmware with motor power disconnected.')
        if self.test=='bench':
            self.bench_test()
            return
        if self.test in DEPTH_HOLD_TESTS:
            wet_effort=self.hold_effort
        elif self.test=='direction':
            wet_effort=self.direction_effort
        elif self.test in ('rise','dive'):
            wet_effort=self.settings['travel_effort']
        else:
            wet_effort=0
        if wet_effort>self.firmware_wet_max_effort:
            raise Abort(f'ESP32 supports up to {self.firmware_wet_max_effort:.0%} wet motor power. '
                        'Select a lower power or install matching ESP32 firmware.')
        self.phase='passive_check'
        rows=self.wait(2)
        if len(rows)<12 or time.monotonic()-self.last_rx>.3:
            raise Abort('Passive check failed: need live Bar30 pressure data')
        if any(row['vl'] or row['vr'] for row in rows):
            raise Abort('Unexpected motor output during passive check')
        pressures=[row['pressure'] for row in rows]
        self.summary.update(passive_samples=len(rows),pressure_median_mbar=statistics.median(pressures),
                            temperature_median_c=statistics.median(row['temperature'] for row in rows),
                            pressure_only=True,max_motor_effort=self.firmware_wet_max_effort)
        if self.test=='sensors':
            self.sensor_live()
            return
        if not self.run:
            return
        self.send('STOP'); self.wait(.2)
        self.air_zero()
        if self.test == 'hold_ascent':
            self.autonomous_launch()
        else:
            self.timed_launch()
        if self.test=='log':
            self.phase='passive_water_log'
            samples=self.wait(30)
            depths=[row['depth'] for row in samples if row['valid']]
            if len(depths)<100:
                raise Abort('Too few valid readings during the motors-off log')
            self.summary.update(log_samples=len(depths), min_depth_m=min(depths), max_depth_m=max(depths))
            return
        if self.test in ('rise','dive'):
            direction=self.saved_direction()
            if direction is None:
                raise Abort('Run the hands-off Direction check first; rise and dive need verified polarity')
        depth,drift,noise=self.settle()
        if self.test in DEPTH_HOLD_TESTS:
            self.target=self.target_depth
            self.summary.update(target_m=self.target,hold_effort=self.hold_effort,
                                positive_command_deepens=HOLD_DIRECTION==1,
                                direction_source='installed_motor_polarity')
        self.summary.update(start_depth_m=depth,noise_m=noise,initial_drift_m_s=drift)
        self.event('baseline',**self.summary)
        self.phase='arming'
        self.armed=False
        self.send('ARM LIVE' if self.test=='continuous' or (self.test=='hold' and self.hold_seconds>90) else 'ARM')
        self.wait(.25)
        if not self.armed: raise Abort('ESP32 refused to arm; the Bar30 must be submerged and reporting valid depth')
        self.active=True
        try:
            if self.test in ('rise','dive'):
                self.travel(direction)
            elif self.test in DEPTH_HOLD_TESTS:
                self.live=self.test=='continuous'
                self.hold_depth(HOLD_DIRECTION, noise)
                if self.test == 'hold_ascent':
                    self.final_ascent(HOLD_DIRECTION)
            else:
                self.verify_direction(noise)
        except Surfaced:
            self.summary.update(end_reason='surfaced',end_phase=self.phase)
            self.event('surfaced',phase=self.phase)
        self.active=False; self.request=0; self.send('STOP')
        self.phase='final_motors_off'; stopped=self.wait(3)
        if self.test == 'hold_ascent':
            mode,outputs=self.read_motor_snapshot()
            if (self.armed or len(stopped)<3 or time.monotonic()-self.last_rx>.3 or
                any(row['mode'] or row['vl'] or row['vr'] for row in stopped[-3:]) or
                mode or any(outputs.values())):
                raise Abort('Could not confirm idle mode and zero output on all five motors')
            self.summary['stop_verified']=True
            if self.summary.get('end_reason')=='surfaced' and self.summary['end_phase']!='final_ascent':
                raise Abort('Surfaced before the final ascent; the 10-second hold did not finish')
    def sensor_live(self):
        """Stream pressure with the motor path closed. The panel may request air-zero."""
        self.send('STOP')
        self.live=True
        self.phase='sensor_live'
        zero_request=self.out/'zero.request'
        while True:
            if zero_request.exists():
                zero_request.unlink()
                self.zeroed=False
                self.send('ZERO')
                self.event('sensor_air_zero_requested')
            rows=self.wait(.2)
            if any(row['vl'] or row['vr'] for row in rows):
                raise Abort('Unexpected motor output during sensor-only readings')
            if time.monotonic()-self.last_rx>1.5:
                raise Abort('Lost live Bar30 telemetry')

    def saved_direction(self):
        for path in sorted(self.out.parent.glob('run-*/summary.json'),reverse=True)[:20]:
            try:
                if wall_time()-path.stat().st_mtime>8*3600:
                    continue
                result=json.loads(path.read_text())
            except (OSError,ValueError):
                continue
            if (result.get('test')=='direction' and result.get('status')=='completed'
                and result.get('motor_direction')==self.motor_signs
                and self.same_configuration(result.get('configuration',{}))
                and type(result.get('positive_command_deepens')) is bool):
                return 1 if result['positive_command_deepens'] else -1
        return None

    def same_configuration(self, other):
        if not isinstance(other,dict):
            return False
        return all(self.metadata.get(k)==other.get(k) for k in ('label','vehicle_mass_g','ballast_g'))

    def bench_sample(self):
        mode, output=self.read_motor_snapshot()
        if any(abs(pwm)>self.firmware_bench_max_effort+.005 for pwm in output.values()):
            raise Abort('Reported output exceeds the firmware bench motor ceiling')
        self.append_sample(['','','','','0',mode,''],output,'motor_snapshot')
        return mode,output

    def read_motor_snapshot(self):
        self.snapshot_id=self.snapshot_id%9999+1
        self.snapshot=None
        self.ser.write(f'SNAP {self.snapshot_id}\n'.encode())
        deadline=time.monotonic()+.35
        while self.snapshot is None and time.monotonic()<deadline:
            self.tick()
        if self.snapshot is None:
            raise Abort('ESP32 motor output status did not arrive')
        return self.snapshot

    def bench_test(self):
        if self.bench_ms>self.firmware_bench_max_ms:
            raise Abort(f'The installed ESP32 firmware allows pulses up to {self.firmware_bench_max_ms} ms. Update it for longer pulses.')
        if self.bench_ms>self.bench_limit_ms or self.bench_effort>self.bench_limit_power/100:
            raise Abort('The requested bench pulse exceeds your manual limit')
        if self.bench_effort>self.firmware_bench_max_effort:
            raise Abort(f'ESP32 supports up to {self.firmware_bench_max_effort:.0%} bench motor power. '
                        'Select a lower power or install matching ESP32 firmware.')
        self.summary['max_motor_effort']=self.firmware_bench_max_effort
        self.phase='bench'
        self.send('STOP')
        self.wait(.25)
        mode, output=self.bench_sample()
        if mode or any(output.values()):
            raise Abort('ESP32 did not report that all motors are stopped')
        results=[]
        for motor in MOTORS if self.motor=='all' else (self.motor,):
            effort=self.sign*self.motor_signs[motor]*self.bench_effort
            self.phase=f'bench_{motor}'
            self.request=effort
            self.commands[motor]=effort
            started=time.monotonic()
            self.send(f'BENCH {motor} {effort:.3f} {self.bench_ms}')
            peak=0.0
            count=0
            while time.monotonic()-started<self.bench_ms/1000+.25:
                mode,output=self.bench_sample()
                count+=1
                if any(abs(value)>.005 for name,value in output.items() if name!=motor):
                    raise Abort(f'Unexpected output on another channel during {motor} pulse')
                if mode==2 and output[motor]*effort>0 and abs(output[motor])>abs(peak):
                    peak=output[motor]
                if not mode and time.monotonic()-started>=self.bench_ms/1000:
                    break
                self.wait(.08)
            if not peak:
                raise Abort(f'{motor} did not report nonzero output in the requested direction')
            self.request=0
            self.commands[motor]=0
            self.phase=f'bench_{motor}_stopped'
            mode,stopped=self.bench_sample()
            if mode or any(stopped.values()):
                raise Abort(f'{motor} did not report stopped at the end of the pulse')
            results.append({'motor':motor,'requested':effort,'reported':peak,'samples':count,'pulse_ms':self.bench_ms})
            self.summary['motor_pulses']=results.copy()
            self.event('bench_result',**results[-1])
            self.wait(1)

    def travel(self, direction):
        upward=self.test=='rise'
        self.phase='travel_up' if upward else 'travel_down'
        threshold=self.settings['upper_stop_cm' if upward else 'lower_stop_cm']/100
        self.target=threshold
        self.summary['target_m']=threshold
        self.event('travel_started',target_m=threshold,effort=self.settings['travel_effort'])
        effort=direction*self.settings['travel_effort']*(-1 if upward else 1)
        deadline=time.monotonic()+self.settings['travel_seconds']
        while time.monotonic()<deadline:
            depth=self.last['depth']
            remaining=depth-threshold if upward else threshold-depth
            if remaining<=0:
                self.summary.update(travel_stop='marked depth', stop_depth_m=depth)
                return
            self.wait(min(.15,max(0,deadline-time.monotonic())),drive=effort)
        self.summary.update(travel_stop='time limit', stop_depth_m=self.last['depth'])

    def probe_direction(self, sign, attempt):
        self.phase='direction_baseline'
        for _ in range(3):
            baseline=self.wait(1.4,drive=0)
            if len(baseline)>=8 and abs(slope(baseline))<=.015:
                break
        else:
            raise Abort('Sub did not stop drifting between direction pulses')
        self.phase=f'direction_pulse_{sign:+d}'
        self.wait(.65,drive=sign*self.direction_effort)
        self.phase='direction_coast'
        coast=self.wait(1.05,drive=0)
        if len(coast)<7:
            raise Abort('Too few Bar30 readings after a direction pulse')
        before=baseline[-4:]
        after=coast[-4:]
        if any(abs(row['vl'])>.005 or abs(row['vr'])>.005 for row in after):
            raise Abort('Vertical motor output did not return to zero after the pulse')
        elapsed=statistics.mean(row['t'] for row in after)-statistics.mean(row['t'] for row in before)
        change=statistics.median(row['depth'] for row in after)-statistics.median(row['depth'] for row in before)
        effect=change-slope(baseline)*elapsed
        self.event('direction_pulse',attempt=attempt,command_sign=sign,effort=self.direction_effort,
                   measured_change_m=change,drift_adjusted_change_m=effect)
        return effect

    def verify_direction(self, noise):
        measurements=[]
        for signs in ((1,-1),(-1,1)):
            pair={sign:self.probe_direction(sign,len(measurements)+1) for sign in signs}
            measurements.append(pair)
        estimates=[identify(pair[1],pair[-1],noise) for pair in measurements]
        self.summary['direction_checks_m']=measurements
        if estimates[0] is None or estimates[0]!=estimates[1]:
            raise Abort('Direction check inconclusive: both hands-off pairs must agree before depth hold')
        direction=estimates[0]
        self.summary['positive_command_deepens']=direction==1
        self.event('direction_verified',positive_command_deepens=direction==1)
        return direction

    def hold_depth(self, direction, noise):
        self.phase='depth_hold'
        deadband=max(self.deadband,4*noise)
        deadline=math.inf if self.live else time.monotonic()+self.hold_seconds
        count=in_band=pulse_count=0
        sum_squares=max_error=0.0
        self.event('hold_started',target_m=self.target_depth,deadband_m=deadband,
                   duration_s=None if self.live else self.hold_seconds)
        def record(rows):
            nonlocal count,in_band,sum_squares,max_error
            for row in rows:
                error=abs(row['depth']-self.target_depth)
                count+=1
                sum_squares+=error*error
                max_error=max(max_error,error)
                in_band+=error<=deadband
        try:
            while time.monotonic()<deadline:
                rows=self.wait(min(.85,max(0,deadline-time.monotonic())),drive=0)
                record(rows)
                if len(rows)<5:
                    continue
                depth=statistics.median(row['depth'] for row in rows[-5:])
                speed=slope(rows)
                self.velocity=speed
                error=self.target_depth-depth
                projected_error=self.target_depth-(depth+.35*speed)
                if abs(error)<=deadband or abs(projected_error)<=deadband or error*projected_error<=0:
                    continue
                duration=min(clamp(.30+4*(abs(projected_error)-deadband),.30,.60),deadline-time.monotonic())
                if duration<.30:
                    continue
                effort=math.copysign(self.hold_effort,direction*projected_error)
                self.event('hold_pulse',effort=effort,duration_s=duration,depth_m=depth)
                pulse_count+=1
                record(self.wait(duration,drive=effort))
        finally:
            if count:
                self.summary.update(hold_samples=count,hold_pulses=pulse_count,hold_deadband_m=deadband,
                                    hold_rmse_m=math.sqrt(sum_squares/count),hold_max_error_m=max_error,
                                    hold_fraction_in_band=in_band/count)

    def final_ascent(self, direction):
        self.phase='final_ascent'
        self.target=None
        effort=-direction*self.hold_effort
        self.event('ascent_started',effort=effort,duration_limit_s=ASCENT_LIMIT_SECONDS)
        started=time.monotonic()
        try:
            self.wait(ASCENT_LIMIT_SECONDS,drive=effort)
        finally:
            self.summary['ascent_elapsed_s']=time.monotonic()-started
        self.summary.update(end_reason='ascent_time_limit',end_phase=self.phase)

    def finish(self, error=None):
        self.active=False
        try: self.send('STOP')
        except Exception: pass
        self.summary.update(status='aborted' if error else 'completed',error=str(error) if error else None,
                            peak_reported_effort=self.peaks)
        self.event('finished',**self.summary)
        (self.out/'summary.json').write_text(json.dumps(self.summary,indent=2)+'\n')
        for f in [self.raw,self.events,self.csvfile]:
            f.flush(); os.fsync(f.fileno()); f.close()
        self.ser.close()
        self.lock.close()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--port',default='/dev/ttyUSB0'); p.add_argument('--output',type=Path,required=True)
    p.add_argument('--run',action='store_true'); p.add_argument('--confirm-zero-in-air',action='store_true')
    p.add_argument('--test',choices=TESTS,default='hold')
    p.add_argument('--record-camera',action='store_true')
    p.add_argument('--settings',type=Path)
    p.add_argument('--motor',choices=('all',*MOTORS),default='all')
    p.add_argument('--sign',type=int,choices=(-1,1),default=1)
    p.add_argument('--confirm-bench-clear',action='store_true')
    p.add_argument('--power-pct',type=int)
    p.add_argument('--duration-s',type=int,choices=range(5,121),metavar='5–120')
    p.add_argument('--depth-cm',type=int,choices=range(8,46),metavar='8–45')
    p.add_argument('--pulse-ms',type=int,choices=range(300,3001),metavar='300–3000')
    p.add_argument('--bench-limit-ms',type=int,choices=range(300,3001),metavar='300–3000',default=3000)
    max_bench_pct=int(100*MAX_BENCH_EFFORT)
    p.add_argument('--bench-limit-power',type=int,choices=range(5,max_bench_pct+1),
                   metavar=f'5–{max_bench_pct}',default=max_bench_pct)
    p.add_argument('--label',default='')
    p.add_argument('--notes',default='')
    p.add_argument('--vehicle-mass-g',type=float)
    p.add_argument('--ballast-g',type=float)
    a=p.parse_args()
    if a.record_camera and not (a.run and a.test=='hold_ascent'):
        p.error('Camera recording requires a confirmed hold-and-ascent run')
    if len(a.label)>48 or len(a.notes)>240:
        p.error('Configuration label and notes are limited to 48 and 240 characters')
    for value in (a.vehicle_mass_g,a.ballast_g):
        if value is not None and not (math.isfinite(value) and 0<=value<=50000):
            p.error('Mass and ballast must be between 0 and 50000 g')
    metadata={key:value for key,value in {'label':a.label.strip(),'notes':a.notes.strip(),
        'vehicle_mass_g':a.vehicle_mass_g,'ballast_g':a.ballast_g}.items() if value not in ('',None)}
    if a.test=='bench':
        power_limit=a.bench_limit_power
    else:
        power_limit=round(100*MAX_WET_EFFORT)
    if a.test=='bench' and (a.pulse_ms or 900)>a.bench_limit_ms:
        p.error('Pulse duration exceeds your bench limit')
    if a.power_pct is not None and not 5<=a.power_pct<=power_limit:
        p.error(f'Power must be between 5 and {power_limit} percent')
    if a.test=='hold_ascent' and a.duration_s is not None:
        p.error('Hold and ascend has a fixed 10-second hold')
    overrides={name:value for name,value in {
        'power':a.power_pct/100 if a.power_pct is not None else None,
        'duration_s':a.duration_s,'depth_cm':a.depth_cm,'pulse_ms':a.pulse_ms,
        'bench_limit_ms':a.bench_limit_ms,'bench_limit_power':a.bench_limit_power
    }.items() if value is not None}
    if a.run and a.test=='bench' and not a.confirm_bench_clear:
        p.error('Bench pulses require --confirm-bench-clear')
    if a.run and a.test not in ('bench','sensors') and not a.confirm_zero_in_air:
        p.error('Wet runs require --confirm-zero-in-air')
    if a.test not in ('hold','sensors') and a.settings is None:
        p.error('Class tests require --settings')
    try:
        settings=load_settings(a.settings) if a.settings else None
    except (OSError, ValueError) as error:
        p.error(str(error))
    def terminate(signum, frame):
        raise Abort("Terminated by operator/service")
    signal.signal(signal.SIGTERM,terminate)
    with ExitStack() as resources:
        before_serial=None
        if a.record_camera:
            from camera_record import record_with_hold, save_json

            def before_serial(directory):
                try:
                    resources.enter_context(record_with_hold(directory))
                except (Abort, OSError, RuntimeError) as error:
                    save_json(directory/'summary.json', {'status':'aborted', 'test':a.test, 'error':str(error)})
                    raise
        exp=Experiment(a.port,a.output,a.run,a.test,settings,a.motor,a.sign,overrides,metadata,before_serial)
        err=None
        try: exp.begin()
        except BaseException as e: err=e
        finally: exp.finish(err)
    if err: raise SystemExit(str(err))
if __name__=='__main__': main()
