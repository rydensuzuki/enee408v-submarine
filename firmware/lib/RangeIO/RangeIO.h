#pragma once
#include <Arduino.h>
#include <HardwareSerial.h>
#include <driver/gpio.h>
#include <RangeCore.h>
#include "board_config.h"
// One UART, routed to a DIFFERENT physical TX/RX pair per slot. Never parallel TXs.
class RangePort {
    HardwareSerial uart{1};
    int selected=-1;
public:
    bool select(unsigned index) {
        if(index>=ranging::COUNT) return false;
        if(selected>=0) {
            uart.end();
            // Only the old output is held idle high; input-only RX pins stay inputs.
            digitalWrite(RANGE_PINS[selected].tx,HIGH);
            pinMode(RANGE_PINS[selected].tx,RANGE_PINS[selected].tx==0?OUTPUT_OPEN_DRAIN:OUTPUT);
        }
        // Core 2.x may internally configure/attach default UART pins if -1 is used;
        // always give explicit mapped RX and TX, never use GPIO9/10 (flash).
        uart.begin(115200,SERIAL_8N1,RANGE_PINS[index].rx,RANGE_PINS[index].tx);
        // BOOT button/USB auto-reset can pull GPIO0 low. Open-drain avoids driving
        // against that pull-down; the required external 4.7k to 3V3 supplies idle high.
        if(RANGE_PINS[index].tx==0) gpio_set_direction(GPIO_NUM_0,GPIO_MODE_OUTPUT_OD);
        selected=int(index);
        for(unsigned i=0;i<64 && uart.available();++i) uart.read();
        return bool(uart);
    }
    bool sendCommand() { return uart.write(uint8_t(0x55))==1; }
    int receive(uint8_t& byte) {
        if(!uart.available()) return 0;
        int value=uart.read(); if(value<0) return -1;
        byte=uint8_t(value);return 1;
    }
};
class RangeTelemetry {
    RangePort port;
    ranging::Reader<RangePort> reader{port};
    uint32_t reported[3]={};bool seen[3]={};
public:
    void begin() { reader.begin(millis()); }
    void update() {
        uint32_t now=millis(); reader.update(now);
        const char* names[]={"FRONT","SIDE","REAR"};
        for(unsigned i=0;i<3;++i) {
            const auto& r=reader.readings[i];
            if(r.completed && (!seen[i] || reported[i]!=r.completedAt)) {
                Serial.printf("# RANGE,%lu,%s,%u,%d,%s\n",(unsigned long)r.completedAt,names[i],unsigned(r.mm),r.fresh(now),r.status);
                seen[i]=true;reported[i]=r.completedAt;
            }
        }
    }
};
