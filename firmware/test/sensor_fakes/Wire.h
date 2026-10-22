#pragma once
struct CheckedFakeWire {
 int ends=0, requests=0, failEnd=0, shortRequest=0;
 void beginTransmission(int) {} void write(int) {}
 int endTransmission() { return ++ends==failEnd?2:0; }
 int requestFrom(int,int n) { return ++requests==shortRequest?n-1:n; }
 int read() { return 0; }
};
extern CheckedFakeWire Wire;
