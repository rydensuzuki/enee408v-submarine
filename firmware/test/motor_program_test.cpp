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
    Serial.input.clear(); stopAll();
    send("SET 0.30 0 0 0 0"); assertStopped(); assert(!active);
    send("ARM"); send("SET 0.30 -0.20 0 0 0");
    advance(800); assert(live && active && armed);
    assert(fakeDuty[0]>0 && fakeDuty[1]>0);
    assert(fakePins[26]==HIGH && fakePins[27]==LOW);
    assert(fakePins[13]==LOW && fakePins[23]==HIGH);
    send("PING"); advance(800); assert(active);
    send("SET 0.30 -0.20 0.20 0 0"); advance(100);
    assert(fakeDuty[0]>0 && fakeDuty[1]>0 && fakeDuty[2]>0);
    send("STOP"); assertStopped(); assert(!armed && !live);
    send("PING"); assertStopped(); assert(!armed);
    send("ARM"); send("SET 0.30 0 0 0 0"); advance(900);
    send("STATUS"); advance(100); assertStopped(); assert(!armed && !live);
    send("PING"); assertStopped(); assert(!armed);
    send("ARM"); send("SET 0.30 0 0 0 0"); advance(300);
    send("SET nan 0 0 0 0"); assertStopped(); assert(!armed);
    send("ARM"); send("SET 0.51 0 0 0 0"); assertStopped(); assert(!armed);
    send("ARM"); send("MOTOR HL 0.50 2000"); advance(1100);
    assert(fakeDuty[0]>=511 && fakeDuty[0]<=512); send("STOP"); assertStopped();
    send("ARM"); send("SET 0.50 -0.50 0.45 -0.45 0"); advance(1100);
    // Renew before live lease expires in the next separate test below.
    assertStopped(); assert(!armed);
    send("ARM"); send("SET 0.50 -0.50 0.45 -0.45 0"); advance(600); send("PING"); advance(500);
    assert(fakeDuty[0]>=511 && fakeDuty[1]>=511);
    send("STOP"); assertStopped();
    // Timer-wrap timeout and incoming flood still cannot retain live outputs.
    fakeMillis=UINT32_MAX-500; lastUpdate=fakeMillis;
    send("ARM"); send("SET 0.30 0 0 0 0"); advance(1100);
    assertStopped(); assert(!armed);
    puts("Live control tests passed: output vector, polarity, heartbeat, updates, STOP, timeout, invalid input, timer wrap.");
    puts("Motor program tests passed: boot, arming, pulse deadlines, STOP, replacement, malformed input, serial flood.");
}
