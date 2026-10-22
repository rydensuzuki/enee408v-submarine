#pragma once
#include <deque>
struct CheckedFakeWire {
 std::deque<int> input;
 int ends=0, requests=0, failEnd=0, shortRequest=0;
 void beginTransmission(int) {} void write(int) {}
 int endTransmission() { return ++ends==failEnd?2:0; }
 int requestFrom(int,int n) { return ++requests==shortRequest?n-1:n; }
 int read() { if(input.empty()) return 0;int b=input.front();input.pop_front();return b; }
};
extern CheckedFakeWire Wire;
