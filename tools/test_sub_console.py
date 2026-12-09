"""Check the per-run controls and the sensor-only command path."""
import contextlib
import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from test_class_suite import SETTINGS, SuitePort
from test_water_test import Clock
import water_test as w
from water_panel.server import options_for, telemetry

class ConsoleTests(unittest.TestCase):
    def test_form_parameters(self):
        self.assertEqual(options_for('hold',{'power':['31'],'depth':['28'],'duration':['12']}),
                         ['--power-pct','31','--depth-cm','28','--duration-s','12'])
        for field, value in [('power','51'),('depth','0'),('duration','999'),('power','-1')]:
            with self.subTest(field=field,value=value), self.assertRaises(ValueError):
                options_for('hold',{field:[value]})
        self.assertIsNone(telemetry(['1','sensor_live','0','0','0','0','100','nan','20','nan','0','0','0','0']))
        self.assertEqual(telemetry(['1','sensor_live','0','0','0','0','100','1033','20','0.2','1','0','0','0'])['depth_cm'],20)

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
        port=SuitePort(clock,'hold')
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            base=Path(tmp)
            saved=base/'run-20261209T000000Z'
            saved.mkdir()
            (saved/'summary.json').write_text(json.dumps({
                'test':'direction','status':'completed','positive_command_deepens':True,
                'motor_direction':SETTINGS['motor_direction']}))
            with patch.object(w,'time',clock), patch.dict(sys.modules,{'serial':types.SimpleNamespace(Serial=lambda *a,**kw:port)}):
                run=w.Experiment('fake',base/'run',True,'hold',SETTINGS,
                                 overrides={'depth_cm':28,'duration_s':12,'power':.30})
                run.begin()
                run.finish()
                lines=[json.loads(line) for line in (run.out/'events.jsonl').read_text().splitlines()]
            hold=next(e for e in lines if e['event']=='hold_started')
            self.assertEqual((hold['target_m'],hold['duration_s']),(.28,12))
            drive=[float(v) for cmd in port.commands if cmd.startswith('DRIVE ') for v in cmd.split()[1:]]
            self.assertTrue(any(abs(v)==.30 for v in drive))
            self.assertTrue(all(abs(v)<=.30 for v in drive))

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
