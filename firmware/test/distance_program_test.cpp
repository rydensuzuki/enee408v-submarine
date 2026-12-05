#include <assert.h>
#include <Arduino.h>
uint32_t fakeMillis=0;
unsigned fakeDuty[8]={}; int fakePins[40]={}; FakeSerial Serial;
#define SERIAL_8N1 0
struct HardwareSerial:FakeSerial {
 int rx=-1,tx=-1;uint8_t sent=0;
 explicit HardwareSerial(int){}
 void begin(unsigned,int,int r,int t){rx=r;tx=t;}
 void write(uint8_t b){sent=b;}
};
#include "../src/distance_motor_test.cpp"
void send(const char* s){char line[128];strcpy(line,s);command(line);}
void reading(unsigned mm=300,bool checksum=true){
 waiting=true;used=0;
 receive(0xff,fakeMillis);receive(mm>>8,fakeMillis);receive(mm&255,fakeMillis);
 receive(uint8_t(0xff+(mm>>8)+(mm&255)+(checksum?0:1)),fakeMillis);
}
void tick(unsigned ms=100,bool renew=true,bool sample=true){
 fakeMillis+=ms;if(renew)send("PING");if(sample)reading();loop();
}
void idle(){send("STOP");reading();}
void allOff(){for(unsigned i=0;i<5;++i)assert(fakeDuty[i]==0);}
int main(){
 setup();assert(!armed&&!mode&&sonar.rx==21&&sonar.tx==22);allOff();
 send("ARM");assert(!armed);send("PULSE HL .2 1000");allOff();
 reading();send("ARM");assert(armed);send("PULSE HL .2 1000");tick();assert(mode==1&&fakeDuty[0]>0);for(unsigned i=1;i<5;++i)assert(!fakeDuty[i]);
 send("STOP");allOff();assert(!armed&&!mode);
 reading();send("ARM");send("MAP HEAVE 100 500 0 .4 10000");reading(300);loop();assert(fabsf(requested-.2f)<.001f);reading(50);loop();assert(requested==0);reading(900);loop();assert(fabsf(requested-.4f)<.001f);
 tick();assert(fakeDuty[2]>0&&fakeDuty[3]>0&&!fakeDuty[0]&&!fakeDuty[1]&&!fakeDuty[4]);
 reading(300,false);assert(!valid&&!mode);allOff();reading();loop();assert(!mode);allOff(); // no auto resume
 idle();send("ARM");send("MAP HL 500 100 0 .2 1000");assert(!armed&&!mode);
 idle();send("ARM");send("MAP HL 100 500 -.2 .2 1000");assert(!mode);
 idle();send("ARM");send("PULSE HL nan 1000");assert(!mode);
 idle();send("ARM");send("PULSE HL .41 1000");assert(!mode);
 idle();send("ARM");send("PULSE HL .2 1000");tick(100,false);assert(mode); // bounded run
 fakeMillis+=751;reading();loop();assert(!mode);allOff(); // firmware lease independent of fresh sensor
 idle();send("ARM");send("PULSE HR .2 1000");tick();waiting=false;fakeMillis+=351;send("PING");loop();assert(!mode);allOff();
 idle();send("ARM");send("PULSE HR .2 1000");tick();reading(0);assert(!mode);allOff();
 idle();send("ARM");send("PULSE HR .2 1000");tick();waiting=true;pollAt=fakeMillis;fakeMillis+=101;send("PING");loop();assert(!mode);allOff();
 idle();send("ARM");send("TRIGGER LAT BELOW 200 .2 500 2000");reading(250);loop();assert(!fired&&requested==0);reading(190);loop();assert(fired&&requested==.2f);tick(100);assert(fakeDuty[4]>0);for(int i=0;i<5;++i)tick();assert(!mode);allOff();
 idle();reading(100);send("ARM");send("TRIGGER HL BELOW 200 .2 500 2000");reading(100);loop();assert(!fired);reading(250);reading(100);assert(fired);send("STOP");
 idle();send("ARM");send("PULSE HR .2 500");for(int i=0;i<5;++i)tick();assert(!mode);allOff();
 fakeMillis=0xffffff00u;idle();send("ARM");send("PULSE HR -.2 500");for(int i=0;i<5;++i)tick();assert(!mode);allOff();
 idle();send("ARM");send("FOLLOW HEAVE 25.4 152.4 .2 0");
 for(int i=0;i<400;++i)tick();assert(mode==2&&durationMs==0);
 reading(40);loop();assert(requested>0);reading(0);assert(mode==2&&armed&&paused);allOff();
 reading(40);loop();assert(paused&&requested==0);allOff();
 reading(40);loop();assert(paused&&requested==0);allOff();
 reading(40);loop();assert(!paused&&requested>0);
 send("STOP");reading(40);loop();assert(!mode&&!armed);allOff();
 idle();send("ARM");send("FOLLOW HEAVE 25.4 152.4 .2 0");fakeMillis+=751;reading();loop();assert(!mode);allOff();
 puts("Distance motor firmware tests passed");
}
