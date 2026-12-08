#include <assert.h>
#include "fakes/Arduino.h"
#include "pitch_fakes/Wire.h"
uint32_t fakeMillis=0;unsigned fakeDuty[8]={};int fakePins[40]={};
FakeSerial Serial;FakeWire Wire;bool wireOkay=true;int16_t fakeAccel[3]={0,0,256};
#include "../src/pitch_test.cpp"
void cmd(const char *s){char b[40];strcpy(b,s);command(b);}
void tilt(float degrees){fakeAccel[0]=int16_t(256*sinf(degrees/57.2957795f));fakeAccel[1]=0;fakeAccel[2]=int16_t(256*cosf(degrees/57.2957795f));}
void tick(unsigned n=1){for(unsigned i=0;i<n;i++){fakeMillis+=20;loop();}}
void stopped(){assert(!running);for(unsigned i=0;i<5;i++)assert(fakeDuty[i]==0);}
int main(){
 setup();stopped();cmd("START");stopped();
 cmd("ZERO");tick(50);assert(zeroed&&!referenced);
 tilt(2);cmd("REF");tick(50);assert(!referenced);
 tilt(20);cmd("REF");tick(50);assert(referenced);
 cmd("START");stopped(); // refuses to start away from zero
 tilt(0);tick();cmd("START");assert(running);
 tilt(15);for(int i=0;i<30;i++){tick();if(i%5==0)cmd("PING");}
 assert(fabsf(target-.15f)<.01f);assert(fakeDuty[2]>0&&fakeDuty[3]>0);
 assert(!fakeDuty[0]&&!fakeDuty[1]&&!fakeDuty[4]);
 tilt(40);tick();assert(target==.30f);
 tilt(-15);tick();assert(target==0);
 cmd("STOP");stopped();
 tilt(0);tick();cmd("START");tick(51);stopped(); // lease expires
 cmd("PING");stopped(); // cannot restart an expired lease
 tick();cmd("START");assert(running);wireOkay=false;tick();stopped();
 assert(pitch_control::effort(NAN)==0);
 puts("Pitch control: calibration, direction, limits, motor isolation, lease and sensor-failure checks passed");
}
