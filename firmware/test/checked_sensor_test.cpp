#include <assert.h>
#include <stdio.h>
#include <Wire.h>
#include <MS5837.h>
CheckedFakeWire Wire;
int main() {
 MS5837 sensor;
 for(int step=1;step<=4;++step) {
  Wire=CheckedFakeWire{}; Wire.failEnd=step; assert(!sensor.read()); assert(Wire.ends==step);
 }
 for(int step=1;step<=2;++step) {
  Wire=CheckedFakeWire{}; Wire.shortRequest=step; assert(!sensor.read()); assert(Wire.requests==step);
 }
 for(int step=1;step<=8;++step) {
  Wire=CheckedFakeWire{};Wire.failEnd=step;assert(!sensor.init());
 }
 for(int step=1;step<=7;++step) {
  Wire=CheckedFakeWire{};Wire.shortRequest=step;assert(!sensor.init());
 }
 // A disconnected/faulty bus that returns full-length zero bytes must not pass CRC=0.
 Wire=CheckedFakeWire{};assert(!sensor.init());
 Wire=CheckedFakeWire{};
 for(int i=0;i<14;++i)Wire.input.push_back(255);
 assert(!sensor.init());
 Wire=CheckedFakeWire{};
 const unsigned corrupt[]={24577,30486,29567,18859,19084,28653,26841};
 for(unsigned value:corrupt){Wire.input.push_back(value>>8);Wire.input.push_back(value&255);}
 assert(!sensor.init());
 // Live calibration PROM fixture (CRC checked) with a synthetic warm D2.
 Wire=CheckedFakeWire{};
 const unsigned prom[]={24577,30486,29567,18858,19084,28653,26841};
 for(unsigned value:prom) { Wire.input.push_back(value>>8);Wire.input.push_back(value&255); }
 assert(sensor.init());sensor.setModel(MS5837::MS5837_30BA);
 for(unsigned value:{4300000u,28653u*256u+800000u}) {
  Wire.input.push_back((value>>16)&255);Wire.input.push_back((value>>8)&255);Wire.input.push_back(value&255);
 }
 assert(sensor.read());
 // First-order temp=45.59 C, second-order correction=0.09 C.
 assert(fabs(sensor.temperature()-45.50f)<0.001f);
 puts("Checked sensor tests passed: failed writes and short PROM/ADC reads");
}
