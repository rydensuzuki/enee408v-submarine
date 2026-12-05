import math
import unittest
from orientation import Orientation

class FusionTests(unittest.TestCase):
    def test_tilt_initialization(self):
        f=Orientation()
        o=f.update([0,4.903325,8.492808],[0,0,0],0)
        self.assertAlmostEqual(o['roll'],30,places=3)
        self.assertAlmostEqual(o['pitch'],0,places=3)
    def test_gyro_yaw_and_zero(self):
        f=Orientation(); f.update([0,0,9.80665],[0,0,0],0)
        for i in range(1,21): o=f.update([0,0,9.80665],[0,0,math.pi/2],i*.05)
        self.assertAlmostEqual(o['yaw'],90,places=4)
        f.zero_yaw(); o=f.update([0,0,9.80665],[0,0,0],1.05)
        self.assertAlmostEqual(o['yaw'],0,places=4)
    def test_gravity_corrects_roll_bias(self):
        f=Orientation()
        for i in range(1000): o=f.update([0,0,9.80665],[.02,0,0],i*.05)
        self.assertLess(abs(o['roll']),1)
        self.assertAlmostEqual(sum(x*x for x in o['quaternion']),1,places=8)
    def test_gap_reinitializes(self):
        f=Orientation();f.update([0,0,9.80665],[0,0,0],0)
        o=f.update([0,9.80665,0],[0,0,0],10)
        self.assertAlmostEqual(o['roll'],90,places=5)
    def test_bias_calibration(self):
        f=Orientation();f.calibrate()
        for i in range(60):o=f.update([0,0,9.80665],[.01,-.02,.03],i*.05)
        self.assertEqual(o['bias_rad_s'],f.bias)
        self.assertIn('calibrated',o['status'])
        self.assertAlmostEqual(f.bias[2],.03)
    def test_motion_rejects_calibration(self):
        f=Orientation();f.calibrate()
        for i in range(60):o=f.update([0,0,9.80665],[0,0,1],i*.05)
        self.assertIn('rejected',o['status'])
        self.assertEqual(f.bias,[0,0,0])
    def test_acceleration_gates_correction(self):
        f=Orientation();f.update([0,0,9.80665],[0,0,0],0)
        o=f.update([0,0,15],[0,0,0],.05)
        self.assertFalse(o['gravity_correction'])

if __name__=='__main__':unittest.main()
