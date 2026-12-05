#pragma once
#include <stdint.h>
extern bool imuBusOK;
struct FakeWire {
    uint8_t address=0,reg=0; bool first=true;
    void begin(unsigned,unsigned) {} void setClock(unsigned) {} void setTimeOut(unsigned) {}
    void beginTransmission(uint8_t a) { address=a; first=true; }
    void write(uint8_t b) { if(first) reg=b; first=false; }
    int endTransmission(bool=true) { return imuBusOK?0:1; }
    int requestFrom(uint8_t a,uint8_t count) { address=a; return imuBusOK?count:0; }
    int read() { return reg==0x0F?(address==0x6B?0x68:0x3D):0; }
};
extern FakeWire Wire;
