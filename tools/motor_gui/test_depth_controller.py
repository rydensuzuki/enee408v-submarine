"""Protocol tests with fake serial; no attached motors or sensor required."""
import time
import unittest
from depth_controller import DepthController

class Device:
    def __init__(self,*a,**kw): self.sent=[]
    def write(self,b): self.sent.append(b.decode().strip())
    def close(self): pass

class Tests(unittest.TestCase):
    def setUp(self):
        self.c=DepthController(Device)
        self.c.shutdown.set(); self.c.reader.join(timeout=1)
        self.c.connect('/dev/ttyUSB0')
        self.c._line('# armed=0 mode=0 valid=0 zeroed=0 depth=nan limit=0.40 max_depth=0.60')
    def tearDown(self): self.c.close()
    def fresh(self):
        self.c._line('# ZERO COMPLETE')
        self.c._line('1000,1032.0,20.0,0.19,1,0,0,0,0')
        self.c.heartbeat()
    def test_acknowledged_pulse(self):
        self.fresh()
        self.c.depth_action(dict(action='pulse',effort=.1,duration=1000,setup_confirmed=True))
        self.assertEqual(self.c.device.sent[-1],'ARM')
        self.c._line('# STOP rearm')
        self.assertEqual(self.c.phase,'arming')
        self.c._line('# ARMED')
        self.assertEqual(self.c.device.sent[-1],'PULSE 0.1000 1000')
        self.c._line('# TEST START'); self.assertEqual(self.c.phase,'running')
        self.c._line('# STOP deadline'); self.assertEqual(self.c.phase,'stopping')
        self.c._line('# armed=0 mode=0 valid=1 zeroed=1 depth=0.19 limit=0.40 max_depth=0.60')
        self.assertEqual(self.c.phase,'ready')
    def test_zero_requires_confirmation_and_completion(self):
        with self.assertRaises(ValueError): self.c.depth_action(dict(action='zero'))
        self.c.depth_action(dict(action='zero',air_confirmed=True))
        self.c._line('# STOP ZERO'); self.assertEqual(self.c.phase,'zeroing')
        self.c._line('# ZERO COMPLETE'); self.assertTrue(self.c.zeroed)
    def test_invalid_and_unzeroed_commands_send_nothing(self):
        before=list(self.c.device.sent)
        with self.assertRaises(ValueError): self.c.depth_action(dict(action='pulse',effort=.1,duration=1000,setup_confirmed=True))
        self.assertEqual(before,self.c.device.sent)
        self.fresh()
        for effort in [float('nan'),float('inf'),True,.41]:
            with self.assertRaises(ValueError): self.c.depth_action(dict(action='pulse',effort=effort,duration=1000,setup_confirmed=True))
    def test_timeout_cancels_pending_start(self):
        self.fresh(); self.c.depth_action(dict(action='hold',depth=.25,kp=.5,ki=0,duration=10000,setup_confirmed=True))
        self.c._tick(time.monotonic()+3)
        self.assertEqual(self.c.phase,'fault')
        self.c._line('# ARMED')
        self.assertNotIn('HOLD 0.2500 0.5000 0.0000 10000',self.c.device.sent)
    def test_stop_cancels_pending_and_nulls_invalid_csv(self):
        self.fresh();self.c.depth_action(dict(action='pulse',effort=.1,duration=1000,setup_confirmed=True))
        self.c.stop();self.c._line('# ARMED');self.assertEqual(self.c.phase,'stopping')
        self.c._line('1100,nan,nan,nan,0,0,0,0,0')
        self.assertIsNone(self.c.snapshot()['telemetry']['depth_m'])
    def test_old_firmware_not_accepted(self):
        self.c.capable=False; self.c.phase='syncing'
        self.c._line('# armed=0 active=0 limit=0.30')
        self.assertFalse(self.c.capable); self.assertEqual(self.c.phase,'syncing')
    def test_ranges_do_not_replace_pressure_depth_or_fault_motion(self):
        self.fresh(); depth=self.c.telemetry['depth_m']
        self.c._line('# RANGE,1234,FRONT,1953,1,OK')
        self.assertTrue(self.c.snapshot()['ranges']['FRONT']['valid'])
        self.assertEqual(self.c.telemetry['depth_m'],depth)
        self.c.ranges['FRONT']['received_at']-=2
        self.assertFalse(self.c.snapshot()['ranges']['FRONT']['valid'])
        self.c._line('# RANGE,1400,SIDE,0,0,TIMEOUT')
        self.assertFalse(self.c.snapshot()['ranges']['SIDE']['valid'])
        self.assertEqual(self.c.phase,'ready')
        self.c._line('# RANGE,1500,REAR,9999,1,OK')
        self.assertNotIn('REAR',self.c.ranges)

    def test_requested_forty_percent_cap(self):
        for effort in (.4, -.4):
            self.c.phase='ready'; self.fresh()
            self.c.depth_action(dict(action='pulse',effort=effort,duration=1000,setup_confirmed=True))
            self.c._line('# ARMED')
            self.assertEqual(self.c.device.sent[-1],f'PULSE {effort:.4f} 1000')
        self.c.phase='ready'; self.fresh(); self.c.limit=.2
        with self.assertRaises(ValueError):
            self.c.depth_action(dict(action='pulse',effort=.4,duration=1000,setup_confirmed=True))

    def test_trigger_and_hold(self):
        for data,expected in [(dict(action='trigger',direction='ABOVE',depth=.25,effort=-.1,pulse_duration=800,duration=10000),'TRIGGER ABOVE 0.2500 -0.1000 800 10000'),(dict(action='hold',depth=.25,kp=.5,ki=.02,duration=10000),'HOLD 0.2500 0.5000 0.0200 10000')]:
            self.c.phase='ready';self.fresh();self.c.depth_action(dict(data,setup_confirmed=True));self.c._line('# ARMED');self.assertEqual(self.c.device.sent[-1],expected)

if __name__=='__main__': unittest.main()
