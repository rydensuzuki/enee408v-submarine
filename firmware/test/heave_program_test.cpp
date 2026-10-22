#include <assert.h>
#include <Arduino.h>
#include <Wire.h>
uint32_t fakeMillis=0;
unsigned fakeDuty[8]={}; int fakePins[40]={}; FakeSerial Serial; FakeWire Wire;
bool sensorOK=true; float sensorPressure=1013.25f;
#include "../src/heave_test.cpp"
void send(const char* s) { char line[128]; strcpy(line,s); command(line); }
void tick(unsigned ms=100) { fakeMillis+=ms; loop(); }
void calibrate() { sensorPressure=1013.25f; send("ZERO"); for(int i=0;i<25;++i) tick(); assert(valid); }
int main() {
 setup(); assert(!armed);
 bool used[40]={};
 for (const auto& p:MOTOR_PINS) for (unsigned pin:{p.pwm,p.in1,p.in2}) {
  assert(pin<34 && pin!=SENSOR_SDA && pin!=SENSOR_SCL && !used[pin]); used[pin]=true;
 }
 assert(SENSOR_SDA!=SENSOR_SCL && !used[IMU_INT]);
 for(unsigned ch=2;ch<5;++ch) assert(fakeDuty[ch]==0);
 send("PULSE 0.1 1000"); assert(mode==IDLE);
 calibrate(); send("ARM"); send("PULSE 0.1 1000"); tick(); assert(mode==PULSE && fakeDuty[0]>0);
 for(int i=0;i<10;++i) tick(); assert(mode==IDLE && !armed && fakeDuty[0]==0);
 send("ARM"); send("PULSE 0.1 1000"); tick(); sensorOK=false; tick(); assert(!valid && mode==IDLE && fakeDuty[0]==0);
 sensorOK=true; send("INIT"); calibrate(); send("ARM"); send("TRIGGER ABOVE 0.10 0.1 500 3000"); tick(); assert(!fired);
 sensorPressure+=15; tick(); assert(fired); for(int i=0;i<6;++i) tick(); assert(mode==IDLE);
 send("ARM"); send("HOLD 0.20 1 0.1 1000"); tick(); assert(mode==HOLD);
 send("STOP"); assert(fakeDuty[0]==0 && fakeDuty[1]==0 && controller.integral==0);
 send("ARM"); send("HOLD 0.20 nan 0 1000"); assert(mode==IDLE && !armed);
 send("ARM"); send("HOLD 0.20 1 0.1 1000"); sensorPressure+=100; tick(); assert(mode==IDLE);
 heave::DepthPI pi; pi.kp=1; pi.ki=1;
 for(int i=0;i<100;++i) assert(pi.update(1,0.1f,0.2f)<=0.2f);
 assert(pi.integral==0); assert(pi.update(-1,0.1f,0.2f)<0);
 sensorPressure=1013.25f; send("INIT"); calibrate();
 send("ARM"); send("PULSE 0.40 1000");
 for(int i=0;i<80;++i) tick(10);
 assert(mode==PULSE && vertical[0].actual()>0.30f && vertical[0].actual()<=0.40f);
 send("STOP");
 send("ARM"); send("PULSE -0.40 1000"); tick(); assert(mode==PULSE);
 send("STOP"); send("ARM"); send("PULSE 0.41 1000"); assert(mode==IDLE && !armed);
 puts("Heave program tests passed");
}
