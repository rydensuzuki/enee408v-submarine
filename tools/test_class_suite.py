"""Exercise classroom profile sequencing with an ESP32 serial simulator."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from test_water_test import Clock, Port
from test_suite_settings import MOTORS, load_settings
import water_test as w

SETTINGS = load_settings(Path(__file__).with_name('water_test_settings.json'))

class SuitePort(Port):
    def __init__(self, clock, test):
        super().__init__(clock, 'normal')
        self.test = test
        self.live = False
        self.bench = None

    def write(self, data):
        cmd = data.decode().strip()
        words = cmd.split()
        if cmd == 'ARM LIVE':
            self.live = True
            self.commands.append(cmd)
            self.queue.append('# ARMED')
        elif cmd == 'STATUS':
            self.commands.append(cmd)
            self.queue.append('# CAP WATER4 pressure_only=1 lease_ms=750 limit=0.50 suite=1')
        elif words[0] == 'BENCH':
            self.commands.append(cmd)
            self.bench = (words[1],float(words[2]),self.c.now+int(words[3])/1000)
        elif words[0] == 'SNAP':
            self.commands.append(cmd)
            outputs = dict.fromkeys(MOTORS,0)
            active = self.bench is not None and self.c.now<self.bench[2]
            if active:
                outputs[self.bench[0]]=int(self.bench[1]*100)
            self.queue.append(f'@{words[1]} {2 if active else 0} ' + ' '.join(map(str,outputs.values())))
        else:
            super().write(data)

    def readline(self, size=256):
        if self.test=='bench':
            self.c.now+=.02
            return (self.queue.pop(0)+'\n').encode() if self.queue else b''
        if self.live and self.c.now>235:
            self.live=False
            self.queue.append('# STOP surfaced')
        return super().readline(size)

class SuiteTests(unittest.TestCase):
    def trial(self, mode, known_direction=False):
        clock=Clock()
        port=SuitePort(clock,mode)
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            base=Path(tmp)
            if known_direction:
                calibration=base/'run-20000101T000000Z'
                calibration.mkdir()
                (calibration/'summary.json').write_text(json.dumps({
                    'status':'completed','test':'direction','positive_command_deepens':True,
                    'motor_direction':SETTINGS['motor_direction']
                }))
            with patch.object(w,'time',clock), patch.dict(sys.modules,{'serial':types.SimpleNamespace(Serial=lambda *a,**k:port)}):
                exp=w.Experiment('test-port',base/'next',True,mode,SETTINGS)
                error=None
                try:
                    exp.begin()
                except w.Abort as exc:
                    error=exc
                finally:
                    exp.finish(error)
        return exp.summary,port.commands,clock.now

    def test_bench_without_pressure_and_sequence(self):
        result,commands,_=self.trial('bench')
        self.assertEqual(result['status'],'completed')
        self.assertEqual([pulse['motor'] for pulse in result['motor_pulses']],list(MOTORS))
        self.assertFalse(any(cmd.startswith('ARM') for cmd in commands))

    def test_motors_off_log(self):
        result,commands,_=self.trial('log')
        self.assertEqual(result['status'],'completed')
        self.assertGreater(result['log_samples'],200)
        self.assertFalse(any(cmd.startswith(('ARM','DRIVE')) for cmd in commands))

    def test_continuous_runs_past_timed_limit_and_stops_on_surfacing(self):
        result,commands,elapsed=self.trial('continuous',known_direction=True)
        self.assertGreater(elapsed,235)
        self.assertEqual(result['end_reason'],'surfaced')
        self.assertGreater(result['hold_samples'],1000)
        self.assertEqual(commands.count('ARM LIVE'),1)
        self.assertEqual(commands[-1],'STOP')

    def test_travel_requires_direction(self):
        result,commands,_=self.trial('dive')
        self.assertIn('verified polarity',result['error'])
        self.assertNotIn('ARM',commands)

    def test_rise_and_dive_send_opposite_bounded_outputs(self):
        for mode,target,sign in [('rise',.08,-1),('dive',.38,1)]:
            with self.subTest(mode=mode):
                result,commands,_=self.trial(mode,known_direction=True)
                self.assertEqual(result['status'],'completed')
                self.assertEqual(result['target_m'],target)
                self.assertEqual(result['travel_stop'],'marked depth')
                self.assertIn(f'DRIVE {sign*.5:.4f} {sign*.5:.4f}',commands)

if __name__=='__main__':
    unittest.main()
