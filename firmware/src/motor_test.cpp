#include <Arduino.h>
#include <BenchCore.h>
#include <MotorDriver.h>
#include "board_config.h"
MotorDriver motors[5];
bench::LineReader lines;
bool armed=false, ready=false, active=false, live=false;
constexpr uint32_t LIVE_LEASE_MS=1000;
uint32_t lastHeartbeat=0;
uint32_t pulseStart=0,pulseDuration=0,lastUpdate=0;
const char* names[]={"HL","HR","VL","VR","LAT"};
void stopAll() {
    for (auto& m:motors) m.stop(millis());
    active=false; armed=false; live=false;
}
void status() {
    Serial.println("# CAP LIVE1 lease_ms=1000");
    Serial.printf("# armed=%d active=%d limit=%.2f\n",armed,active,BENCH_MAX_EFFORT);
    for (unsigned i=0;i<5;++i) Serial.printf("# %s actual=%.3f\n",names[i],motors[i].actual());
}
void help() {
    Serial.println("# HELP | STATUS | ARM | STOP | DISARM");
    Serial.println("# MOTOR HL|HR|VL|VR|LAT effort duration_ms");
    Serial.println("# AXIS SURGE|SWAY|HEAVE|YAW|ROLL effort duration_ms");
    Serial.println("# MIX surge sway heave yaw roll duration_ms");
    Serial.println("# New pulse replaces ALL previous outputs. Completion disarms.");
    Serial.println("# SET HL HR VL VR LAT: signed efforts; ARM first; PING renews 1000 ms lease");
}
void command(char* line) {
    if (!line) { stopAll(); Serial.println("# ERROR line too long; disarmed"); return; }
    char* tokens[9]; unsigned count=0; char* save=nullptr;
    for (char* t=strtok_r(line," \t",&save);t;t=strtok_r(nullptr," \t",&save)) {
        if (count==9) { stopAll(); Serial.println("# ERROR too many arguments"); return; }
        tokens[count++]=t;
    }
    if (!count) return;
#ifdef MOTOR_QUICK_DIAGNOSTIC
    if (count==2 && !strcmp(tokens[0],"SNAP")) {
        uint32_t tag=0;
        if (!bench::duration(tokens[1],999,tag)) {
            stopAll(); Serial.println("# ERROR invalid status tag"); return;
        }
        int duty[5];
        for (unsigned i=0;i<5;++i) duty[i]=int(lroundf(100*motors[i].actual()));
        Serial.printf("@%lu %d %d %d %d %d %d %d\n",static_cast<unsigned long>(tag),armed,active,
                      duty[0],duty[1],duty[2],duty[3],duty[4]);
        return;
    }
#endif
    if (count==1 && (!strcmp(tokens[0],"STOP")||!strcmp(tokens[0],"DISARM"))) {
        stopAll(); Serial.println("# STOPPED and disarmed"); return;
    }
    if (count==1 && !strcmp(tokens[0],"HELP")) { help(); return; }
    if (count==1 && !strcmp(tokens[0],"STATUS")) { status(); return; }
    if (count==1 && !strcmp(tokens[0],"ARM")) {
        stopAll(); armed=ready; Serial.println(armed?"# ARMED":"# ERROR driver init"); return;
    }
    if (count==1 && !strcmp(tokens[0],"PING")) {
        if (armed && active && live && !bench::elapsed(millis(),lastHeartbeat,LIVE_LEASE_MS)) {
            lastHeartbeat=millis(); Serial.println("# ALIVE");
        } else { stopAll(); Serial.println("# ERROR live lease inactive; disarmed"); }
        return;
    }
    if (count==6 && !strcmp(tokens[0],"SET")) {
        float values[5]; bool okay=true;
        for (unsigned i=0;i<5;++i)
            okay=bench::number(tokens[i+1],values[i]) && fabsf(values[i])<=BENCH_MAX_EFFORT && okay;
        if (!okay) { stopAll(); Serial.println("# ERROR command rejected; disarmed"); return; }
        if (!armed) { Serial.println("# ERROR send ARM first"); return; }
        if (live && bench::elapsed(millis(),lastHeartbeat,LIVE_LEASE_MS)) {
            stopAll(); Serial.println("# ERROR live lease expired; disarmed"); return;
        }
        for (unsigned i=0;i<5;++i) motors[i].set(values[i]);
        live=true; active=true; lastHeartbeat=millis();
        Serial.println("# LIVE SET"); return;
    }
    float output[5]={0}; uint32_t ms=0; bool valid=false;
    if (count==4 && !strcmp(tokens[0],"MOTOR")) {
        int id=bench::motorId(tokens[1]); float effort=0;
        valid=id>=0 && bench::number(tokens[2],effort) && fabsf(effort)<=BENCH_MAX_EFFORT &&
              bench::duration(tokens[3],MAX_PULSE_MS,ms);
        if (valid) output[id]=effort;
    } else if (count==4 && !strcmp(tokens[0],"AXIS")) {
        const char* axes[]={"SURGE","SWAY","HEAVE","YAW","ROLL"};
        float input[5]={0},effort=0; int id=-1;
        for (int i=0;i<5;++i) if (!strcmp(tokens[1],axes[i])) id=i;
        valid=id>=0 && bench::number(tokens[2],effort) && fabsf(effort)<=BENCH_MAX_EFFORT &&
              bench::duration(tokens[3],MAX_PULSE_MS,ms);
        if (valid) { input[id]=effort; bench::mix(input[0],input[1],input[2],input[3],input[4],BENCH_MAX_EFFORT,output); }
    } else if (count==7 && !strcmp(tokens[0],"MIX")) {
        float input[5]={0}; valid=true;
        for (int i=0;i<5;++i) valid=bench::number(tokens[i+1],input[i]) && fabsf(input[i])<=BENCH_MAX_EFFORT && valid;
        valid=bench::duration(tokens[6],MAX_PULSE_MS,ms) && valid;
        if (valid) bench::mix(input[0],input[1],input[2],input[3],input[4],BENCH_MAX_EFFORT,output);
    }
    if (!valid) { stopAll(); Serial.println("# ERROR command rejected; disarmed"); return; }
    if (!armed) { Serial.println("# ERROR send ARM first"); return; }
    for (unsigned i=0;i<5;++i) motors[i].set(output[i]);
    pulseStart=millis(); pulseDuration=ms; active=true; live=false;
    Serial.printf("# PULSE %lu ms\n",static_cast<unsigned long>(ms));
}
void setup() {
    Serial.begin(115200); ready=true;
    for (unsigned i=0;i<5;++i) ready=motors[i].begin(MOTOR_PINS[i],i) && ready;
    stopAll(); lastUpdate=millis();
    Serial.println("# ESP32 DRI0041 MOTOR TEST; startup disarmed"); help();
}
void loop() {
    uint32_t now=millis();
    if (active && live && bench::elapsed(now,lastHeartbeat,LIVE_LEASE_MS)) {
        stopAll(); Serial.println("# LIVE TIMEOUT; disarmed");
    }
    if (active && !live && bench::elapsed(now,pulseStart,pulseDuration)) {
        stopAll(); Serial.println("# PULSE COMPLETE; disarmed");
    }
    // Bound serial work so flooding cannot starve pulse expiry checks.
    for (unsigned n=0;n<32 && Serial.available();++n) lines.accept(char(Serial.read()),command);
    now=millis();
    if (active && ((live && bench::elapsed(now,lastHeartbeat,LIVE_LEASE_MS)) ||
                   (!live && bench::elapsed(now,pulseStart,pulseDuration)))) {
        bool expiredLive=live; stopAll();
        if (expiredLive) Serial.println("# LIVE TIMEOUT; disarmed");
    }
    if (bench::elapsed(now,lastUpdate,10)) {
        float dt=fminf(uint32_t(now-lastUpdate)/1000.0f,0.05f); lastUpdate=now;
        for (auto& m:motors) m.update(now,dt);
    }
}
