import time
import unittest
from controller import Controller
from show import build_show, MOTORS
from test_controller import FakeSerial


class ShowTests(unittest.TestCase):
    def setUp(self):
        self.c=Controller(FakeSerial)
        # Drive the scheduler explicitly; no wall-clock sleeps or background races.
        self.c.shutdown.set();self.c.reader.join(timeout=1)
        self.c.connect('/dev/cu.fake')
        self.c._line('# CAP LIVE1 lease_ms=1000')
        self.ready()
        self.c.heartbeat()

    def tearDown(self): self.c.close()

    def ready(self):
        self.c._line('# armed=0 active=0 limit=0.40')
        for m in MOTORS:self.c._line(f'# {m} actual=0.000')

    def test_selection_and_all_combinations(self):
        steps=build_show(list(MOTORS),.3)
        self.assertEqual(len(steps),18)
        self.assertEqual(steps[0]['values'],[.3,0,0,0,0])
        self.assertTrue(any(s['values']==[-.3,.3,0,0,0] for s in steps))
        self.assertTrue(any(s['values']==[0,0,.3,-.3,0] for s in steps))
        for s in build_show(['HL'],.3):
            self.assertEqual(s['values'][1:],[0,0,0,0])
        for selected in ([],['BAD'],['HL','HL']):
            with self.assertRaises(ValueError):build_show(selected,.3)

    def test_complete_show_waits_for_ack_stop_pause_and_leaves_stopped(self):
        self.c.start_show(['HL'],.3)
        for index in range(4):
            self.c.heartbeat()
            self.c._show_tick(time.monotonic())
            self.assertEqual(self.c.phase,'arming')
            self.assertEqual(self.c.show_stage,'await_live')
            self.c._line('# ARMED');self.c._line('# LIVE SET')
            self.c._show_tick(time.monotonic())
            self.assertEqual(self.c.show_stage,'hold')
            # Finish hold without sleeping or expiring the browser lease.
            self.c.show_due=time.monotonic()-1
            self.c._show_tick(time.monotonic())
            self.assertEqual(self.c.phase,'stopping')
            self.assertEqual(self.c.device.writes[-2:],['STOP','STATUS'])
            self.ready();self.c._show_tick(time.monotonic())
            self.assertEqual(self.c.show_stage,'pause')
            before=len(self.c.device.writes)
            self.c._show_tick(time.monotonic())
            self.assertEqual(len(self.c.device.writes),before)
            self.c.show_due=time.monotonic()-1
            self.c._show_tick(time.monotonic())
        self.assertFalse(self.c.show_active)
        self.assertEqual(self.c.phase,'ready')
        self.assertEqual(self.c.targets,[0]*5)
        self.assertIn('complete',self.c.show_label)

    def test_cancel_before_start_and_during_pause_cannot_restart(self):
        self.c.start_show(['HL'],.3);self.c.stop();self.ready()
        before=len(self.c.device.writes)
        self.c._show_tick(time.monotonic())
        self.assertEqual(len(self.c.device.writes),before)
        self.c.start_show(['HL'],.3)
        self.c.show_stage='pause';self.c.show_due=0
        self.c.stop();self.ready();before=len(self.c.device.writes)
        self.c._show_tick(time.monotonic())
        self.assertEqual(len(self.c.device.writes),before)
        self.assertFalse(self.c.show_active)

    def test_watchdog_reset_fault_and_manual_commands_cancel_or_block(self):
        self.c.start_show(['HL'],.3)
        with self.assertRaises(ValueError):self.c.individual('HR',.3)
        self.c.last_browser=time.monotonic()-3
        self.c._show_tick(time.monotonic())
        self.assertFalse(self.c.show_active);self.assertEqual(self.c.phase,'fault')
        self.c.stop();self.ready();self.c.heartbeat();self.c.start_show(['HL'],.3)
        self.c._line('# ESP32 MOTOR BENCH; startup disarmed')
        self.assertFalse(self.c.show_active)
        self.assertEqual(self.c.phase,'syncing')


if __name__=='__main__':unittest.main()
