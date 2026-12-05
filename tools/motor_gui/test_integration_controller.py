import json
import time
import unittest
from integration_controller import IntegrationController
from test_depth_controller import Device


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.c=IntegrationController(Device)
        self.c.shutdown.set(); self.c.reader.join(timeout=1)
        self.c.connect('/dev/ttyUSB0')
        self.c._line('# CAP INTEGRATION1 lease_ms=1000')
        self.c._line('# armed=0 mode=0 valid=0 zeroed=0 depth=nan limit=0.40 max_depth=0.60')
    def tearDown(self): self.c.close()
    def fresh(self):
        self.c._line('# ZERO COMPLETE')
        self.c._line('1000,1032.0,20.0,0.19,1,0,0,0,0')
        self.c._line(json.dumps(dict(device_ms=1000,acceleration=[0,0,9.80665],gyro=[0,0,0],magnetic=[1,2,3],temperature=23)))
        self.c.heartbeat()
    def test_motor_ack_and_telemetry(self):
        self.fresh()
        self.c.depth_action(dict(action='motor',motor='LAT',effort=-.3,duration=1000,setup_confirmed=True))
        self.assertEqual(self.c.device.sent[-1],'ARM')
        self.c._line('# ARMED'); self.assertEqual(self.c.device.sent[-1],'MOTOR LAT -0.3000 1000')
        self.c._line('# TEST START'); self.assertEqual(self.c.phase,'running')
        self.c._line('# OUTPUTS 0 0 0 0 -0.3')
        s=self.c.snapshot(); self.assertEqual(s['actual']['LAT'],-.3)
        self.assertEqual(s['profile'],'integration'); self.assertIsNotNone(s['imu']['orientation'])
        self.c._tick(time.monotonic()+.21);self.assertEqual(self.c.device.sent[-1],'PING')
    def test_old_firmware_and_stale_imu_rejected(self):
        self.fresh(); self.c.integration_capable=False
        data=dict(action='motor',motor='HL',effort=.1,duration=1000,setup_confirmed=True)
        with self.assertRaises(ValueError): self.c.depth_action(data)
        self.c.integration_capable=True; self.c.imu_received-=1
        with self.assertRaises(ValueError): self.c.depth_action(data)
        self.assertNotIn('ARM',self.c.device.sent)
    def test_imu_fault_stops_and_browser_loss_retires_lease(self):
        self.fresh(); self.c.depth_action(dict(action='hold',depth=.2,kp=.5,ki=0,duration=10000,setup_confirmed=True))
        self.c._line('# ARMED'); self.c._line('# TEST START')
        self.c._line('{"error":"I2C failed"}')
        self.assertEqual(self.c.phase,'fault'); self.assertEqual(self.c.device.sent[-1],'STOP')
        self.assertIsNone(self.c.imu)
        before=self.c.device.sent.count('PING');self.c.last_browser-=3
        self.c._tick(time.monotonic());self.assertEqual(before,self.c.device.sent.count('PING'))
    def test_invalid_imu_does_not_refresh_timestamp(self):
        self.fresh(); old=self.c.imu_received
        self.c._line('{"device_ms":1001,"acceleration":[0,0,NaN],"gyro":[0,0,0],"magnetic":[1,2,3],"temperature":23}')
        self.assertEqual(old,self.c.imu_received)
    def test_reset_clears_orientation(self):
        self.fresh();self.c._line('# HEAVE: reboot')
        self.assertIsNone(self.c.imu);self.assertEqual(self.c.phase,'syncing')

if __name__=='__main__': unittest.main()
