#pragma once
#include <stdint.h>
namespace ranging {
constexpr unsigned COUNT=3;
constexpr uint32_t STARTUP_MS=600,SLOT_MS=200,REPLY_MS=100,STALE_MS=1500;
// SEN0598: 0x55 command; reply FF high low sum; distance in millimetres.
// Sliding window recovers from leading junk, truncated frames and false FF bytes.
class Parser {
    uint8_t data[4]={}; unsigned used=0;
public:
    void reset() { used=0; }
    bool accept(uint8_t byte,uint16_t& distance,bool& badChecksum) {
        if(used<4) data[used++]=byte;
        else { for(unsigned i=0;i<3;++i) data[i]=data[i+1]; data[3]=byte; }
        if(used<4 || data[0]!=0xff) return false;
        if(uint8_t(data[0]+data[1]+data[2])!=data[3]) { badChecksum=true; return false; }
        distance=uint16_t(data[1])*256+data[2]; return true;
    }
};
struct Reading {
    uint16_t mm=0; uint32_t completedAt=0;
    bool valid=false,completed=false;
    const char* status="NOT_READ";
    bool fresh(uint32_t now) const { return valid && uint32_t(now-completedAt)<STALE_MS; }
};
// Port interface: select(index), sendCommand(), receive(byte). All operations bounded;
// receive returns 1 byte, 0 no byte, -1 line error. USB Serial is never used here.
template<class Port> class Reader {
    Port& port; Parser parser;
    unsigned current=0; bool waiting=false,bad=false;
    uint32_t slotAt=0; bool running=false;
    void finish(uint32_t now,const char* status,uint16_t mm,bool valid) {
        Reading& r=readings[current];r.mm=mm;r.valid=valid;r.completed=true;
        r.completedAt=now;r.status=status; waiting=false;
    }
public:
    Reading readings[COUNT];
    explicit Reader(Port& p):port(p) {}
    void begin(uint32_t now) {
        running=true;waiting=false;current=COUNT-1;slotAt=now;
        // unsigned subtraction also makes first slot wait STARTUP_MS.
        startupAt=now; starting=true;
        for(auto& r:readings) r=Reading{};
    }
    uint32_t startupAt=0; bool starting=true;
    void update(uint32_t now) {
        if(!running) return;
        if(starting) { if(uint32_t(now-startupAt)<STARTUP_MS) return; starting=false;slotAt=now-SLOT_MS; }
        if(waiting) {
            if(uint32_t(now-slotAt)>=REPLY_MS) { finish(now,bad?"CHECKSUM":"TIMEOUT",0,false); return; }
            // Bound byte parsing so junk input cannot starve motor control.
            for(unsigned i=0;i<32;++i) {
                uint8_t byte=0;int got=port.receive(byte);
                if(got<0) { finish(now,"UART_ERROR",0,false); return; }
                if(!got) break;
                uint16_t mm=0;
                if(parser.accept(byte,mm,bad)) {
                    finish(now,mm==0?"NO_ECHO":mm<20||mm>3000?"OUT_OF_RANGE":"OK",mm,mm>=20&&mm<=3000);
                    return;
                }
            }
        } else if(uint32_t(now-slotAt)>=SLOT_MS) {
            current=(current+1)%COUNT; slotAt=now;parser.reset();bad=false;
            if(!port.select(current) || !port.sendCommand()) { finish(now,"UART_ERROR",0,false);return; }
            waiting=true;
        }
    }
};
}
