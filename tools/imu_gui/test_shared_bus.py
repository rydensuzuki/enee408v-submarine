import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

class SharedBusTests(unittest.TestCase):
    def setUp(self):
        with patch.object(sys,'argv',['app.py']):
            self.app=runpy.run_path(str(Path(__file__).with_name('app.py')),run_name='test_app')
    def test_pressure_and_imu_independent(self):
        accept=self.app['accept_sample']
        accept({'kind':'pressure','valid':True,'device_ms':200,'pressure_mbar':1012.4,'temperature':22.3})
        accept({'device_ms':210,'acceleration':[0,0,9.80665],'gyro':[0,0,0],'magnetic':[20,30,40],'temperature':23})
        self.assertEqual(self.app['pressure_state']['sample']['pressure_mbar'],1012.4)
        self.assertIsNotNone(self.app['state']['sample']['orientation'])
        accept({'kind':'pressure','valid':False,'error':'conversion failed'})
        self.assertEqual(self.app['pressure_state']['error'],'conversion failed')
        self.assertIsNone(self.app['state']['error'])
        accept({'error':'IMU missing'})
        self.assertEqual(self.app['pressure_state']['sample']['temperature'],22.3)
    def test_malformed_pressure_rejected(self):
        self.app['accept_sample']({'kind':'pressure','valid':True,'pressure_mbar':float('nan'),'temperature':20})
        self.assertIsNone(self.app['pressure_state']['sample'])
        self.assertEqual(len(self.app['pressure_rows']),0)

if __name__=='__main__': unittest.main()
