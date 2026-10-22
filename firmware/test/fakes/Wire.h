#pragma once
struct FakeWire { void begin(unsigned,unsigned) {} void setClock(unsigned) {} void setTimeOut(unsigned) {} };
extern FakeWire Wire;
