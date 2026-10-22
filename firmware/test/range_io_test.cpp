#include <Arduino.h>
#include <assert.h>
uint32_t fakeMillis=0;unsigned fakeDuty[8]={};int fakePins[40]={};FakeSerial Serial;
int uartNumber=-1,uartRx=-1,uartTx=-1,uartBaud=0,uartEnds=0,openDrainPin=-1;
std::deque<uint8_t> uartInput,uartOutput;
#include <RangeIO.h>
bool outputCapable(unsigned pin) { return pin<34 && !(pin>=6&&pin<=11) && pin!=20 && pin!=24 && !(pin>=28&&pin<=31); }
int main() {
    for(const auto& m:MOTOR_PINS) assert(outputCapable(m.pwm)&&outputCapable(m.in1)&&outputCapable(m.in2));
    for(const auto& p:RANGE_PINS) assert(p.rx>=34 && outputCapable(p.tx));
    RangePort port;assert(!port.select(3));
    assert(port.select(0));assert(uartNumber==1 && uartRx==35 && uartTx==0 && uartBaud==115200 && openDrainPin==0);
    assert(port.sendCommand() && uartOutput.back()==0x55);
    assert(port.select(1));assert(uartNumber==1 && uartRx==36 && uartTx==2 && uartEnds==1);
    assert(fakePins[0]==HIGH);
    assert(port.select(2));assert(uartRx==39 && uartTx==12 && uartEnds==2 && fakePins[2]==HIGH);
    uartInput.push_back(0xff);uint8_t b=0;assert(port.receive(b)==1 && b==0xff);assert(port.receive(b)==0);
    puts("Range I/O tests passed: pin roles, UART1 routing, command byte, GPIO0 open-drain and inactive idle");
}
