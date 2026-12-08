#pragma once
#include <stdint.h>
extern bool wireOkay;
extern int16_t fakeAccel[3];
struct FakeWire {
 uint8_t reg=0;unsigned writes=0,index=0;
 void begin(int,int){} void setClock(int){} void setTimeOut(int){}
 void beginTransmission(int){writes=0;}
 void write(uint8_t b){if(!writes)reg=b;writes++;}
 int endTransmission(bool=true){return wireOkay?0:4;}
 uint8_t requestFrom(uint8_t,uint8_t n){index=0;return wireOkay?n:0;}
 uint8_t read(){if(reg==0)return 0xE5;unsigned i=index++;return (uint16_t(fakeAccel[i/2])>>(8*(i%2)))&255;}
};
extern FakeWire Wire;
