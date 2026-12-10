"""Simulate host sequencing and failure handling; no hardware or real delays."""
import contextlib
import io
import json
from unittest.mock import patch
import tempfile
import types
import sys
import unittest
from pathlib import Path
import water_test as w

class Clock:
    def __init__(self): self.now=0
    def monotonic(self): return self.now

class Port:
    def __init__(self, clock, mode):
        self.c=clock; self.mode=mode; self.commands=[]; self.queue=[]; self.d=0; self.u=0; self.last_report=-1
        self.last_drive=0; self.closed=False; self.wet=False
        self.positive_command_deepens=mode!='reverse'
    def open(self):
        assert self.dtr is False and self.rts is False
    def write(self,b):
        s=b.decode().strip(); self.commands.append(s)
        if s=='STATUS': self.queue.append('# CAP '+('OTHER' if self.mode=='wrong' else 'WATER4 pressure_only=1 lease_ms=750 limit=0.50'))
        if s=='ZERO':
            stale=f'{int(self.c.now*1000)+1},1026,20,.01763,1,0,0,0,0'
            if self.mode=='previous_zero': self.queue.append(stale)
            self.queue.append('# ZERO COMPLETE')
            if self.mode=='unstable_zero': self.queue.append(stale)
        if s in ('ARM','ARM LIVE'): self.wet=True; self.queue.append('# ARMED')
        if s=='STOP': self.u=0; self.wet=False; self.queue.append('# STOP operator')
        if s.startswith('DRIVE '): self.u=float(s.split()[1]); self.last_drive=self.c.now
    def readline(self, size=256):
        self.c.now+=.02
        if self.c.now<42: self.d=0
        elif self.c.now<50: self.d=.127
        else:
            effective=self.u if self.c.now-self.last_drive<.35 else 0
            response=.3 if self.positive_command_deepens else -.3
            velocity=(0 if self.mode=='ambiguous' else response*effective)+.001
            self.d+=velocity*.02
        if self.mode=='deeper' and 42<=self.c.now<50: self.d=.22
        if self.mode=='settles_late' and 42<=self.c.now<58:
            self.d=.16+.025*(self.c.now-42) if self.c.now<54 else .18
        if self.mode=='shallow' and 42<=self.c.now<50: self.d=.067
        if self.mode=='deep' and 42<=self.c.now<50: self.d=.54
        if self.mode=='drifting' and 42<=self.c.now<50: self.d=.18+.02*(self.c.now-42)
        if self.mode=='dry': self.d=0
        if self.mode=='stale' and self.c.now>55: return b''
        if self.mode=='no_pressure': return (self.queue.pop(0)+'\n').encode() if self.queue else b''
        if self.queue: return (self.queue.pop(0)+'\n').encode()
        if self.c.now-self.last_report<.1: return b''
        self.last_report=self.c.now
        return f'{int(self.c.now*1000)},1026,20,{self.d},1,{int(self.wet)},0,{self.u},{self.u}\n'.encode()
    def close(self): self.closed=True

class AirZeroTest(unittest.TestCase):
    def replay(self, frames, stale_ack=False):
        clock=Clock()
        class ReplayPort:
            def __init__(self): self.commands=[]; self.frames=iter(frames)
            def open(self): pass
            def write(self, b): self.commands.append(b.decode().strip())
            def readline(self, size=256):
                frame=next(self.frames, None)
                if frame is None:
                    clock.now+=.03
                    return b''
                clock.now=frame[0]
                return (frame[1]+'\n').encode()
            def close(self): pass
        port=ReplayPort()
        with patch.object(w, 'time', clock), patch.dict(sys.modules, serial=types.SimpleNamespace(Serial=lambda *a,**kw:port)):
            with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
                exp=w.Experiment('fake',Path(tmp)/'run',True)
                exp.zeroed=stale_ack
                error=None
                try: exp.air_zero()
                except w.Abort as exc: error=exc
                finally: exp.finish(error)
                summary=exp.summary.copy()
                raw=(exp.out/'serial.log').read_text()
        self.assertNotIn('ARM',port.commands)
        self.assertFalse(any(c.startswith('DRIVE') for c in port.commands))
        return summary,raw

    def frames(self, before=1, after=12, depth=0, ack=True, valid=1):
        lines=[f'{i},1018,21,.02,1,0,0,0,0' for i in range(before)]
        if ack: lines.append('# ZERO COMPLETE')
        lines += [f'{before+i},1018,21,{depth},{valid},0,0,0,0' for i in range(after)]
        return [(.1*(i+1),line) for i,line in enumerate(lines)]

    def test_ignores_pre_ack_outlier_and_resets_old_ack(self):
        s,raw=self.replay(self.frames(),stale_ack=True)
        self.assertEqual(s['status'],'completed')
        self.assertAlmostEqual(s['air_zero_mbar'],1018)
        self.assertIn('.02,1,0,0,0,0',raw)

    def test_rejects_post_ack_outliers_on_either_side(self):
        for depth in (.01501,-.01501):
            s,_=self.replay(self.frames(depth=depth))
            self.assertEqual(s['error'],'Air-zero readings were unstable')

    def test_requires_ack_and_twelve_valid_post_ack_samples(self):
        for kwargs in ({'ack':False}, {'before':20,'after':11}, {'valid':0}):
            s,_=self.replay(self.frames(**kwargs),stale_ack=True)
            self.assertEqual(s['error'],'Air zero did not produce valid readings')

    def test_saved_run(self):
        folder=Path(__file__).resolve().parents[1]/'data/depth-hold-2026-12-09'
        events=[json.loads(line) for line in (folder/'events.jsonl').read_text().splitlines()]
        start=next(e['t'] for e in events if e.get('command')=='ZERO')
        frames=[]; before=[]; after=[]; acknowledged=False
        for line in (folder/'serial.log').read_text().splitlines():
            stamp,frame=line.split(' ',1)
            if not start<=float(stamp)<start+5: continue
            frames.append((float(stamp)-start,frame))
            if frame=='# ZERO COMPLETE': acknowledged=True
            values=frame.split(',')
            if len(values)==12 and values[4]=='1':
                (after if acknowledged else before).append(float(values[3]))
        self.assertEqual(before,[.01763])
        self.assertEqual(len(after),25)
        self.assertEqual((min(after),max(after)),(-.00237,.00581))
        s,_=self.replay(frames)
        self.assertEqual(s['status'],'completed')

class RunnerTest(unittest.TestCase):
    def trial(self, mode, run=True, test='hold'):
        clock=Clock(); port=Port(clock,mode)
        port.positive_command_deepens=mode=='positive_deepens'
        original_time=w.time; original_serial=sys.modules.get('serial')
        w.time=clock; sys.modules['serial']=types.SimpleNamespace(Serial=lambda *a,**kw:port)
        try:
            with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
                exp=w.Experiment('fake',Path(tmp)/'run',run,test); error=None
                try: exp.begin()
                except BaseException as e: error=e
                finally: exp.finish(error)
                summary=exp.summary.copy()
                self.assertTrue((exp.out/'samples.csv').exists())
                self.assertTrue((exp.out/'summary.json').exists())
            self.assertTrue(port.closed); self.assertEqual(port.commands[-1],'STOP')
            return summary,port.commands
        finally:
            w.time=original_time
            if original_serial is None: sys.modules.pop('serial',None)
            else: sys.modules['serial']=original_serial
    def test_complete(self):
        s,cmds=self.trial('normal'); self.assertEqual(s['status'],'completed'); self.assertFalse(s['positive_command_deepens'])
        self.assertIn('hold_rmse_m',s); self.assertAlmostEqual(s['target_m'],.20); self.assertGreater(s['hold_pulses'],0)
        self.assertTrue(all(abs(float(c.split()[1]))<=w.TEST_EFFORT for c in cmds if c.startswith('DRIVE')))
    def test_accepts_a_deeper_stable_start(self):
        s,c=self.trial('deeper')
        self.assertEqual(s['status'],'completed')
        self.assertAlmostEqual(s['start_depth_m'],.22,places=2)
    def test_waits_for_a_later_settle_window(self):
        s,c=self.trial('settles_late',test='direction')
        self.assertEqual(s['status'],'completed')
        self.assertAlmostEqual(s['start_depth_m'],.18,places=2)
    def test_shallow_and_deep_starts_can_drive_toward_target(self):
        for mode, expected_depth, expected_direction in [('shallow',.067,-1),('deep',.54,1)]:
            with self.subTest(mode=mode):
                s,c=self.trial(mode)
                self.assertEqual(s['status'],'completed')
                self.assertAlmostEqual(s['start_depth_m'],expected_depth,places=2)
                drive=[float(command.split()[1]) for command in c if command.startswith('DRIVE ')]
                self.assertGreater(expected_direction*next(v for v in drive if v),0)
                self.assertNotIn('direction_checks_m',s)
    def test_hold_accepts_steady_drift_at_launch(self):
        s,_=self.trial('drifting')
        self.assertEqual(s['status'],'completed')
        self.assertAlmostEqual(s['initial_drift_m_s'],.02,places=3)
        self.assertEqual(s['direction_source'],'installed_motor_polarity')
        self.assertGreater(s['hold_pulses'],0)
    def test_hold_only_checks_depth_after_acknowledgment(self):
        for mode,expected in [('previous_zero','completed'),('unstable_zero','aborted')]:
            with self.subTest(mode=mode):
                summary,commands=self.trial(mode)
                self.assertEqual(summary['status'],expected)
                self.assertEqual('ARM' in commands,expected=='completed')
    def test_standalone_direction_can_measure_positive_down(self):
        s,_=self.trial('positive_deepens',test='direction')
        self.assertEqual(s['status'],'completed')
        self.assertTrue(s['positive_command_deepens'])
    def test_stale(self):
        s,c=self.trial('stale'); self.assertEqual(s['status'],'aborted'); self.assertIn('stale',s['error'])
    def test_passive(self):
        s,c=self.trial('normal',False); self.assertEqual(s['status'],'completed'); self.assertNotIn('ARM',c)
        self.assertFalse(any(x.startswith('DRIVE') for x in c))
    def test_passive_requires_pressure(self):
        s,c=self.trial('no_pressure',False)
        self.assertEqual(s['status'],'aborted')
        self.assertNotIn('ARM',c)
    def test_wrong_firmware(self):
        s,c=self.trial('wrong'); self.assertEqual(s['status'],'aborted'); self.assertNotIn('ARM',c)
    def test_ambiguous(self):
        s,c=self.trial('ambiguous',test='direction'); self.assertEqual(s['status'],'aborted'); self.assertNotIn('hold_rmse_m',s)
    def test_no_immersion_aborts_without_arming(self):
        s,c=self.trial('dry')
        self.assertEqual(s['status'],'aborted')
        self.assertIn('No sustained pressure increase',s['error'])
        self.assertNotIn('ARM',c)
    def test_sign_rejection(self):
        self.assertIsNone(w.identify(.02,.03,.001));self.assertIsNone(w.identify(.001,-.001,.001))
        self.assertEqual(w.identify(-.02,.02,.001),-1)
if __name__=='__main__': unittest.main()
