"""Simulate host sequencing and failure handling; no hardware or real delays."""
import contextlib
import io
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
        self.last_drive=0; self.closed=False
    def write(self,b):
        s=b.decode().strip(); self.commands.append(s)
        if s=='STATUS': self.queue.append('# CAP '+('OTHER' if self.mode=='wrong' else 'WATER4 pressure_only=1 lease_ms=750 limit=0.50'))
        if s=='ZERO': self.queue.append('# ZERO COMPLETE')
        if s=='ARM': self.queue.append('# ARMED')
        if s=='STOP': self.u=0; self.queue.append('# STOP operator')
        if s.startswith('DRIVE '): self.u=float(s.split()[1]); self.last_drive=self.c.now
    def readline(self, size=256):
        self.c.now+=.02
        if self.c.now<42: self.d=0
        elif self.c.now<50: self.d=.127
        else:
            effective=self.u if self.c.now-self.last_drive<.35 else 0
            velocity=(0 if self.mode=='ambiguous' else (-.3 if self.mode=='reverse' else .3)*effective)+.001
            self.d+=velocity*.02
        if self.mode=='deeper' and 42<=self.c.now<50: self.d=.22
        if self.mode=='settles_late' and 42<=self.c.now<58:
            self.d=.16+.025*(self.c.now-42) if self.c.now<54 else .18
        if self.mode=='shallow' and 42<=self.c.now<50: self.d=.067
        if self.mode=='deep' and 42<=self.c.now<50: self.d=.54
        if self.mode=='dry': self.d=0
        if self.mode=='stale' and self.c.now>55: return b''
        if self.mode=='no_pressure': return (self.queue.pop(0)+'\n').encode() if self.queue else b''
        if self.queue: return (self.queue.pop(0)+'\n').encode()
        if self.c.now-self.last_report<.1: return b''
        self.last_report=self.c.now
        return f'{int(self.c.now*1000)},1026,20,{self.d},1,1,0,{self.u},{self.u}\n'.encode()
    def close(self): self.closed=True

class RunnerTest(unittest.TestCase):
    def trial(self, mode, run=True):
        clock=Clock(); port=Port(clock,mode)
        original_time=w.time; original_serial=sys.modules.get('serial')
        w.time=clock; sys.modules['serial']=types.SimpleNamespace(Serial=lambda *a,**kw:port)
        try:
            with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
                exp=w.Experiment('fake',Path(tmp)/'run',run); error=None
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
        s,cmds=self.trial('normal'); self.assertEqual(s['status'],'completed'); self.assertTrue(s['positive_command_deepens'])
        self.assertIn('hold_rmse_m',s); self.assertAlmostEqual(s['target_m'],.20); self.assertGreater(s['hold_pulses'],0)
        self.assertTrue(all(abs(float(c.split()[1]))<=w.TEST_EFFORT for c in cmds if c.startswith('DRIVE')))
    def test_accepts_a_deeper_stable_start(self):
        s,c=self.trial('deeper')
        self.assertEqual(s['status'],'completed')
        self.assertAlmostEqual(s['start_depth_m'],.22,places=2)
    def test_waits_for_a_later_settle_window(self):
        s,c=self.trial('settles_late')
        self.assertEqual(s['status'],'completed')
        self.assertAlmostEqual(s['start_depth_m'],.18,places=2)
    def test_shallow_and_deep_starts_can_drive_toward_target(self):
        for mode, expected_depth, expected_direction in [('shallow',.067,1),('deep',.54,-1)]:
            with self.subTest(mode=mode):
                s,c=self.trial(mode)
                self.assertEqual(s['status'],'completed')
                self.assertAlmostEqual(s['start_depth_m'],expected_depth,places=2)
                drive=[float(command.split()[1]) for command in c if command.startswith('DRIVE ')]
                self.assertGreater(expected_direction*next(v for v in reversed(drive) if v),0)
    def test_reverse(self):
        s,c=self.trial('reverse'); self.assertEqual(s['status'],'completed'); self.assertFalse(s['positive_command_deepens'])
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
        s,c=self.trial('ambiguous'); self.assertEqual(s['status'],'aborted'); self.assertNotIn('hold_rmse_m',s)
    def test_no_immersion_aborts_without_arming(self):
        s,c=self.trial('dry')
        self.assertEqual(s['status'],'aborted')
        self.assertIn('No sustained pressure increase',s['error'])
        self.assertNotIn('ARM',c)
    def test_sign_rejection(self):
        self.assertIsNone(w.identify(.02,.03,.001));self.assertIsNone(w.identify(.001,-.001,.001))
        self.assertEqual(w.identify(-.02,.02,.001),-1)
if __name__=='__main__': unittest.main()
