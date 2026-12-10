#include <assert.h>
#include <Arduino.h>
#include <Wire.h>
uint32_t fakeMillis=0;
unsigned fakeDuty[8]={}; int fakePins[40]={};
FakeSerial Serial; FakeWire Wire;
bool sensorOK=false; float sensorPressure=1013.25f;
#define WATER_DESKTOP_TEST
#include "../src/water_class_suite.cpp"

void send(const char* text) { char line[128]; strcpy(line,text); command(line); }
void tick() { fakeMillis+=100; loop(); }
void ping() { send("PING"); }
void stopped() {
    assert(mode==Mode::Idle);
    for(unsigned i=0;i<5;++i) assert(fakeDuty[i]==0);
}
void zero() {
    sensorPressure=1013.25f; send("ZERO");
    for(unsigned i=0;i<25;++i) tick();
    assert(zeroed);
}
void lower() { sensorPressure=1032.8f; tick(); }
void drive() { ping(); send("DRIVE .25 -.25"); tick(); }

int main() {
    setup(); stopped();
    send("ARM"); stopped();
    ping(); send("BENCH HL 1.01 3000"); stopped();
    ping(); send("BENCH HL 1.00 3001"); stopped();
    const unsigned fullPwm = (1u<<PWM_BITS)-1;
    ping(); send("BENCH HL 1.00 3000");
    for (unsigned i=0; i<300; ++i) {
        if (i%20==0) ping();
        fakeMillis+=10;
        loop();
        if (i==219) {
            assert(mode==Mode::Bench && fakeDuty[0]==fullPwm);
            for (unsigned j=1; j<5; ++j) assert(fakeDuty[j]==0);
        }
    }
    stopped();
    ping(); send("BENCH HL 0.25 900"); tick();
    assert(mode==Mode::Bench && fakeDuty[0]>0);
    for(unsigned i=1;i<5;++i) assert(fakeDuty[i]==0);
    for(unsigned i=0;i<8;++i) { ping(); tick(); }
    stopped();
    ping(); send("BENCH HR 0.25 900"); tick();
    for(unsigned i=0;i<8;++i) tick();
    stopped();
    ping(); send("BENCH LAT -1.0 3000");
    for(unsigned i=0;i<220;++i) { fakeMillis+=10; ping(); loop(); }
    assert(mode==Mode::Bench && fakeDuty[4]==fullPwm && motors[4].actual()==-1.0f);
    send("STOP"); stopped();

    sensorOK=true; send("INIT"); zero();
    ping(); send("ARM LIVE"); stopped();
    lower(); ping(); send("ARM"); assert(mode==Mode::Wet);
    for (unsigned i=0; i<55; ++i) {
        ping(); send("DRIVE 1 -1"); tick();
    }
    assert(fakeDuty[2]==fullPwm && fakeDuty[3]==fullPwm);
    assert(motors[2].actual()==1.0f && motors[3].actual()==-1.0f);
    assert(fakeDuty[0]==0 && fakeDuty[1]==0 && fakeDuty[4]==0);
    ping(); send("DRIVE 1.01 1"); stopped();
    lower(); ping(); send("ARM LIVE"); assert(mode==Mode::Wet);
    for(unsigned i=0;i<1700;++i) drive();
    assert(mode==Mode::Wet && fakeDuty[2]>0 && fakeDuty[3]>0);
    assert(fakePins[MOTOR_PINS[2].in1]==HIGH && fakePins[MOTOR_PINS[3].in2]==HIGH);
    assert(fakeDuty[0]==0 && fakeDuty[1]==0 && fakeDuty[4]==0);
    sensorPressure=1014.25f; tick(); stopped();
    lower(); ping(); send("DRIVE .25 .25"); stopped();
    ping(); send("ARM"); drive();
    for(unsigned i=0;i<4;++i) { ping(); tick(); }
    stopped();
    ping(); send("ARM LIVE"); drive();
    sensorOK=false; tick(); stopped();
    puts("Class suite passed: bench without Bar30, one channel, deadlines, dry-arm rejection, sustained wet control, surfacing and stale pressure.");
}
