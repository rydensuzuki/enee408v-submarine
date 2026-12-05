import tempfile
import unittest
from unittest.mock import patch
from autonomous_checkout import AutonomousCheckout

class Controller:
    import threading
    lock=threading.RLock()
    def snapshot(self):
        return dict(profile='integration',phase='ready',integration_capable=True,connected=True,imu_age_ms=0,depth_age_ms=0,telemetry={'valid':1,'mode':0},actual={'HL':0},imu={'device_ms':1})

class Tests(unittest.TestCase):
    def test_requires_power_confirmation(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError): AutonomousCheckout(d).start(Controller(),False)
    def test_completes_and_persists_without_browser(self):
        with tempfile.TemporaryDirectory() as d:
            job=AutonomousCheckout(d)
            with patch('autonomous_checkout.threading.Thread'):
                job.start(Controller(),True)
            clock=[0]
            def tick(): clock[0]+=1; return clock[0]
            with patch('autonomous_checkout.time.monotonic',side_effect=tick),patch.object(job.cancel,'wait',return_value=False):
                job.run(Controller())
            self.assertEqual(job.snapshot()['status'],'completed')
            self.assertGreater(job.snapshot()['valid_rows'],0)
            self.assertEqual(AutonomousCheckout(d).snapshot()['run_id'],job.snapshot()['run_id'])
    def test_cancel_preserves_failed_result(self):
        with tempfile.TemporaryDirectory() as d:
            job=AutonomousCheckout(d)
            with patch('autonomous_checkout.threading.Thread'): job.start(Controller(),True)
            job.cancel.set(); job.run(Controller())
            self.assertEqual(job.snapshot()['status'],'failed')
    def test_sensor_loss_fails(self):
        with tempfile.TemporaryDirectory() as d:
            job=AutonomousCheckout(d); c=Controller()
            with patch('autonomous_checkout.threading.Thread'): job.start(c,True)
            c.snapshot=lambda: dict(connected=False)
            clock=[0]
            def tick(): clock[0]+=1; return clock[0]
            with patch('autonomous_checkout.time.monotonic',side_effect=tick),patch.object(job.cancel,'wait',return_value=False): job.run(c)
            self.assertEqual(job.snapshot()['status'],'failed')
if __name__=='__main__': unittest.main()
