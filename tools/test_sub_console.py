"""Check the per-run controls and the sensor-only command path."""
import contextlib
import csv
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import types
import unittest
from unittest.mock import patch

from test_class_suite import SETTINGS, SuitePort
from test_water_test import Clock
import water_test as w
from water_panel.server import Panel, options_for, telemetry

class ConsoleTests(unittest.TestCase):
    def test_form_parameters(self):
        self.assertEqual(options_for('hold',{'power':['31'],'depth':['28'],'duration':['12']}),
                         ['--power-pct','31','--depth-cm','28','--duration-s','12'])
        self.assertEqual(options_for('hold_ascent',{'power':['100'],'depth':['28'],'duration':['12']}),
                         ['--power-pct','100','--depth-cm','28'])
        self.assertEqual(options_for('bench',{'power':['100'],'max_power':['100'],'pulse':['3000'],'max_pulse':['3000']}),
                         ['--power-pct','100','--pulse-ms','3000','--bench-limit-power','100','--bench-limit-ms','3000'])
        self.assertEqual(options_for('bench',{'power':['80']}),['--power-pct','80'])
        for query in ({'power':['80'],'max_power':['60']}, {'power':['101'],'max_power':['100']}, {'pulse':['3001']}):
            with self.subTest(query=query), self.assertRaises(ValueError):
                options_for('bench',query)
        for field, value in [('power','101'),('depth','0'),('duration','999'),('power','-1')]:
            with self.subTest(field=field,value=value), self.assertRaises(ValueError):
                options_for('hold',{field:[value]})
        self.assertIsNone(telemetry(['1','sensor_live','0','0','0','0','100','nan','20','nan','0','0','0','0']))
        self.assertEqual(telemetry(['1','sensor_live','0','0','0','0','100','1033','20','0.2','1','0','0','0'])['depth_cm'],20)

    def test_hold_ascent_launches_a_detached_pi_job(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            (base/'test-settings.json').touch()
            device=base/'fake-esp32'
            device.touch()
            panel=Panel(base,device)
            with patch('water_panel.server.subprocess.Popen') as launch:
                panel.launch(True,'hold_ascent',options=options_for('hold_ascent',{'power':['31']}))
            args,kwargs=launch.call_args
            self.assertEqual(args[0][-6:],['--run','--test','hold_ascent','--confirm-zero-in-air','--power-pct','31'])
            self.assertTrue(kwargs['start_new_session'])
            self.assertEqual(kwargs['stdin'],subprocess.DEVNULL)

    def test_hold_finishes_after_launch_session_hangs_up_before_immersion(self):
        # Use the normal panel launcher, runner CLI and files in separate OS sessions.
        # Only the serial device and experiment clock are simulated.
        tools=Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            current=base/'current'
            current.mkdir()
            (base/'test-settings.json').write_text(json.dumps(SETTINGS))
            (base/'device').touch()
            (current/'water_test.py').write_text(textwrap.dedent('''\
                import sys, time, types
                from pathlib import Path
                sys.path.pop(0)
                from test_class_suite import SuitePort
                from test_water_test import Clock
                import water_test as runner

                base=Path.cwd()
                class Device(SuitePort):
                    def readline(self, size=256):
                        if self.c.now>=40 and not (base/'immersed').exists():
                            (base/'dry').touch()
                            deadline=time.monotonic()+5
                            while not (base/'immersed').exists():
                                if time.monotonic()>deadline:
                                    raise RuntimeError('Timed out waiting for simulated immersion')
                                time.sleep(.01)
                        return super().readline(size)

                clock=Clock()
                port=Device(clock,'hold_ascent')
                runner.time=clock
                sys.modules['serial']=types.SimpleNamespace(Serial=lambda **kwargs:port)
                runner.main()
                '''))
            launcher=textwrap.dedent('''\
                import signal
                from pathlib import Path
                from water_panel.server import Panel
                base=Path.cwd()
                panel=Panel(base,base/'device')
                panel.launch(True,'hold_ascent')
                signal.pause()
                ''')
            def wait_for(path):
                deadline=time.monotonic()+5
                while not path.exists() and time.monotonic()<deadline:
                    time.sleep(.01)
                self.assertTrue(path.exists(),path)

            with subprocess.Popen([sys.executable,'-c',launcher],cwd=base,
                                  env={**os.environ,'PYTHONPATH':str(tools)},
                                  start_new_session=True) as parent:
                try:
                    wait_for(base/'dry')
                    run,=list((base/'results').glob('run-*/events.jsonl'))
                    self.assertIn('AIR ZERO COMPLETE',run.read_text())
                    self.assertNotIn('immersion_confirmed',run.read_text())
                    os.killpg(parent.pid,signal.SIGHUP)
                    self.assertEqual(parent.wait(timeout=2),-signal.SIGHUP)
                    (base/'immersed').touch()
                    wait_for(run.parent/'summary.json')
                    # The runner flushes logs and releases its lock before we read the result.
                    panel=Panel(base,base/'device')
                    deadline=time.monotonic()+2
                    while panel.serial_busy() and time.monotonic()<deadline:
                        time.sleep(.01)
                    self.assertFalse(panel.serial_busy())
                    result=panel.result(run.parent)['summary']
                    self.assertEqual(result['status'],'completed')
                    self.assertEqual(result['end_reason'],'ascent_time_limit')
                    self.assertTrue(result['stop_verified'])
                    events=[json.loads(line) for line in run.read_text().splitlines()]
                    self.assertEqual(sum(e.get('command')=='ARM' for e in events),1)
                finally:
                    parent.terminate()

    def test_bench_pwm_trace_and_weight_metadata(self):
        clock=Clock()
        port=SuitePort(clock,'bench')
        meta={'label':'Ballast B','ballast_g':80.5,'vehicle_mass_g':2200,'notes':'moved aft'}
        self.assertEqual(options_for('bench',{'ballast':['80.5'],'label':['Ballast B']}),
                         ['--ballast-g','80.5','--label=Ballast B'])
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), \
                patch.object(w,'time',clock), patch.dict(sys.modules,{'serial':types.SimpleNamespace(Serial=lambda *a,**kw:port)}):
            run=w.Experiment('fake',Path(tmp)/'run',True,'bench',SETTINGS,motor='VL',metadata=meta)
            run.begin()
            run.finish()
            self.assertEqual(run.summary['configuration'],meta)
            self.assertTrue(run.same_configuration({'label':'Ballast B','ballast_g':80.5,'vehicle_mass_g':2200}))
            self.assertFalse(run.same_configuration({**meta,'ballast_g':100}))
            with (run.out/'samples.csv').open() as f:
                rows=list(csv.DictReader(f))
            powered=[row for row in rows if row['phase']=='bench_VL' and float(row['vl'])>0]
            self.assertGreaterEqual(len(powered),5)
            self.assertTrue(all(float(row['cmd_vl'])==.25 and row['output_source']=='motor_snapshot'
                                and row['ballast_g']=='80.5' for row in powered))
            self.assertEqual(json.loads((run.out/'configuration.json').read_text())['configuration'],meta)

    def test_extra_wet_channels_and_observed_speed(self):
        clock=Clock()
        class AllOutputs(SuitePort):
            def readline(self, size=256):
                frame=super().readline(size)
                if frame and frame[:1].isdigit():
                    frame=frame.rstrip()+b',0.000,0.000,0.000\n'
                return frame
        port=AllOutputs(clock,'log')
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), \
                patch.object(w,'time',clock), patch.dict(sys.modules,{'serial':types.SimpleNamespace(Serial=lambda *a,**kw:port)}):
            run=w.Experiment('fake',Path(tmp)/'run',True,'log',SETTINGS)
            run.begin()
            run.finish()
            with (run.out/'samples.csv').open() as f:
                rows=list(csv.DictReader(f))
            self.assertTrue(all(float(row['hl'])==0 for row in rows))
            self.assertTrue(any(row['observed_velocity_m_s'] for row in rows if row['valid']=='1'))

    def test_custom_hold_commands_respect_selected_cap(self):
        clock=Clock()
        port=SuitePort(clock,'hold',wet_limit=1.0)
        port.positive_command_deepens=False
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            base=Path(tmp)
            with patch.object(w,'time',clock), patch.dict(sys.modules,{'serial':types.SimpleNamespace(Serial=lambda *a,**kw:port)}):
                run=w.Experiment('fake',base/'run',True,'hold',SETTINGS,
                                 overrides={'depth_cm':28,'duration_s':12,'power':.80})
                run.begin()
                run.finish()
                lines=[json.loads(line) for line in (run.out/'events.jsonl').read_text().splitlines()]
            hold=next(e for e in lines if e['event']=='hold_started')
            self.assertEqual((hold['target_m'],hold['duration_s']),(.28,12))
            self.assertFalse(any(e['event']=='direction_pulse' for e in lines))
            drive=[float(v) for cmd in port.commands if cmd.startswith('DRIVE ') for v in cmd.split()[1:]]
            self.assertEqual(next(v for v in drive if v),-.80)
            self.assertTrue(all(abs(v)<=.80 for v in drive))

    def test_sensor_zero_does_not_arm(self):
        clock=Clock()
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            output=Path(tmp)/'run'
            class Sensor(SuitePort):
                requested=False
                def readline(self, size=256):
                    if 6.4<clock.now and not self.requested:
                        self.requested=True
                        (output/'zero.request').touch()
                    if clock.now>7.7:
                        raise w.Abort('simulated end of live readings')
                    return super().readline(size)
            port=Sensor(clock,'sensors')
            with patch.object(w,'time',clock), patch.dict(sys.modules,{'serial':types.SimpleNamespace(Serial=lambda *a,**kw:port)}):
                run=w.Experiment('fake',output,True,'sensors',SETTINGS)
                with self.assertRaisesRegex(w.Abort,'simulated end'):
                    run.begin()
                run.finish()
            self.assertIn('ZERO',port.commands)
            self.assertFalse(any(command.startswith(('ARM','DRIVE','BENCH')) for command in port.commands))
            self.assertEqual(port.commands[-1],'STOP')

if __name__=='__main__':
    unittest.main()
