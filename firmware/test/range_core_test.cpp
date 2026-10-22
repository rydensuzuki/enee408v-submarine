#include <RangeCore.h>
#include <assert.h>
#include <deque>
#include <stdio.h>
struct FakePort {
    unsigned selected=99,commands=0;bool ok=true;
    std::deque<uint8_t> input;
    bool select(unsigned i) { selected=i; input.clear();return ok; }
    bool sendCommand() { ++commands;return ok; }
    int receive(uint8_t& b) { if(input.empty()) return 0;b=input.front();input.pop_front();return 1; }
    void frame(uint16_t mm) {
        input.push_back(0xff);input.push_back(mm>>8);input.push_back(mm&255);
        input.push_back(uint8_t(0xff+(mm>>8)+(mm&255)));
    }
};
int main() {
    ranging::Parser parser;uint16_t mm=0;bool bad=false;
    assert(!parser.accept(0x00,mm,bad));
    for(auto b:{0xff,0x07,0xa1}) assert(!parser.accept(uint8_t(b),mm,bad));
    assert(parser.accept(0xa7,mm,bad) && mm==1953); // Manufacturer's example.
    parser.reset();bad=false;
    for(auto b:{0xff,0x00,0x64,0x00}) parser.accept(uint8_t(b),mm,bad);
    assert(bad);
    for(auto b:{0xff,0x00,0x64}) assert(!parser.accept(uint8_t(b),mm,bad));
    assert(parser.accept(0x63,mm,bad) && mm==100); // Recover after corrupt frame.
    FakePort port;ranging::Reader<FakePort> reader(port);reader.begin(0);
    reader.update(599);assert(port.commands==0);
    reader.update(600);assert(port.selected==0 && port.commands==1);
    port.frame(1953);reader.update(615);
    assert(reader.readings[0].fresh(615) && reader.readings[0].mm==1953);
    reader.update(799);assert(port.commands==1);reader.update(800);assert(port.selected==1);
    port.frame(0);reader.update(815);assert(!reader.readings[1].valid);
    reader.update(1000);assert(port.selected==2);
    reader.update(1100);assert(!reader.readings[2].valid && reader.readings[2].completed);
    reader.update(1200);assert(port.selected==0); // Still round-robin after timeout.
    assert(!reader.readings[0].fresh(2200));
    port.frame(3001);reader.update(1210);assert(!reader.readings[0].valid);
    port.ok=false;reader.update(1400);assert(!reader.readings[1].valid);
    // Startup, slot and timeout math work across millis() wrap.
    FakePort wrap;ranging::Reader<FakePort> wrapped(wrap);wrapped.begin(UINT32_MAX-300);
    wrapped.update(300);assert(wrap.commands==1);
    wrapped.update(401);assert(wrapped.readings[0].completed);
    puts("Range tests passed: reference frame, checksum, resync, sequential slots, timeout, no echo, limits, stale and wrap");
}
