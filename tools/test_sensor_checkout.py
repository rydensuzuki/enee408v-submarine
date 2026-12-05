import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
import sensor_checkout as app

class Tests(unittest.TestCase):
    def test_validation(self):
        self.assertIsNone(app.classify({'device_ms':1,'accel_raw':[0,0,float('nan')],'gyro_raw':[0,0,0]}))
        self.assertIsNone(app.classify({'sensor':'bar30','device_ms':1,'pressure_mbar':True,'temperature_c':20}))

    def run_case(self, missing=False, error=False):
        tick=[0.0]; emitted=[0]
        def now(): tick[0]+=.02; return tick[0]
        class Serial:
            baudrate=9600
            def __init__(self,*a,**kw): pass
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def reset_input_buffer(self): pass
            def write(self,*args): raise AssertionError('Sensor logger must never write commands')
            def read(self,n):
                emitted[0]+=100
                rows=[dict(device_ms=emitted[0],accel_raw=[0,0,256],gyro_raw=[0,0,0])]
                if not missing: rows.append(dict(device_ms=emitted[0],sensor='bar30',pressure_mbar=1013,temperature_c=20))
                if error: rows.append({'error':'injected failure'})
                return ('\n'.join(json.dumps(r) for r in rows)+'\n').encode()
        with tempfile.TemporaryDirectory() as d:
            with patch.dict(sys.modules,serial=types.SimpleNamespace(Serial=Serial)),patch.object(sys,'argv',['sensor_checkout','--port','fake','--seconds','5','--output',d]),patch.object(app.time,'monotonic',side_effect=now),contextlib.redirect_stdout(io.StringIO()):
                code=app.main()
            summary=json.loads(next(Path(d).glob('*/summary.json')).read_text())
            return code,summary

    def test_passing_recording_never_writes_commands(self):
        code,s=self.run_case();self.assertEqual(code,0);self.assertEqual(s['status'],'passed');self.assertGreater(s['counts']['bar30'],0)
    def test_missing_stream_fails(self):
        code,s=self.run_case(missing=True);self.assertEqual(code,1);self.assertIn('stale',s['detail'])
    def test_reported_sensor_error_fails(self):
        code,s=self.run_case(error=True);self.assertEqual(code,1);self.assertGreater(s['sensor_errors'],0)

if __name__=='__main__':unittest.main()
