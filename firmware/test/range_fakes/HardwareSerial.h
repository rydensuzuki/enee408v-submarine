#pragma once
#include <stdint.h>
#include <deque>
extern int uartNumber,uartRx,uartTx,uartBaud,uartEnds;
extern std::deque<uint8_t> uartInput,uartOutput;
class HardwareSerial {
public:
    explicit HardwareSerial(int n) { uartNumber=n; }
    void begin(int baud,int,int rx,int tx) { uartBaud=baud;uartRx=rx;uartTx=tx; }
    void end() { ++uartEnds;uartInput.clear(); }
    bool available() { return !uartInput.empty(); }
    int read() { if(uartInput.empty()) return -1;int b=uartInput.front();uartInput.pop_front();return b; }
    unsigned write(uint8_t b) { uartOutput.push_back(b);return 1; }
    explicit operator bool() const { return true; }
};
