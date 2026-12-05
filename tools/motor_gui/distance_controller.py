"""Dedicated SEN0598/motor profile, with acknowledged starts and firmware lease."""
import math
import re
import time
from collections import deque
from controller import Controller
from depth_controller import DepthController
HEADER='timestamp_ms,range_mm,valid,mode,requested,hl,hr,vl,vr,lat'
class DistanceController(Controller):
    def __init__(self, serial_factory=None):
        self.telemetry=None
        self.samples=deque(maxlen=1200)
        self.csv_rows=deque(maxlen=36000)
        self.command_pending=None
        self.last_sample=0
        self.run_until=0
        super().__init__(serial_factory)
    def connect(self,port):
        self.samples.clear();self.csv_rows.clear();self.telemetry=None;self.last_sample=0
        super().connect(port)
    def _sync(self):
        self.phase='syncing';self.capable=False;self.deadline=time.monotonic()+8
        self.next_status=time.monotonic()+.5
        self._write('STOP');self._write('STATUS')
    def snapshot(self):
        result=super().snapshot()
        with self.lock:
            fresh=self.telemetry and time.monotonic()-self.last_sample<.35 and bool(self.telemetry['valid'])
            result.update(profile='distance',telemetry=self.telemetry,samples=list(self.samples),range_fresh=bool(fresh),
                          telemetry_fresh=self.device is not None and time.monotonic()-self.last_sample<.35)
        return result
    def distance_action(self,data):
        with self.lock:
            if self.phase!='ready' or not self.capable: raise ValueError('Connect distance_motor_test and wait for Ready.')
            if data.get('setup_confirmed') is not True: raise ValueError('Confirm the secured wet fixture and selected motor direction.')
            if time.monotonic()-self.last_browser>1: raise ValueError('Control-page heartbeat missing.')
            if not self.snapshot()['range_fresh']: raise ValueError('Fresh valid underwater range required.')
            selection=data.get('motor')
            if selection not in ('HL','HR','VL','VR','LAT','HEAVE','SURGE'): raise ValueError('Invalid motor selection.')
            action=data.get('action');num=DepthController.number
            duration=0 if action=='follow' else num(data,'duration',100,3000 if action=='pulse' else 30000,True)
            cap=min(.4,self.limit)
            if action=='pulse':
                u=num(data,'effort',-cap,cap);command=f'PULSE {selection} {u:.4f} {duration}'
            elif action in ('map','follow'):
                near=num(data,'near',20,2999);far=num(data,'far',21,3000)
                a=num(data,'near_effort',-cap,cap);b=num(data,'far_effort',-cap,cap)
                if far<=near or a*b<0: raise ValueError('Far must exceed near; efforts must have the same sign or zero.')
                command=(f'FOLLOW {selection} {near:.2f} {far:.2f} {a:.4f} {b:.4f}' if action=='follow' else f'MAP {selection} {near:.2f} {far:.2f} {a:.4f} {b:.4f} {duration}')
            elif action=='trigger':
                direction=data.get('direction')
                if direction not in ('ABOVE','BELOW'): raise ValueError('Invalid crossing direction.')
                threshold=num(data,'threshold',20,3000);u=num(data,'effort',-cap,cap)
                pulse=num(data,'pulse_duration',100,3000,True)
                command=f'TRIGGER {selection} {direction} {threshold:.2f} {u:.4f} {pulse} {duration}'
            else: raise ValueError('Unknown distance test.')
            self.command_pending=command;self.run_until=time.monotonic()+duration/1000+2 if duration else 0
            self.phase='arming';self.deadline=time.monotonic()+1.5;self._write('ARM')
    def stop(self,cancel_show=True):
        with self.lock:
            self.command_pending=None
            super().stop(cancel_show)
    def _fault(self,message):
        self.command_pending=None
        super()._fault(message)
    def _line(self,line):
        if line.startswith('#'): self.log('← '+line)
        status=re.fullmatch(r'# DISTANCE1 armed=(\d) mode=([0-3]) valid=(\d) limit=(\S+) lease_ms=750',line)
        if status:
            limit=float(status[4])
            if not math.isfinite(limit) or not 0<limit<=.4: self._fault('Invalid firmware cap.');return
            self.capable=True;self.limit=limit
            if self.phase in ('syncing','stopping'):
                if status[1]!='0' or status[2]!='0': self._fault('Firmware not stopped.');return
                self.phase='ready';self.error=''
        elif line.startswith('# DISTANCE MOTOR TEST'):
            self.command_pending=None;self.telemetry=None;self._sync()
        elif line.startswith('# ERROR'): self._fault(line)
        elif line=='# ARMED' and self.phase=='arming' and self.command_pending:
            self._write(self.command_pending);self.command_pending=None
            self.phase='starting';self.deadline=time.monotonic()+1.5
        elif line=='# TEST START' and self.phase=='starting': self.phase='running'
        elif line.startswith('# STOP ') and self.phase not in ('arming','fault'):
            self.command_pending=None
            if self.phase!='syncing':
                self.phase='stopping';self.deadline=time.monotonic()+2
                self._write('STATUS')
            self.next_status=time.monotonic()+.5
        elif line!=HEADER and not line.startswith('#'):
            try:
                fields=line.split(',')
                if len(fields)!=10:return
                values=[float(v) for v in fields]
                if not all(math.isfinite(v) for i,v in enumerate(values) if i!=1):return
                if values[2] not in (0,1) or values[3] not in (0,1,2,3):return
                if values[2] and (not math.isfinite(values[1]) or not 20<=values[1]<=3000):return
                row=dict(zip(HEADER.split(','),[v if math.isfinite(v) else None for v in values]))
                self.telemetry=row;self.last_sample=time.monotonic();self.samples.append(row);self.csv_rows.append(line)
            except ValueError:return
    def _tick(self,now):
        # USB attach can truncate the first status line; bounded, read-only retry.
        if self.phase in ('syncing','stopping') and now>=getattr(self,'next_status',0):
            self._write('STATUS');self.next_status=now+.5
        if self.phase in ('arming','starting','running'):
            if now-self.last_browser>1 or now-self.last_sample>.5:
                self._fault('Page or range stream lost; STOP requested.');return
            if now-self.last_ping>=.2:
                self._write('PING');self.last_ping=now
            if self.phase=='running' and self.run_until and now>self.run_until:
                self._fault('Test deadline exceeded.');return
        if self.phase not in ('ready','running','fault','disconnected') and now>self.deadline:
            self._fault('No timely distance firmware acknowledgement; reconnect.')
