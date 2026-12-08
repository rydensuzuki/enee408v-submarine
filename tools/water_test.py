#!/usr/bin/env python3
"""One-shot Bar30 depth experiment. Defaults to passive check; --run requires explicit air-zero confirmation."""
import argparse
import csv
import fcntl
import json
import math
import os
import signal
from pathlib import Path
import statistics
import time

FIELDS = ['pi_monotonic_s','phase','requested_effort','host_target_m','hover_bias','filtered_velocity_m_s','esp_ms','pressure_mbar','temperature_c','depth_m','valid','mode','target_m','vl','vr']
SETTLE_SECONDS, SETTLE_WINDOWS = 6, 3
TARGET_DEPTH, HOLD_SECONDS, HOLD_DEADBAND = .20, 30, .02
TEST_EFFORT = .15
MAX_EFFORT = .50

class Abort(RuntimeError):
    pass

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
    def __init__(self, port, out, run=False):
        import serial
        out.mkdir(parents=True, exist_ok=False)
        self.lock=(out.parent/'.water-test-serial.lock').open('a')
        try: fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise Abort('Another water-test process owns the serial device')
        self.out=out; self.run=run; self.phase='startup'; self.request=0; self.target=None; self.bias=0; self.velocity=0
        self.raw=(out/'serial.log').open('x', buffering=1)
        self.events=(out/'events.jsonl').open('x',buffering=1)
        self.csvfile=(out/'samples.csv').open('x',newline='',buffering=1)
        self.writer=csv.writer(self.csvfile); self.writer.writerow(FIELDS)
        self.ser=serial.Serial(port,115200,timeout=.03,write_timeout=.15,exclusive=True)
        self.start=time.monotonic(); self.last_rx=self.start; self.last_ping=0; self.last_status=0
        self.last=None; self.cap=False; self.zeroed=False; self.armed=False; self.active=False
        self.serial_fragment=b''
        self.discard_frame=False
        self.esp_ms=None; self.summary={'status':'started','run':run}
    def event(self, what, **kw):
        self.events.write(json.dumps({'t':time.monotonic()-self.start,'event':what,**kw})+'\n')
        print(what,kw,flush=True)
    def send(self, cmd):
        self.ser.write((cmd+'\n').encode()); self.event('command',command=cmd)
    def tick(self):
        now=time.monotonic()
        if now-self.start>145: raise Abort('Overall runtime exceeded')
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
        if line.startswith(f'# CAP WATER4 pressure_only=1 lease_ms=750 limit={MAX_EFFORT:.2f}'):
            self.cap=True
        if '# ZERO COMPLETE' in line: self.zeroed=True
        if line=='# ARMED': self.armed=True
        if line.startswith('# STOP'):
            self.armed=False
            if self.active: raise Abort('Firmware stopped: '+line)
        if self.active and line.startswith('# ERROR'): raise Abort(line)
        if line.startswith('#') or not line: return None
        f=line.split(',')
        if len(f)!=9: return None
        try:
            vals=[float(v) for v in f]
        except ValueError: return None
        ms,p,temp,d,valid,mode,target,vl,vr=vals
        if (not all(math.isfinite(v) for v in (ms,p,temp,valid,mode,target,vl,vr)) or
            not (ms>=0 and ms.is_integer() and 700<=p<=2000 and 0<=temp<=50 and valid in (0,1)) or
            (valid and not math.isfinite(d))):
            if self.active: raise Abort('Invalid pressure telemetry')
            return None
        if self.esp_ms is not None and ms<self.esp_ms: raise Abort('ESP32 restarted; no automatic rearm')
        if ms==self.esp_ms: return None
        self.esp_ms=ms
        self.last_rx=time.monotonic()
        row={'t':ms/1000,'depth':d,'pressure':p,'temperature':temp,'valid':bool(valid),'vl':vl,'vr':vr}
        self.last=row
        self.writer.writerow([f'{self.last_rx-self.start:.4f}',self.phase,self.request,self.target,self.bias,self.velocity,*f])
        if self.active and valid!=1: raise Abort('Invalid Bar30 depth data')
        if self.active and max(abs(vl),abs(vr))>MAX_EFFORT+.001: raise Abort('Output exceeds the motor-driver ceiling')
        return row
    def wait(self, seconds, drive=None):
        end=time.monotonic()+seconds; rows=[]; last_drive=0
        while time.monotonic()<end:
            now=time.monotonic()
            if self.active and now-self.last_rx>.4: raise Abort('Telemetry stale')
            if drive is not None and now-last_drive>=.1:
                self.request=drive; self.ser.write(f'DRIVE {drive:.4f}\n'.encode()); last_drive=now
            row=self.tick()
            if row: rows.append(row)
        return rows
    def settle(self):
        self.phase='settle'
        for attempt in range(1, SETTLE_WINDOWS + 1):
            rows=self.wait(SETTLE_SECONDS)
            if len(rows)<35 or time.monotonic()-self.last_rx>.3:
                raise Abort('Lost live Bar30 readings before arming')
            if any(row['vl'] or row['vr'] for row in rows):
                raise Abort('Unexpected motor output during settle')
            if not all(row['valid'] for row in rows):
                raise Abort('Invalid Bar30 reading during settle')
            depths=[row['depth'] for row in rows]
            depth=statistics.median(depths)
            drift=slope(rows)
            center=statistics.mean(row['t'] for row in rows)
            noise=statistics.pstdev(row['depth']-drift*(row['t']-center) for row in rows)
            reason=None
            if noise>.008 or abs(drift)>.015:
                reason='Sub did not settle: too much depth noise or rise/sink speed'
            self.event('settle_window',attempt=attempt,median_depth_m=depth,last_depth_m=depths[-1],
                       drift_m_s=drift,noise_m=noise,reason=reason)
            if reason is None:
                return depth, drift, noise
        raise Abort(reason)

    def begin(self):
        self.wait(4)
        if not self.cap: raise Abort('Bar30-only firmware not detected')
        self.phase='passive_check'
        rows=self.wait(2)
        if len(rows)<12 or time.monotonic()-self.last_rx>.3:
            raise Abort('Passive check failed: need live Bar30 pressure data')
        if any(row['vl'] or row['vr'] for row in rows):
            raise Abort('Unexpected motor output during passive check')
        pressures=[row['pressure'] for row in rows]
        self.summary.update(passive_samples=len(rows),pressure_median_mbar=statistics.median(pressures),
                            temperature_median_c=statistics.median(row['temperature'] for row in rows),
                            pressure_only=True,max_motor_effort=MAX_EFFORT)
        if not self.run:
            return
        self.send('STOP'); self.wait(.2)
        self.phase='air_zero'; self.send('ZERO'); rows=self.wait(5)
        air=[row for row in rows if row['valid']]
        if not self.zeroed or len(air)<12: raise Abort('Air zero did not produce valid readings')
        if max(abs(row['depth']) for row in air)>.015:
            raise Abort('Air-zero readings were unstable')
        self.summary['air_zero_mbar']=statistics.median(row['pressure']-row['depth']*(997*9.80665)/100 for row in air)
        self.event('AIR ZERO COMPLETE: lower the level sub, release with about 10 seconds left, and keep clear',
                   launch_seconds=35,release_at_seconds_remaining=10)
        self.phase='launch_delay'; launch_rows=self.wait(35)
        # Confirm the vehicle entered the water once. It can surface again later.
        submerged_run=0
        for row in launch_rows:
            submerged_run=submerged_run+1 if row['valid'] and row['depth']>=.02 else 0
            if submerged_run>=10:
                break
        else:
            raise Abort('No sustained pressure increase during launch; lower the sub before the countdown expires')
        depth,drift,noise=self.settle()
        self.target=TARGET_DEPTH
        self.summary.update(target_m=TARGET_DEPTH,start_depth_m=depth,noise_m=noise,initial_drift_m_s=drift)
        self.event('baseline',**self.summary)
        self.send('ARM'); self.wait(.25)
        if not self.armed: raise Abort('ESP32 refused to arm; check the pressure and depth in the log')
        self.active=True
        direction=self.verify_direction(noise)
        self.hold_depth(direction, noise)
        self.active=False; self.request=0; self.send('STOP')
        self.phase='final_motors_off'; self.wait(3)
    def probe_direction(self, sign, attempt):
        self.phase='direction_baseline'
        for _ in range(3):
            baseline=self.wait(1.4,drive=0)
            if len(baseline)>=8 and abs(slope(baseline))<=.015:
                break
        else:
            raise Abort('Sub did not stop drifting between direction pulses')
        self.phase=f'direction_pulse_{sign:+d}'
        self.wait(.65,drive=sign*TEST_EFFORT)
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
        self.event('direction_pulse',attempt=attempt,command_sign=sign,effort=TEST_EFFORT,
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
        deadband=max(HOLD_DEADBAND,4*noise)
        deadline=time.monotonic()+HOLD_SECONDS
        errors=[]
        pulse_count=0
        self.event('hold_started',target_m=TARGET_DEPTH,deadband_m=deadband,duration_s=HOLD_SECONDS)
        while time.monotonic()<deadline:
            rows=self.wait(min(.85,max(0,deadline-time.monotonic())),drive=0)
            errors.extend(row['depth']-TARGET_DEPTH for row in rows)
            if len(rows)<5:
                continue
            depth=statistics.median(row['depth'] for row in rows[-5:])
            speed=slope(rows)
            self.velocity=speed
            error=TARGET_DEPTH-depth
            projected_error=TARGET_DEPTH-(depth+.35*speed)
            if abs(error)<=deadband or abs(projected_error)<=deadband or error*projected_error<=0:
                continue
            duration=min(clamp(.30+4*(abs(projected_error)-deadband),.30,.60),deadline-time.monotonic())
            if duration<.30:
                continue
            effort=math.copysign(TEST_EFFORT,direction*projected_error)
            self.event('hold_pulse',effort=effort,duration_s=duration,depth_m=depth)
            pulse_count+=1
            rows=self.wait(duration,drive=effort)
            errors.extend(row['depth']-TARGET_DEPTH for row in rows)
        if not errors:
            raise Abort('No pressure data recorded during depth hold')
        self.summary.update(hold_samples=len(errors),hold_pulses=pulse_count,hold_deadband_m=deadband,
                            hold_rmse_m=math.sqrt(statistics.mean(e*e for e in errors)),
                            hold_max_error_m=max(abs(e) for e in errors),
                            hold_fraction_in_band=sum(abs(e)<=deadband for e in errors)/len(errors))

    def finish(self, error=None):
        self.active=False
        try: self.send('STOP')
        except Exception: pass
        self.summary.update(status='aborted' if error else 'completed',error=str(error) if error else None)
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
    a=p.parse_args()
    if a.run and not a.confirm_zero_in_air: p.error('--run requires --confirm-zero-in-air; sensor must start in air, motors clear')
    def terminate(signum, frame):
        raise Abort("Terminated by operator/service")
    signal.signal(signal.SIGTERM,terminate)
    exp=Experiment(a.port,a.output,a.run); err=None
    try: exp.begin()
    except BaseException as e: err=e
    finally: exp.finish(err)
    if err: raise SystemExit(str(err))
if __name__=='__main__': main()
