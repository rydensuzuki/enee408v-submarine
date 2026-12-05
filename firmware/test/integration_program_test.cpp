#include <assert.h>
#include <Arduino.h>
#include <Wire.h>
uint32_t fakeMillis=0;
unsigned fakeDuty[8]={}; int fakePins[40]={}; FakeSerial Serial; FakeWire Wire;
bool sensorOK=true,imuBusOK=true; float sensorPressure=1013.25f;
#include "../src/integration_test.cpp"
void send(const char* s) { char line[128]; strcpy(line,s); command(line); }
void tick(unsigned ms=100,bool ping=true) { fakeMillis+=ms; if(ping) send("PING"); loop(); }
void stopped() { assert(mode==IDLE && !armed); for(unsigned i=0;i<5;++i) assert(fakeDuty[i]==0); }
void calibrate() { send("INIT"); send("ZERO"); for(int i=0;i<30;++i) tick(); assert(valid); }
int main() {
    setup(); stopped(); calibrate();
    // PWM channels: VL 0, VR 1, HL 2, HR 3, LAT 4.
    const char* names[]={"HL","HR","VL","VR","LAT"}; const unsigned channel[]={2,3,0,1,4};
    for(unsigned m=0;m<5;++m) {
        send("ARM"); assert(armed);
        char line[64]; snprintf(line,sizeof(line),"MOTOR %s 0.3 1500",names[m]); send(line);
        for(int i=0;i<5;++i) tick();
        for(unsigned c=0;c<5;++c) assert(c==channel[m]?fakeDuty[c]>0:fakeDuty[c]==0);
        send("STOP"); stopped();
        send("ARM"); snprintf(line,sizeof(line),"MOTOR %s -0.3 1500",names[m]); send(line); tick(); tick();
        assert(fakeDuty[channel[m]]>0); send("STOP"); stopped();
    }
    send("ARM"); send("MOTOR HL 0.3 3000"); tick();
    for(int i=0;i<11;++i) tick(100,false); stopped();
    send("ARM"); assert(!armed); // expired lease cannot arm
    tick(); send("ARM"); send("MOTOR LAT 0.3 3000"); tick(); imuBusOK=false; tick(); stopped();
    imuBusOK=true; for(int i=0;i<25;++i) tick();
    send("ARM"); send("MOTOR HR nan 1000"); stopped();
    send("ARM"); send("MOTOR BAD 0.1 1000"); stopped();
    send("ARM"); send("MOTOR HL 0.41 1000"); stopped();
    send("ARM"); send("MOTOR HL 0.3 100"); tick(); stopped();
    send("ARM"); send("HOLD 0.2 0.5 0 3000"); tick();
    assert(mode==HOLD && fakeDuty[0]>0 && fakeDuty[1]>0);
    for(unsigned c=2;c<5;++c) assert(fakeDuty[c]==0);
    sensorOK=false; tick(); stopped(); sensorOK=true; calibrate();
    send("ARM"); send("HOLD 0.2 0.5 0 3000"); tick();
    for(int i=0;i<11;++i) tick(100,false); stopped();
    puts("Integration firmware tests passed: five motor isolation, both signs, STOP, lease, IMU/pressure faults, bounds, hold.");
}
