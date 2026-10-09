import threading
import time
import unittest
from collections import deque
from controller import Controller, mix


class FakeSerial:
    def __init__(self, *args, **kwargs):
        self.input = bytearray()
        self.writes = []
        self.closed = False

    @property
    def in_waiting(self):
        return len(self.input)

    def write(self, data):
        self.writes.append(data.decode().strip())

    def read(self, n):
        out = self.input[:n]
        del self.input[:n]
        return bytes(out)

    def close(self):
        self.closed = True


class Tests(unittest.TestCase):
    def setUp(self):
        self.c = Controller(FakeSerial)
        self.c.connect('/dev/cu.fake')

    def tearDown(self):
        self.c.close()

    def lines(self, *lines):
        with self.c.lock:
            for line in lines:
                self.c._line(line)

    def ready(self, limit='0.30'):
        self.lines(f'# armed=0 active=0 limit={limit}', *[f'# {m} actual=0.000' for m in ('HL','HR','VL','VR','LAT')])
        self.assertEqual(self.c.phase, 'ready')

    def test_new_limit_allows_half_duty_and_old_limit_stays_enforced(self):
        self.lines('# CAP LIVE1 lease_ms=1000')
        self.ready('0.50'); self.c.heartbeat()
        self.c.individual('HL', .50)
        self.ack_live()
        self.assertEqual(self.c.targets,[.5,0,0,0,0])
        with self.assertRaises(ValueError): self.c.individual('HL', .51)
        self.c.stop(); self.ready('0.40'); self.c.heartbeat()
        with self.assertRaises(ValueError): self.c.individual('HL', .45)

    def test_all_mixer_signs(self):
        self.assertEqual(mix('SURGE',.3),[.3,.3,0,0,0])
        self.assertEqual(mix('SWAY',-.3),[0,0,0,0,-.3])
        self.assertEqual(mix('ROLL',.3),[0,0,.3,-.3,0])
        with self.assertRaises(ValueError): mix('PITCH',.3)

    def test_no_run_before_complete_status_and_firmware_limit(self):
        with self.assertRaises(ValueError):
            self.c.run('HL', .3, 2000)
        self.ready()
        with self.assertRaises(ValueError):
            self.c.run('HL', .4, 2000)
        for v in (float('nan'), float('inf'), 0, True):
            with self.assertRaises(ValueError):
                self.c.run('HL', v, 2000)
        for d in (3001, 0, 1.5, True):
            with self.assertRaises(ValueError):
                self.c.run('HL', .3, d)

    def test_ack_sequence_and_stop_cancels_arming(self):
        self.ready('0.40')
        self.c.run('HR', -.35, 2000)
        self.assertEqual(self.c.device.writes[-1], 'ARM')
        self.assertNotIn('MOTOR HR -0.35 2000', self.c.device.writes)
        self.lines('# ARMED')
        self.assertEqual(self.c.device.writes[-1], 'MOTOR HR -0.35 2000')
        self.lines('# PULSE 2000 ms')
        self.assertEqual(self.c.phase, 'running')
        with self.assertRaises(ValueError):
            self.c.run('HL', .3, 1000)
        self.lines('# PULSE COMPLETE; disarmed')
        self.ready('0.40')
        self.c.run('HL', .3, 2000)
        n = len(self.c.device.writes)
        self.c.stop()
        self.lines('# ARMED')
        self.assertEqual(self.c.device.writes[n:], ['STOP','STATUS'])
        self.assertEqual(self.c.phase, 'stopping')

    def test_error_reset_disconnect_and_timeout(self):
        self.ready()
        self.c.run('HL', .3, 2000)
        self.lines('# ERROR command rejected; disarmed')
        self.assertEqual(self.c.phase, 'fault')
        self.assertIsNone(self.c.pending)
        self.assertEqual(self.c.device.writes[-1], 'STOP')
        self.lines('# ESP32 DRI0041 MOTOR TEST; startup disarmed')
        self.assertEqual(self.c.phase, 'syncing')
        self.ready()
        self.c.run('HL', .3, 2000)
        with self.c.lock:
            self.c.deadline = time.monotonic()-1
        deadline = time.monotonic()+1
        while self.c.phase != 'fault' and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertEqual(self.c.phase, 'fault')
        self.assertEqual(self.c.device.writes[-1], 'STOP')
        device=self.c.device
        self.c.disconnect()
        self.assertTrue(device.closed)
        self.assertEqual(self.c.phase, 'disconnected')

    def live_ready(self):
        self.lines('# CAP LIVE1 lease_ms=1000')
        self.ready('0.40')
        self.c.heartbeat()

    def ack_live(self):
        self.lines('# ARMED', '# LIVE SET')
        self.assertEqual(self.c.phase, 'live')

    def test_live_individual_preserves_other_motors_and_axis_replaces(self):
        self.live_ready()
        self.c.individual('HL', .35)
        self.assertEqual(self.c.device.writes[-1], 'ARM')
        self.ack_live()
        self.assertEqual(self.c.targets, [.35,0,0,0,0])
        self.c.individual('HR', -.30)
        self.assertEqual(self.c.device.writes[-1], 'SET 0.35 -0.30 0.00 0.00 0.00')
        self.lines('# LIVE SET')
        self.c.individual('HL',0)
        self.lines('# LIVE SET')
        self.assertEqual(self.c.targets,[0,-.30,0,0,0])
        self.c.axis('HEAVE', .3)
        self.lines('# LIVE SET')
        self.assertEqual(self.c.targets,[0,0,.3,.3,0])
        self.c.axis('YAW',-.3)
        self.lines('# LIVE SET')
        self.assertEqual(self.c.targets,[.3,-.3,0,0,0])

    def test_old_firmware_browser_loss_and_stop_cancels_live_start(self):
        self.ready()
        self.c.heartbeat()
        with self.assertRaises(ValueError):
            self.c.individual('HL', .3)
        self.live_ready()
        self.c.individual('HL', .3)
        self.c.stop()
        writes=list(self.c.device.writes)
        self.lines('# ARMED','# LIVE SET')
        self.assertEqual(writes,self.c.device.writes)
        self.ready('0.40')
        self.c.heartbeat()
        self.c.individual('HL',.3)
        self.ack_live()
        with self.c.lock:
            self.c.last_ping=time.monotonic()-.3
            self.c._tick(time.monotonic())
            self.assertEqual(self.c.device.writes[-1],'PING')
            self.c.last_browser=time.monotonic()-3
            self.c._tick(time.monotonic())
            self.assertEqual(self.c.phase,'fault')
            self.assertEqual(self.c.device.writes[-1],'STOP')
            self.c.heartbeat()
            self.assertEqual(self.c.phase,'fault')

    def test_all_zero_stops_and_missing_firmware_ack_faults(self):
        self.live_ready()
        self.c.set_outputs([.3,0,0,0,0]); self.ack_live()
        self.c.set_outputs([0,0,0,0,0])
        self.assertEqual(self.c.phase,'stopping')
        self.ready('0.40'); self.c.heartbeat()
        self.c.set_outputs([.3,0,0,0,0]); self.ack_live()
        with self.c.lock:
            self.c.last_alive=time.monotonic()-2
            self.c._tick(time.monotonic())
            self.assertEqual(self.c.phase,'fault')
            self.assertEqual(self.c.device.writes[-1],'STOP')

    def test_nonzero_stopped_status_blocks_run(self):
        self.lines('# armed=0 active=0 limit=0.40', '# HL actual=0.200', *[f'# {m} actual=0.000' for m in ('HR','VL','VR','LAT')])
        self.assertEqual(self.c.phase, 'fault')
        with self.assertRaises(ValueError):
            self.c.run('HL', .3, 2000)


if __name__ == '__main__':
    unittest.main()
