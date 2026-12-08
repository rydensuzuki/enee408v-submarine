#include <assert.h>
#include <Arduino.h>
#include <Wire.h>
uint32_t fakeMillis=0;
unsigned fakeDuty[8]={}; int fakePins[40]={}; FakeSerial Serial; FakeWire Wire;
bool sensorOK=true,wireOkay=true; float sensorPressure=1013.25f; int16_t fakeAccel[3]={0,0,256};
#define WATER_DESKTOP_TEST
#include "../src/water_test.cpp"
void send(const char* s){char line[128];strcpy(line,s);command(line);}
void tick(unsigned ms=100){fakeMillis+=ms;loop();}
void pingtick(unsigned ms=100){send("PING");tick(ms);}
void zero(){sensorPressure=1013.25f;send("ZERO");for(int i=0;i<25;i++)pingtick();assert(valid);sensorPressure+=12.7f;pingtick();}
void arm(){send("PING");send("ARM");assert(armed);}
void drive(){send("DRIVE 0.20");pingtick();assert(fakeDuty[0]>0 && fakeDuty[1]>0);}
int main(){
#ifdef WATER_PRESSURE_ONLY
 wireOkay=false; // The fake ADXL345 is unavailable from boot.
#endif
 setup();assert(!armed);send("DRIVE 0.2");assert(!armed && fakeDuty[0]==0);
 zero();arm();drive();tick(800);assert(!armed && fakeDuty[0]==0 && fakeDuty[1]==0);
 arm();drive();for(int i=0;i<5;i++)pingtick();assert(!armed && fakeDuty[0]==0); // drive deadline despite heartbeats
 arm();drive();sensorPressure+=30;pingtick();
#ifdef WATER_PRESSURE_ONLY
 assert(armed && fakeDuty[0]>0);send("STOP");
#else
 assert(!armed && fakeDuty[0]==0);
#endif
 sensorPressure=1025.95f;pingtick();arm();drive();sensorOK=false;pingtick();assert(!armed && fakeDuty[0]==0);
#ifdef WATER_PRESSURE_ONLY
 sensorOK=true;send("INIT");zero();arm();drive();send("STOP");assert(!armed && fakeDuty[0]==0);
 sensorPressure=1013.25f;pingtick();arm();drive();send("STOP");assert(!armed && fakeDuty[0]==0);
 arm();
 for(int i=0;i<24;++i){send("DRIVE 0.50");pingtick();}
 assert(armed && vertical[0].actual()>.49f && vertical[1].actual()>.49f && vertical[0].actual()<=BENCH_MAX_EFFORT);
 send("DRIVE 0.51");assert(!armed && fakeDuty[0]==0 && fakeDuty[1]==0);
#else
 sensorOK=true;send("INIT");zero();arm();drive();fakeAccel[0]=180;fakeAccel[2]=180;pingtick();assert(!armed && fakeDuty[0]==0); // tilt
 fakeAccel[0]=0;fakeAccel[2]=256;pingtick();arm();drive();wireOkay=false;pingtick();assert(!armed && fakeDuty[0]==0); // lost IMU
#endif
 for(unsigned c=2;c<5;++c)assert(fakeDuty[c]==0);
#ifdef WATER_PRESSURE_ONLY
 puts("Bar30-only firmware tests passed: absent IMU, disarmed boot, lease, drive expiry, recovery depths and pressure failure");
#else
 puts("Water firmware tests passed: disarmed boot, lease, drive expiry, depth, pressure failure, tilt and IMU failure");
#endif
}
