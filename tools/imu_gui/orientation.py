"""Six-axis quaternion complementary filter. Yaw is relative, not magnetic heading."""
import math


def multiply(a, b):
    w,x,y,z=a; v,i,j,k=b
    return [w*v-x*i-y*j-z*k,w*i+x*v+y*k-z*j,w*j-x*k+y*v+z*i,w*k+x*j-y*i+z*v]


class Orientation:
    def __init__(self):
        self.q = None
        self.last = None
        self.bias = [0.,0.,0.]
        self.yaw_zero = 0.
        self.calibration = None
        self.status = 'Gyro bias not calibrated'

    def calibrate(self):
        self.calibration = []
        self.status = 'Keep still: collecting 3 seconds of gyro bias'

    def zero_yaw(self):
        if self.q is not None:
            self.yaw_zero = self.angles()[2]

    def angles(self):
        w,x,y,z=self.q
        return [math.atan2(2*(w*x+y*z),1-2*(x*x+y*y)),
                math.asin(max(-1.,min(1.,2*(w*y-z*x)))),
                math.atan2(2*(w*z+x*y),1-2*(y*y+z*z))]

    def update(self, a, g, timestamp):
        norm = math.sqrt(sum(v*v for v in a))
        dt = None if self.last is None else timestamp-self.last
        self.last = timestamp
        if dt is not None and (dt <= 0 or dt > .25):
            self.q = None
            self.yaw_zero = 0.
            if self.calibration is not None:
                self.calibration=None
                self.status='Calibration cancelled: sample gap; retry while still'
        if self.q is None:
            if not 8.8 < norm < 10.8:
                return None
            roll=math.atan2(a[1],a[2]); pitch=math.atan2(-a[0],math.hypot(a[1],a[2]))
            cr,sr=math.cos(roll/2),math.sin(roll/2)
            cp,sp=math.cos(pitch/2),math.sin(pitch/2)
            self.q=[cr*cp,sr*cp,cr*sp,-sr*sp]
            self.yaw_zero=0.
            dt=0.
        if self.calibration is not None:
            self.calibration.append((list(a),list(g)))
            if len(self.calibration)>=60:
                samples=self.calibration
                means=[[sum(s[j][i] for s in samples)/len(samples) for i in range(3)] for j in range(2)]
                std=[[math.sqrt(sum((s[j][i]-means[j][i])**2 for s in samples)/len(samples)) for i in range(3)] for j in range(2)]
                if max(std[0])<.15 and max(std[1])<.015 and math.sqrt(sum(v*v for v in means[1]))<.2 and 9.3 < norm < 10.3:
                    self.bias=means[1]
                    self.status='Gyro bias calibrated; yaw still drifts'
                else:
                    self.status='Calibration rejected: movement detected; retry while still'
                self.calibration=None
        omega=[g[i]-self.bias[i] for i in range(3)]
        correcting=abs(norm-9.80665)<.8
        if correcting:
            w,x,y,z=self.q
            predicted=[2*(x*z-w*y),2*(w*x+y*z),1-2*(x*x+y*y)]
            measured=[v/norm for v in a]
            error=[measured[1]*predicted[2]-measured[2]*predicted[1],
                   measured[2]*predicted[0]-measured[0]*predicted[2],
                   measured[0]*predicted[1]-measured[1]*predicted[0]]
            omega=[omega[i]+2.*error[i] for i in range(3)]
        if dt:
            speed=math.sqrt(sum(v*v for v in omega))
            if speed>1e-12:
                half=speed*dt/2
                dq=[math.cos(half)]+[v/speed*math.sin(half) for v in omega]
                self.q=multiply(self.q,dq)
                length=math.sqrt(sum(v*v for v in self.q))
                self.q=[v/length for v in self.q]
        r,p,y=self.angles()
        yaw=(y-self.yaw_zero+math.pi)%(2*math.pi)-math.pi
        return dict(roll=math.degrees(r),pitch=math.degrees(p),yaw=math.degrees(yaw),
                    quaternion=list(self.q),gravity_correction=correcting,
                    status=self.status,calibrating=self.calibration is not None,
                    bias_rad_s=list(self.bias))
