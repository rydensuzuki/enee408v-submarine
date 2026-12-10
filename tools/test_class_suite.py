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
    def __init__(self, clock, test, wet_limit=None, bench_limit=None, combined_limit=.50):
        super().__init__(clock, 'normal')
        self.test = test
        self.live = False
        self.bench = None
        self.wet_limit = wet_limit
        self.bench_limit = bench_limit
        self.combined_limit = combined_limit

    def write(self, data):
        cmd = data.decode().strip()
        words = cmd.split()
        if cmd == 'ARM LIVE':
            self.live = True
            super().write(data)
        elif cmd == 'STATUS':
            self.commands.append(cmd)
            extension='' if self.wet_limit is None else f' wet_limit={self.wet_limit:.2f}'
            if self.bench_limit is not None:
                extension+=f' bench_limit={self.bench_limit:.2f}'
            self.queue.append(f'# CAP WATER4 pressure_only=1 lease_ms=750 limit={self.combined_limit:.2f} suite=1'+extension)
        elif words[0] == 'BENCH':
            self.commands.append(cmd)
            self.bench = (words[1],float(words[2]),self.c.now+int(words[3])/1000)
        elif words[0] == 'SNAP':
            self.commands.append(cmd)
            outputs = dict.fromkeys(MOTORS,0)
            active = self.bench is not None and self.c.now<self.bench[2]
            if active:
                outputs[self.bench[0]]=int(self.bench[1]*100)
            self.queue.append(f'@{words[1]} {2 if active else int(self.wet)} ' + ' '.join(map(str,outputs.values())))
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
    def trial(self, mode, known_direction=None, port=None, overrides=None, sign=1):
        port=port if port is not None else SuitePort(Clock(),mode)
        clock=port.c
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            base=Path(tmp)
            if known_direction is not None:
                calibration=base/'run-20000101T000000Z'
                calibration.mkdir()
                (calibration/'summary.json').write_text(json.dumps({
                    'status':'completed','test':'direction','positive_command_deepens':known_direction,
                    'motor_direction':SETTINGS['motor_direction']
                }))
            with patch.object(w,'time',clock), patch.dict(sys.modules,{'serial':types.SimpleNamespace(Serial=lambda *a,**k:port)}):
                exp=w.Experiment('test-port',base/'next',True,mode,SETTINGS,sign=sign,overrides=overrides)
                error=None
                try:
                    exp.begin()
                except w.Abort as exc:
                    error=exc
                finally:
                    exp.finish(error)
            events=[json.loads(line) for line in (exp.out/'events.jsonl').read_text().splitlines()]
        return exp.summary,port.commands,clock.now,events

    def test_bench_without_pressure_and_sequence(self):
        result,commands,_,_=self.trial('bench')
        self.assertEqual(result['status'],'completed')
        self.assertEqual([pulse['motor'] for pulse in result['motor_pulses']],list(MOTORS))
        self.assertFalse(any(cmd.startswith('ARM') for cmd in commands))

    def test_full_bench_power_requires_the_firmware_capability(self):
        for bench_limit,combined_limit in ((None,.50),(1.0,.50),(None,1.0)):
            with self.subTest(bench_limit=bench_limit,combined_limit=combined_limit):
                port=SuitePort(Clock(),'bench',bench_limit=bench_limit,combined_limit=combined_limit)
                result,commands,_,_=self.trial('bench',port=port,overrides={'power':1.0},sign=-1)
                if (bench_limit or combined_limit)<1:
                    self.assertIn('ESP32 supports up to 50% bench motor power',result['error'])
                    self.assertFalse(any(cmd.startswith('BENCH') for cmd in commands))
                else:
                    self.assertEqual(result['status'],'completed')
                    self.assertEqual(result['max_motor_effort'],1.0)
                    self.assertEqual([pulse['reported'] for pulse in result['motor_pulses']],[-1.0]*5)
                    self.assertIn('BENCH VL -1.000 900',commands)
                self.assertEqual(commands[-1],'STOP')

    def test_motors_off_log(self):
        result,commands,_,_=self.trial('log')
        self.assertEqual(result['status'],'completed')
        self.assertGreater(result['log_samples'],200)
        self.assertFalse(any(cmd.startswith(('ARM','DRIVE')) for cmd in commands))

    def test_continuous_runs_past_timed_limit_and_stops_on_surfacing(self):
        port=SuitePort(Clock(),'continuous')
        port.positive_command_deepens=False
        result,commands,elapsed,_=self.trial('continuous',port=port)
        self.assertGreater(elapsed,235)
        self.assertEqual(result['end_reason'],'surfaced')
        self.assertGreater(result['hold_samples'],1000)
        self.assertNotIn('direction_checks_m',result)
        self.assertEqual(commands.count('ARM LIVE'),1)
        self.assertEqual(commands[-1],'STOP')

    def test_travel_requires_direction(self):
        result,commands,_,_=self.trial('dive')
        self.assertIn('verified polarity',result['error'])
        self.assertNotIn('ARM',commands)

    def test_rise_and_dive_send_opposite_bounded_outputs(self):
        for mode,target,sign in [('rise',.08,-1),('dive',.38,1)]:
            with self.subTest(mode=mode):
                result,commands,_,_=self.trial(mode,known_direction=True)
                self.assertEqual(result['status'],'completed')
                self.assertEqual(result['target_m'],target)
                self.assertEqual(result['travel_stop'],'marked depth')
                self.assertIn(f'DRIVE {sign*.5:.4f} {sign*.5:.4f}',commands)

    def test_autonomous_hold_and_ascent_at_the_selected_cap(self):
        class TimedPort(SuitePort):
            def __init__(self, wet_limit):
                super().__init__(Clock(),'hold_ascent',wet_limit)
                self.writes=[]
            def write(self, data):
                self.writes.append((self.c.now,data.decode().strip()))
                super().write(data)

        for power,wet_limit in ((.31,None),(1.0,1.0)):
            with self.subTest(power=power):
                port=TimedPort(wet_limit)
                port.positive_command_deepens=False
                result,commands,_,events=self.trial('hold_ascent',port=port,overrides={'power':power})
                times={event['event']:event['t'] for event in events}
                arm_time=next(t for t,command in port.writes if command=='ARM')
                self.assertAlmostEqual(arm_time-times['immersion_confirmed'],12,delta=.06)
                self.assertAlmostEqual(times['ascent_started']-times['hold_started'],10,delta=.03)
                self.assertNotIn('direction_pulse',times)
                self.assertEqual(result['direction_source'],'installed_motor_polarity')
                ascent=[(t,cmd) for t,cmd in port.writes if t>=times['ascent_started'] and
                        cmd.startswith(('DRIVE','STOP'))]
                drives=ascent[:-2]
                self.assertGreater(len(drives),30)
                self.assertTrue(all(cmd==f'DRIVE {power:.4f} {power:.4f}' for _,cmd in drives))
                self.assertTrue(all(cmd=='STOP' for _,cmd in ascent[-2:]))
                self.assertAlmostEqual(ascent[-2][0]-drives[0][0],5,delta=.03)
                self.assertEqual(commands.count('ARM'),1)
                self.assertNotIn('ARM LIVE',commands)
                self.assertEqual(result['status'],'completed')
                self.assertEqual(result['end_reason'],'ascent_time_limit')
                self.assertTrue(result['stop_verified'])

    def test_full_power_requires_matching_firmware_before_arming(self):
        result,commands,_,_=self.trial('hold_ascent',overrides={'power':1.0})
        self.assertIn('ESP32 supports up to 50%',result['error'])
        self.assertFalse(any(cmd.startswith(('ARM','DRIVE','ZERO')) for cmd in commands))

    def test_lost_stop_message_still_aborts_on_idle_telemetry(self):
        class SilentDisarm(SuitePort):
            def readline(self, size=256):
                if self.wet and self.u:
                    self.wet=False
                    self.u=0
                return super().readline(size)

        result,commands,_,events=self.trial('hold_ascent',port=SilentDisarm(Clock(),'hold_ascent'))
        self.assertIn('left wet mode',result['error'])
        self.assertEqual(commands.count('ARM'),1)
        self.assertNotIn('ascent_started',[e['event'] for e in events])
        self.assertEqual(commands[-1],'STOP')

    def test_final_check_requires_idle_mode_and_all_five_outputs_off(self):
        class BadSnapshot(SuitePort):
            def write(self, data):
                super().write(data)
                if data.startswith(b'SNAP '):
                    tag=data.decode().split()[1]
                    self.queue[-1]=f'@{tag} {self.reply}'

        for reply in ('1 0 0 0 0 0','0 1 0 0 0 0','0 0 0 0 0 -1'):
            with self.subTest(reply=reply):
                port=BadSnapshot(Clock(),'hold_ascent')
                port.reply=reply
                result,commands,_,_=self.trial('hold_ascent',port=port)
                self.assertIn('all five motors',result['error'])
                self.assertNotIn('stop_verified',result)
                self.assertEqual(commands[-1],'STOP')

    def test_firmware_fault_during_clearance_prevents_arm(self):
        class ClearanceFault(SuitePort):
            injected=False
            def readline(self, size=256):
                if self.c.now>48 and not self.injected:
                    self.queue.append('# STOP Bar30 failure')
                    self.injected=True
                return super().readline(size)

        result,commands,_,_=self.trial('hold_ascent',port=ClearanceFault(Clock(),'hold_ascent'))
        self.assertIn('Bar30 failure',result['error'])
        self.assertFalse(any(cmd.startswith(('ARM','DRIVE')) for cmd in commands))

    def test_lost_usb_telemetry_during_ascent_aborts_without_rearming(self):
        class LostTelemetry(SuitePort):
            dropping=False
            def write(self, data):
                if data.startswith(b'DRIVE ') and float(data.split()[1])>0:
                    self.dropping=True
                super().write(data)
            def readline(self, size=256):
                frame=super().readline(size)
                return b'' if self.dropping else frame

        port=LostTelemetry(Clock(),'hold_ascent')
        port.positive_command_deepens=False
        result,commands,_,events=self.trial('hold_ascent',port=port)
        self.assertIn('ascent_started',[e['event'] for e in events])
        self.assertIn('Telemetry stale',result['error'])
        self.assertLess(result['ascent_elapsed_s'],.5)
        self.assertEqual(commands.count('ARM'),1)
        self.assertEqual(commands[-1],'STOP')

    def test_autonomous_launch_requires_immersion_and_safe_release(self):
        class BriefImmersion(SuitePort):
            def readline(self, size=256):
                frame=super().readline(size)
                if self.c.now>45 and frame[:1].isdigit():
                    fields=frame.decode().rstrip().split(',')
                    fields[3]='0'
                    return (','.join(fields)+'\n').encode()
                return frame

        dry=SuitePort(Clock(),'hold_ascent')
        dry.mode='dry'
        for port,message in ((dry,'No sustained immersion'),
                             (BriefImmersion(Clock(),'hold_ascent'),'before settling')):
            with self.subTest(message=message):
                result,commands,_,_=self.trial('hold_ascent',port=port)
                self.assertIn(message,result['error'])
                self.assertFalse(any(cmd.startswith(('ARM','DRIVE')) for cmd in commands))

    def test_hold_ascent_disarms_early_on_firmware_surface_stop(self):
        class SurfacePort(SuitePort):
            def __init__(self):
                super().__init__(Clock(),'hold_ascent')
                self.surfaced=False
                self.positive_command_deepens=False
            def readline(self, size=256):
                if self.u>0 and self.d<=.015 and not self.surfaced:
                    self.surfaced=True
                    self.u=0
                    self.queue.append('# STOP surfaced')
                return super().readline(size)

        result,commands,_,_=self.trial('hold_ascent',port=SurfacePort())
        self.assertEqual(result['status'],'completed')
        self.assertEqual((result['end_reason'],result['end_phase']),('surfaced','final_ascent'))
        self.assertLess(result['ascent_elapsed_s'],5)
        self.assertTrue(result['stop_verified'])
        self.assertEqual(commands.count('ARM'),1)

    def test_direction_checks_the_board_limit_before_launch(self):
        result,commands,_,_=self.trial('direction',overrides={'power':.80})
        self.assertIn('ESP32 supports up to 50% wet motor power',result['error'])
        self.assertFalse(any(cmd.startswith(('ARM','DRIVE','ZERO')) for cmd in commands))

if __name__=='__main__':
    unittest.main()
