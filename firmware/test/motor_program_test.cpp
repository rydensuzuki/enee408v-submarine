#include <Arduino.h>
#include <assert.h>
uint32_t fakeMillis=0;
unsigned fakeDuty[8]={0};
int fakePins[40]={0};
FakeSerial Serial;
#include "../src/motor_test.cpp"
void send(const char* text) {
    char buf[160]; snprintf(buf,sizeof(buf),"%s",text); command(buf);
}
void advance(unsigned ms) {
    for (unsigned n=0;n<ms;n+=10) { fakeMillis+=10; loop(); }
}
void assertStopped() { for (unsigned i=0;i<5;++i) assert(fakeDuty[i]==0); }
int main() {
    setup(); assert(!armed); assertStopped();
    send("MOTOR HL 0.2 1000"); advance(100); assertStopped();
    send("ARM"); send("MOTOR HL 0.2 1000"); advance(200);
    assert(fakeDuty[0]>0); for(unsigned i=1;i<5;++i) assert(fakeDuty[i]==0);
    send("STATUS"); advance(800); assertStopped(); assert(!armed);
    send("ARM"); send("MOTOR HL 0.2 2000"); advance(500); assert(fakeDuty[0]>0);
    send("STOP"); assertStopped(); assert(!armed);
    send("ARM"); send("AXIS HEAVE 0.2 1000"); advance(500);
    assert(fakeDuty[2]>0 && fakeDuty[3]>0 && fakeDuty[0]==0 && fakeDuty[4]==0);
    send("MOTOR LAT -0.2 1000"); advance(500);
    assert(fakeDuty[2]==0 && fakeDuty[3]==0 && fakeDuty[4]>0);
    send("MOTOR HL nan 1000"); assertStopped(); assert(!armed);
    send("ARM"); send("MOTOR HL 0.2 3001"); assertStopped(); assert(!armed);
    send("ARM"); send("MOTOR HL 0.2 1000 EXTRA"); assertStopped(); assert(!armed);
    send("ARM"); send("MOTOR HL 0.2 1000"); advance(500);
    for (unsigned i=0;i<160;++i) Serial.input.push_back('A'); Serial.input.push_back('\n');
    advance(100); assertStopped(); assert(!armed);
    send("ARM"); send("MOTOR HL 0.2 1000");
    for(unsigned i=0;i<10000;++i) Serial.input.push_back(' ');
    advance(1100); assertStopped(); assert(!armed);
    puts("Motor program tests passed: boot, arming, pulse deadlines, STOP, replacement, malformed input, serial flood.");
}
