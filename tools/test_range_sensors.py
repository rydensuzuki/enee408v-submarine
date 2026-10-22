import tempfile
import time
import unittest
from pathlib import Path
from range_sensors import Parser, RangeService, discover_ports, require_pi4


def frame(mm):
    high, low = mm >> 8, mm & 255
    return bytes((255, high, low, (255+high+low)&255))


class FakeSerial:
    response = frame(1953)
    def __init__(self, port, baud, **kwargs):
        self.port=port;self.baud=baud;self.kwargs=kwargs
        self.input=b'';self.writes=[];self.closed=False
    def reset_input_buffer(self): self.input=b''
    def write(self, data): self.writes.append(data);self.input=self.response;return len(data)
    def read(self, size): chunk,self.input=self.input[:size],self.input[size:];return chunk
    def close(self): self.closed=True


class Tests(unittest.TestCase):
    def service(self, factory=FakeSerial):
        service=RangeService(dict(FRONT='/dev/front',SIDE='/dev/side',REAR='/dev/rear'),factory)
        self.addCleanup(service.close)
        return service

    def test_frame_checksum_partial_and_recovery(self):
        parser=Parser()
        self.assertIsNone(parser.feed(b'junk\xff\x07'))
        self.assertEqual(parser.feed(b'\xa1\xa7'),1953)
        parser=Parser();self.assertIsNone(parser.feed(b'\xff\x00\x64\x00'))
        self.assertTrue(parser.bad_checksum)
        self.assertEqual(parser.feed(frame(100)),100)

    def test_command_settings_independent_ports_and_csv(self):
        service=self.service()
        for name in ('FRONT','SIDE','REAR'): service.poll_once(name)
        self.assertEqual(len(service.devices),3)
        for device in service.devices.values():
            self.assertEqual(device.writes,[b'\x55']);self.assertEqual(device.baud,115200)
            self.assertEqual(device.kwargs['timeout'],0);self.assertTrue(device.kwargs['exclusive'])
        self.assertTrue(service.snapshot()['ranges']['FRONT']['valid'])
        text=service.csv_text();self.assertIn('utc_time,timestamp_ms,sensor',text)
        self.assertIn('FRONT,1953,True,OK',text)

    def test_no_echo_out_of_range_timeout_checksum_and_stale(self):
        class Sensor(FakeSerial): pass
        service=self.service(Sensor)
        for response,status in [(frame(0),'NO_ECHO'),(frame(3001),'OUT_OF_RANGE'),(b'','TIMEOUT'),(b'\xff\0\x64\0','CHECKSUM')]:
            Sensor.response=response;service.poll_once('FRONT')
            row=service.snapshot()['ranges']['FRONT']
            self.assertFalse(row['valid']);self.assertEqual(row['status'],status)
        Sensor.response=frame(100);service.poll_once('FRONT')
        service.readings['FRONT']['received_at']-=2
        self.assertFalse(service.snapshot()['ranges']['FRONT']['valid'])

    def test_open_error_does_not_block_other_sensors(self):
        def factory(port,*args,**kwargs):
            if port=='/dev/front': raise OSError('Unavailable')
            return FakeSerial(port,*args,**kwargs)
        service=self.service(factory);service.poll_once('FRONT');service.poll_once('SIDE')
        self.assertEqual(service.snapshot()['ranges']['FRONT']['status'],'OPEN_ERROR')
        self.assertTrue(service.snapshot()['ranges']['SIDE']['valid'])

    def test_io_error_invalidates_and_closes(self):
        class Broken(FakeSerial):
            def read(self,size): raise OSError('Disconnected')
        service=self.service(Broken);service.poll_once('REAR')
        self.assertEqual(service.snapshot()['ranges']['REAR']['status'],'IO_ERROR')
        self.assertNotIn('REAR',service.devices)

    def test_polling_thread_order_and_shutdown(self):
        seen=[];service=self.service();service.on_result=lambda row:seen.append(row['sensor'])
        service.start();deadline=time.monotonic()+2
        while len(seen)<3 and time.monotonic()<deadline: time.sleep(.02)
        service.close();self.assertEqual(seen[:3],['FRONT','SIDE','REAR'])
        self.assertFalse(service.thread.is_alive())

    def test_device_tree_discovery_does_not_assume_tty_numbers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);sys_tty=root/'tty';sys_tty.mkdir()
            for number,node in [(7,'serial@7e201600'),(2,'serial@7e201800'),(9,'serial@7e201a00')]:
                real=root/node;real.mkdir();device=sys_tty/f'ttyAMA{number}'/'device';device.mkdir(parents=True)
                (device/'of_node').symlink_to(real)
            ports=discover_ports(sys_tty)
            self.assertEqual(ports,dict(FRONT='/dev/ttyAMA7',SIDE='/dev/ttyAMA2',REAR='/dev/ttyAMA9'))
            (sys_tty/'ttyAMA9'/'device/of_node').unlink()
            with self.assertRaises(ValueError): discover_ports(sys_tty)

    def test_model_guard_and_duplicate_ports(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'model';path.write_text('Raspberry Pi 4 Model B Rev 1.4\0');require_pi4(path)
            path.write_text('Raspberry Pi 5');
            with self.assertRaises(ValueError): require_pi4(path)
        with self.assertRaises(ValueError): RangeService(dict(FRONT='same',SIDE='same',REAR='other'))


if __name__=='__main__': unittest.main()
