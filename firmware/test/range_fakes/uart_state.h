#pragma once
#include <stdint.h>
#include <deque>
int uartNumber=-1,uartRx=-1,uartTx=-1,uartBaud=0,uartEnds=0,openDrainPin=-1;
std::deque<uint8_t> uartInput,uartOutput;
