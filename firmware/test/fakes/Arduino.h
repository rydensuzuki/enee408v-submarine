#pragma once
#include <stdint.h>
#include <stdio.h>
#include <math.h>
#include <deque>
#define HIGH 1
#define LOW 0
#define OUTPUT 1
extern uint32_t fakeMillis;
extern unsigned fakeDuty[8];
extern int fakePins[40];
inline uint32_t millis() { return fakeMillis; }
inline void pinMode(unsigned,int) {}
inline void digitalWrite(unsigned pin,int value) { fakePins[pin]=value; }
inline double ledcSetup(unsigned,unsigned,unsigned) { return 1000; }
inline void ledcAttachPin(unsigned,unsigned) {}
inline void ledcWrite(unsigned channel,unsigned duty) { fakeDuty[channel]=duty; }
template<class T> T constrain(T value,T low,T high) { return value<low?low:value>high?high:value; }
struct FakeSerial {
    std::deque<char> input;
    void begin(unsigned) {}
    void println(const char*) {}
    template<class... T> void printf(const char*,T...) {}
    bool available() { return !input.empty(); }
    int read() { char ch=input.front(); input.pop_front(); return ch; }
};
extern FakeSerial Serial;
