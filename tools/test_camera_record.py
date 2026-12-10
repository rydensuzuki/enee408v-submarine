"""Exercise camera launch gates and seekable playback without a physical device."""
import http.client
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from water_panel.server import Handler, Panel, options_for

TOOLS = Path(__file__).resolve().parent


class CameraTests(unittest.TestCase):
    def test_camera_failure_precedes_water_runner(self):
        # Force a missing camera stack even on machines with a camera installed.
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            (base/'picamera2.py').write_text("raise ImportError('no test camera')\n")
            (base/'av.py').touch()
            (base/'libcamera.py').write_text('controls=None\n')
            (base/'serial.py').write_text("def Serial(**kwargs):\n    raise AssertionError('opened serial')\n")
            run = base/'wet'
            proc = subprocess.run([sys.executable, str(TOOLS/'water_test.py'), '--record-camera',
                                   '--run','--test','hold_ascent','--confirm-zero-in-air',
                                   '--settings',str(TOOLS/'water_test_settings.json'),'--output',str(run)],
                                  env={**os.environ,'PYTHONPATH':folder},capture_output=True,timeout=10)
            self.assertNotEqual(proc.returncode,0)
            self.assertIn('no test camera',json.loads((run/'camera.json').read_text())['error'])
            self.assertNotIn(b'opened serial',proc.stderr)
            self.assertFalse((run/'serial.log').exists())
            self.assertEqual(json.loads((run/'summary.json').read_text())['status'],'aborted')

    def test_optional_launches(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder)
            panel=Panel(base,base/'no-usb')
            with patch('water_panel.server.subprocess.Popen') as launch:
                panel.launch(True,'camera')
                args=launch.call_args.args[0]
                self.assertEqual(Path(args[1]).name,'camera_record.py')
                self.assertEqual(args[-1],'--dry')
                self.assertNotIn('--port',args)
                panel.port.touch()
                panel.settings.touch()
                for test,record in [('hold_ascent',False),('camera_hold',True)]:
                    panel.launch(True,test,options=options_for(test,{'power':['32']}))
                    args=launch.call_args.args[0]
                    self.assertEqual(args[args.index('--test')+1],'hold_ascent')
                    self.assertEqual(args[args.index('--power-pct')+1],'32')
                    self.assertEqual('--record-camera' in args,record)
                    self.assertIn('--confirm-zero-in-air',args)
                    self.assertTrue(launch.call_args.kwargs['start_new_session'])

    def test_reconnected_panel_serves_run_and_video_ranges(self):
        name='run-20261210T181000.000000Z'
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder)
            run=base/'results'/name
            run.mkdir(parents=True)
            (run/'camera.mp4').write_bytes(b'0123456789')
            (run/'camera.json').write_text('{"status":"saved","first_frame_monotonic":100}')
            (run/'configuration.json').write_text('{"start_monotonic":103}')
            with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
                server.panel=Panel(base,base/'no-usb')
                self.assertEqual(server.panel.result(run)['camera']['runner_start_in_video_s'],3)
                thread=threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                try:
                    for requested,status,content in [('bytes=0-1',206,b'01'),('bytes=5-',206,b'56789'),
                                                     ('bytes=-3',206,b'789'),('bytes=10-',416,b''),
                                                     (None,200,b'0123456789')]:
                        with self.subTest(requested=requested):
                            link=http.client.HTTPConnection(*server.server_address,timeout=3)
                            link.request('GET','/camera.mp4?run='+name,
                                         headers={'Range':requested} if requested else {})
                            response=link.getresponse()
                            self.assertEqual(response.status,status)
                            self.assertEqual(response.read(),content)
                            link.close()
                finally:
                    server.shutdown()
                    thread.join()


if __name__=='__main__':
    unittest.main()
