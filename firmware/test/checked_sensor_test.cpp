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
 Wire=CheckedFakeWire{}; Wire.failEnd=1; assert(!sensor.init());
 Wire=CheckedFakeWire{}; Wire.shortRequest=1; assert(!sensor.init());
 puts("Checked sensor tests passed: failed writes and short PROM/ADC reads");
}
