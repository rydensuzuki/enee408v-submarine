"""Acknowledged USB control with firmware and browser connection leases."""
import math
import re
import threading
import time
from collections import deque

MOTORS=('HL','HR','VL','VR','LAT')
AXES=('SURGE','SWAY','HEAVE','YAW','ROLL')
from show import build_show


def mix(axis, effort):
    if axis not in AXES:
        raise ValueError('Unknown mixer axis.')
    # Same signs/order as BenchCore::mix for a single axis.
    vectors={'SURGE':[1,1,0,0,0], 'SWAY':[0,0,0,0,1],
             'HEAVE':[0,0,1,1,0], 'YAW':[-1,1,0,0,0], 'ROLL':[0,0,1,-1,0]}
    return [v*effort for v in vectors[axis]]


class Controller:
    def __init__(self, serial_factory=None):
        self.lock=threading.RLock()
        self.factory=serial_factory
        self.device=None
        self.phase='disconnected'
        self.limit=None
        self.capable=False
        self.targets=[0.0]*5
        self.proposed=None
        self.pending=None
        self.actual={m:0.0 for m in MOTORS}
        self.events=deque(maxlen=500)
        self.error=''
        self.port=''
        self.deadline=0
        self.last_browser=0
        self.last_ping=0
        self.last_alive=0
        self.status_seen=set()
        self.buffer=bytearray()
        self.shutdown=threading.Event()
        self.show_active=False
        self.show_steps=[]
        self.show_index=0
        self.show_stage='idle'
        self.show_due=0
        self.show_label='Not started'
        self.reader=threading.Thread(target=self._read_loop,daemon=True)
        self.reader.start()

    def log(self,message):
        self.events.append({'time':time.strftime('%H:%M:%S'),'text':message})

    def _write(self,text):
        self.device.write((text+'\n').encode('ascii'))
        if text!='PING':
            self.log('→ '+text)

    def snapshot(self):
        with self.lock:
            return dict(phase=self.phase,connected=self.device is not None,limit=self.limit,
                        capable=self.capable,targets=dict(zip(MOTORS,self.targets)),actual=dict(self.actual),
                        error=self.error,port=self.port,events=list(self.events),
                        show=dict(active=self.show_active,label=self.show_label,step=self.show_index+1 if self.show_active else 0,total=len(self.show_steps)))

    def connect(self,port):
        with self.lock:
            if self.device:
                raise ValueError('Disconnect before changing ports.')
            if not isinstance(port,str) or not port.startswith(('/dev/cu.', '/dev/ttyUSB', '/dev/ttyACM')):
                raise ValueError('Select a Mac or Raspberry Pi USB serial port.')
            if self.factory is None:
                import serial
                self.factory=serial.Serial
            self.device=self.factory(port,115200,timeout=.03,write_timeout=.25,exclusive=True)
            self.port=port
            self.error=''
            self.capable=False
            self.limit=None
            self.targets=[0.0]*5
            self.pending=None
            self.proposed=None
            self.buffer.clear()
            self._sync()

    def _sync(self):
        self.phase='syncing'
        self.status_seen.clear()
        self.deadline=time.monotonic()+8
        self._write('STOP')
        self._write('STATUS')

    def heartbeat(self):
        with self.lock:
            self.last_browser=time.monotonic()

    def _effort(self,e):
        if isinstance(e,bool) or not isinstance(e,(int,float)) or not math.isfinite(e):
            raise ValueError('Effort must be a finite number.')
        if self.limit is None or abs(e)>self.limit:
            raise ValueError('Effort exceeds the installed firmware limit.')
        return round(e,2)

    def start_show(self,selected,effort):
        with self.lock:
            if self.show_active or self.phase!='ready':
                raise ValueError('Stop current motion and wait for Ready before starting a show.')
            if not self.capable:
                raise ValueError('Upload updated motor_test firmware first.')
            effort=self._effort(effort)
            if effort<=0:
                raise ValueError('Show effort must be positive.')
            if time.monotonic()-self.last_browser>2:
                raise ValueError('Browser heartbeat missing.')
            self.show_steps=build_show(selected,effort)
            self.show_index=0
            self.show_stage='next'
            self.show_label='Starting The Submarine Shuffle'
            self.show_active=True
            self.log('SHOW: '+self.show_label)

    def set_outputs(self,values):
        with self.lock:
            if self.show_active:
                raise ValueError('Stop the show before applying manual motor commands.')
            self._apply_outputs(values)

    def _apply_outputs(self,values):
        with self.lock:
            if not self.capable:
                raise ValueError('Upload the updated motor_test firmware to enable continuous control.')
            if self.phase not in ('ready','live'):
                raise ValueError('Wait for Ready or the current command acknowledgement.')
            if time.monotonic()-self.last_browser>2:
                raise ValueError('Browser heartbeat missing. Keep the control page open.')
            if not isinstance(values,list) or len(values)!=5:
                raise ValueError('Expected five motor efforts.')
            values=[self._effort(v) for v in values]
            if not any(values):
                self.stop(); return
            was_live=self.phase=='live'
            self.proposed=values
            self.pending=None
            self.deadline=time.monotonic()+1.5
            if was_live:
                self.phase='updating'
                self._send_set()
            else:
                self.phase='arming'
                self._write('ARM')

    def _send_set(self):
        self._write('SET '+' '.join(f'{v:.2f}' for v in self.proposed))

    def individual(self,motor,effort):
        with self.lock:
            if motor not in MOTORS:
                raise ValueError('Invalid motor.')
            values=list(self.targets)
            values[MOTORS.index(motor)]=self._effort(effort)
            self.set_outputs(values)

    def axis(self,axis,effort):
        with self.lock:
            self.set_outputs(mix(axis,self._effort(effort)))

    def run(self,motor,effort,duration):
        # Retain timed-pulse API for old scripts. New UI uses SET.
        with self.lock:
            if self.show_active:
                raise ValueError('Stop the show before starting a manual pulse.')
            if self.phase!='ready':
                raise ValueError('Wait for Ready.')
            if motor not in MOTORS:
                raise ValueError('Invalid motor.')
            effort=self._effort(effort)
            if not effort or isinstance(duration,bool) or not isinstance(duration,int) or not 100<=duration<=3000:
                raise ValueError('Select nonzero effort and duration 100–3000 ms.')
            self.pending=(motor,effort,duration)
            self.proposed=None
            self.phase='arming'
            self.deadline=time.monotonic()+1.5
            self._write('ARM')

    def stop(self,cancel_show=True):
        with self.lock:
            if cancel_show and self.show_active:
                self.show_active=False
                self.show_label='Stopped by user'
                self.log('SHOW: cancelled; no further acts will run')
            self.proposed=None
            self.pending=None
            if self.device:
                self.phase='stopping'
                self.deadline=time.monotonic()+2
                self.status_seen.clear()
                self._write('STOP')
                self._write('STATUS')
            else:
                self.phase='disconnected'

    def disconnect(self):
        with self.lock:
            if self.show_active:
                self.show_label='Cancelled: disconnected'
            self.show_active=False
            self.proposed=None
            self.pending=None
            if self.device:
                try:
                    self._write('STOP')
                except Exception as exc:
                    self.log('Stop delivery failed: '+str(exc))
                self.device.close()
            self.device=None
            self.phase='disconnected'
            self.limit=None
            self.capable=False
            self.targets=[0.0]*5
            self.buffer.clear()
            self.log('Disconnected. Firmware watchdog stops live outputs if Stop was not delivered.')

    def _fault(self,message):
        self.show_active=False
        self.show_label='Stopped: '+message
        self.error=message
        self.phase='fault'
        self.pending=None
        self.proposed=None
        self._write('STOP')

    def _line(self,line):
        if line!='# ALIVE':
            self.log('← '+line)
        if line=='# CAP LIVE1 lease_ms=1000':
            self.capable=True
        elif line.startswith('# ESP32'):
            if self.show_active:
                self.show_label='Cancelled: ESP32 reset'
            self.show_active=False
            self.pending=None
            self.proposed=None
            self.targets=[0.0]*5
            self.capable=False
            self.limit=None
            self._sync()
        elif line.startswith('# ERROR') or line=='# LIVE TIMEOUT; disarmed':
            self._fault(line)
        elif line=='# ARMED' and self.phase=='arming':
            self.deadline=time.monotonic()+1.5
            if self.proposed is not None:
                self.phase='starting_live'
                self._send_set()
            elif self.pending:
                m,e,d=self.pending
                self.phase='starting'
                self._write(f'MOTOR {m} {e:.2f} {d}')
        elif line=='# LIVE SET' and self.phase in ('starting_live','updating') and self.proposed is not None:
            self.targets=list(self.proposed)
            self.proposed=None
            self.phase='live'
            self.last_alive=time.monotonic()
            self.last_ping=0
        elif line=='# ALIVE' and self.phase in ('live','updating'):
            self.last_alive=time.monotonic()
        elif line.startswith('# PULSE ') and 'COMPLETE' not in line and self.phase=='starting':
            self.phase='running'
            self.deadline=time.monotonic()+self.pending[2]/1000+.5
        elif line=='# PULSE COMPLETE; disarmed':
            self.stop()
        else:
            status=re.fullmatch(r'# armed=(\d) active=(\d) limit=([0-9.]+)',line)
            output=re.fullmatch(r'# (HL|HR|VL|VR|LAT) actual=(-?[0-9.]+)',line)
            if status and self.phase in ('syncing','stopping'):
                self.status_seen.clear()
                self.limit=float(status[3])
                if (status[1],status[2])!=('0','0') or not 0<self.limit<=1:
                    self._fault('Firmware did not confirm stopped/disarmed state.')
            elif output and self.phase in ('syncing','stopping') and self.limit is not None:
                self.actual[output[1]]=float(output[2])
                self.status_seen.add(output[1])
                if len(self.status_seen)==5:
                    if any(self.actual.values()):
                        self._fault('Firmware reports nonzero output after stop.')
                    else:
                        self.targets=[0.0]*5
                        self.phase='ready'
                        self.error=''

    def _show_tick(self,now):
        if not self.show_active:
            return
        if now-self.last_browser>2:
            self._fault('Show cancelled: control page heartbeat lost.'); return
        if self.phase in ('fault','disconnected'):
            self.show_active=False; self.show_label='Cancelled: connection fault'; return
        step=self.show_steps[self.show_index]
        if self.show_stage=='next' and self.phase=='ready':
            self.show_label=step['name']
            self.log('SHOW: '+str(self.show_index+1)+'/'+str(len(self.show_steps))+' '+self.show_label)
            self._apply_outputs(step['values'])
            self.show_stage='await_live'
        elif self.show_stage=='await_live' and self.phase=='live':
            self.show_due=now+step['hold_ms']/1000
            self.show_stage='hold'
        elif self.show_stage=='hold' and now>=self.show_due:
            self.stop(cancel_show=False)
            self.show_stage='await_stop'
        elif self.show_stage=='await_stop' and self.phase=='ready':
            self.show_due=now+step['pause_ms']/1000
            self.show_stage='pause'
            self.show_label='Intermission · all stopped'
        elif self.show_stage=='pause' and now>=self.show_due:
            self.show_index+=1
            if self.show_index>=len(self.show_steps):
                self.show_active=False
                self.show_label='Show complete · all stopped'
                self.log('SHOW: complete; all stopped and disarmed')
            else:
                self.show_stage='next'

    def _tick(self,now):
        if self.phase in ('live','updating'):
            if now-self.last_browser>2:
                self._fault('Control page heartbeat lost; Stop requested. Reconnect to resume.')
            elif now-self.last_alive>1.5:
                self._fault('Firmware heartbeat reply lost; Stop requested. Reconnect to resume.')
            elif now-self.last_ping>=.25:
                self._write('PING'); self.last_ping=now
        if self.phase not in ('ready','live','fault','disconnected') and now>self.deadline:
            self._fault('No timely command acknowledgement; Stop requested. Reconnect to retry.')

        self._show_tick(now)

    def _read_loop(self):
        while not self.shutdown.wait(.02):
            with self.lock:
                if not self.device:
                    continue
                try:
                    self.buffer.extend(self.device.read(max(1,min(self.device.in_waiting,2048))))
                    while b'\n' in self.buffer:
                        line,_,rest=self.buffer.partition(b'\n')
                        self.buffer=bytearray(rest)
                        self._line(line.decode('utf8',errors='replace').strip())
                    if len(self.buffer)>8192:
                        raise ValueError('Serial response overflow.')
                    self._tick(time.monotonic())
                except Exception as exc:
                    self.error='USB connection failed: '+str(exc)
                    self.log(self.error)
                    try:
                        self.device.close()
                    except Exception:
                        pass
                    self.show_active=False
                    self.show_label='Cancelled: USB connection failed'
                    self.device=None
                    self.phase='disconnected'
                    self.limit=None
                    self.capable=False
                    self.pending=None
                    self.proposed=None
                    self.targets=[0.0]*5

    def close(self):
        self.disconnect()
        self.shutdown.set()
        self.reader.join(timeout=1)
