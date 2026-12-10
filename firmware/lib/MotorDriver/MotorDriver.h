#pragma once
#include <Arduino.h>
#include <BenchCore.h>
#include "board_config.h"
class MotorDriver {
    MotorPins pins{}; unsigned channel=0;
    bench::Ramp ramp;
    void apply() {
        float output=pins.inverted?-ramp.actual:ramp.actual;
        // PWM off before updating direction; 00 is manufacturer brake state.
        ledcWrite(channel,0);
        digitalWrite(pins.in1,output>0?HIGH:LOW);
        digitalWrite(pins.in2,output<0?HIGH:LOW);
        unsigned duty=unsigned(lroundf(fabsf(output)*((1u<<PWM_BITS)-1)));
        // Respect 5 us minimum enable pulse at this PWM frequency.
        if (duty && float(duty)/((1u<<PWM_BITS)-1)/PWM_HZ < 0.000005f) duty=0;
        ledcWrite(channel,duty);
    }
public:
    bool begin(MotorPins p,unsigned c) {
        pins=p; channel=c;
        digitalWrite(pins.pwm,LOW); pinMode(pins.pwm,OUTPUT);
        digitalWrite(pins.in1,LOW); pinMode(pins.in1,OUTPUT);
        digitalWrite(pins.in2,LOW); pinMode(pins.in2,OUTPUT);
        if (ledcSetup(channel,PWM_HZ,PWM_BITS)==0) return false;
        ledcAttachPin(pins.pwm,channel); apply(); return true;
    }
    void set(float effort, float limit=BENCH_MAX_EFFORT) {
        const float bound=constrain(limit,0.0f,1.0f);
        ramp.target=constrain(effort,-bound,bound);
    }
    void stop(uint32_t now) { ramp.stop(now); apply(); }
    void update(uint32_t now,float dt) { ramp.update(now,dt,RAMP_PER_SECOND,REVERSE_PAUSE_MS); apply(); }
    float actual() const { return ramp.actual; }
};
