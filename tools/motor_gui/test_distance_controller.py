import time
import unittest
from distance_controller import DistanceController
class Device:
 def __init__(self,*a,**k):self.sent=[]
 def write(self,b):self.sent.append(b.decode().strip())
 def close(self):pass
class Tests(unittest.TestCase):
 def setUp(self):
  self.c=DistanceController(Device);self.c.shutdown.set();self.c.reader.join(1)
  self.c.connect('/dev/ttyUSB0');self.c._line('# DISTANCE1 armed=0 mode=0 valid=1 limit=0.40 lease_ms=750')
 def tearDown(self):self.c.close()
 def fresh(self):
  self.c._line('1000,300,1,0,0,0,0,0,0,0');self.c.heartbeat()
 def data(self,**kw):return dict(action='map',motor='HEAVE',duration=10000,near=100,far=500,near_effort=0,far_effort=.2,setup_confirmed=True,**kw)
 def test_acknowledged_mapping(self):
  self.fresh();self.c.distance_action(self.data());self.assertEqual(self.c.device.sent[-1],'ARM')
  self.c._line('# STOP rearm');self.assertEqual(self.c.phase,'arming')
  self.c._line('# ARMED');self.assertEqual(self.c.device.sent[-1],'MAP HEAVE 100.00 500.00 0.0000 0.2000 10000')
  self.c._line('# TEST START');self.assertEqual(self.c.phase,'running')
  self.c.last_ping=time.monotonic()-.25;self.c._tick(time.monotonic());self.assertIn('PING',self.c.device.sent)
  self.c._line('# STOP range timeout');self.c._line('# DISTANCE1 armed=0 mode=0 valid=0 limit=0.40 lease_ms=750');self.assertEqual(self.c.phase,'ready')
 def test_invalid_ranges_and_rejected_inputs_send_nothing(self):
  before=list(self.c.device.sent)
  with self.assertRaises(ValueError):self.c.distance_action(self.data())
  self.assertEqual(before,self.c.device.sent)
  self.fresh()
  for key,value in [('near',600),('far',float('nan')),('near_effort',-.2),('duration',True),('motor','ALL'),('setup_confirmed',False),('far_effort',.41)]:
   data=self.data();data[key]=value
   with self.assertRaises(ValueError):self.c.distance_action(data)
   self.assertEqual(before,self.c.device.sent)
  self.c._line('1100,nan,0,0,0,0,0,0,0,0');self.assertFalse(self.c.snapshot()['range_fresh'])
 def test_stop_or_timeout_cancels_pending_start(self):
  self.fresh();self.c.distance_action(self.data());self.c.stop();self.c._line('# ARMED');self.assertNotIn('MAP HEAVE 100.00 500.00 0.0000 0.2000 10000',self.c.device.sent)
  self.c.phase='ready';self.fresh();self.c.distance_action(self.data());self.c._tick(time.monotonic()+2);self.c._line('# ARMED');self.assertIsNone(self.c.command_pending);self.assertEqual(self.c.phase,'fault')
 def test_wrong_firmware_never_ready(self):
  self.c._sync();self.c._line('# armed=0 active=0 limit=0.30');self.assertFalse(self.c.capable);self.assertEqual(self.c.phase,'syncing')
 def test_sync_retries_status_without_motion(self):
  self.c._sync();before=self.c.device.sent.count('STATUS')
  self.c._tick(time.monotonic()+.6);self.assertEqual(self.c.device.sent.count('STATUS'),before+1)
  self.assertNotIn('ARM',self.c.device.sent)
  self.c._line('# DISTANCE1 armed=0 mode=0 valid=0 limit=0.40 lease_ms=750');self.assertEqual(self.c.phase,'ready')
 def test_continuous_uses_lease_without_run_deadline(self):
  self.fresh();data=self.data();data['action']='follow';del data['duration']
  self.c.distance_action(data);self.c._line('# ARMED')
  self.assertEqual(self.c.device.sent[-1],'FOLLOW HEAVE 100.00 500.00 0.0000 0.2000')
  self.c._line('# TEST START');self.assertEqual(self.c.run_until,0)
  self.c._tick(time.monotonic());self.assertEqual(self.c.phase,'running')
  self.c.last_browser=time.monotonic()-2;self.c._tick(time.monotonic());self.assertEqual(self.c.phase,'fault')
 def test_pulse_and_trigger(self):
  for data,expected in [(dict(action='pulse',effort=-.2,duration=800),'PULSE HL -0.2000 800'),(dict(action='trigger',direction='BELOW',threshold=250,effort=.1,pulse_duration=800,duration=10000),'TRIGGER HL BELOW 250.00 0.1000 800 10000')]:
   self.c.phase='ready';self.fresh();self.c.distance_action(dict(data,motor='HL',setup_confirmed=True));self.c._line('# ARMED');self.assertEqual(self.c.device.sent[-1],expected)
if __name__=='__main__':unittest.main()
