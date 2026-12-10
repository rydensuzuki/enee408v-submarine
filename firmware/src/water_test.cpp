#include <Arduino.h>
#include <Wire.h>
#include <MS5837.h>
#include <BenchCore.h>
#include <MotorDriver.h>
#include <DepthControl.h>
#include "board_config.h"
#ifndef WATER_PRESSURE_ONLY
#include "water_imu.h"
#endif
#ifndef WATER_DESKTOP_TEST
#include <esp_task_wdt.h>
#endif
uint32_t waterPing=0,waterSession=0;
bool waterLease=false;
#ifdef INTEGRATION_TEST
#include "integration_imu.h"
uint32_t lastPing=0;
int selectedMotor=-1;
#endif
// Unified wiring: only VL/VR actuate; other connected motor channels are held off.
MS5837 sensor;
MotorDriver vertical[2];
MotorDriver inactive[3];
bench::LineReader lines;
heave::DepthPI controller;
bool ready=false,drivers=false,zeroed=false,zeroing=false,armed=false,valid=false;
unsigned samples=0;
double sum=0;
float baseline=0,depth=NAN,pressure=NAN,temp=NAN,target=0,effort=0,threshold=0;
uint32_t lastSample=0,lastGood=0,lastMotor=0,started=0,durationMs=0,pulseMs=0,pulseStarted=0;
enum Mode { IDLE,PULSE,TRIGGER,HOLD };
Mode mode=IDLE;
bool fired=false,above=false,previousSide=false;
#ifdef WATER_PRESSURE_ONLY
constexpr float LIMIT=WATER_MAX_EFFORT;
void reportCapability() {
    Serial.printf("# CAP WATER4 pressure_only=1 lease_ms=750 limit=%.2f\n",LIMIT);
}
bool attitudeOkay() { return true; }
bool depthAllowed(float reading) { return isfinite(reading); }
#else
constexpr float LIMIT=0.25f;
constexpr float MAX_DEPTH=0.35f;
bool attitudeOkay() { return waterimu::okay && waterimu::tilt<=25; }
bool depthAllowed(float reading) { return reading>=0.03f && reading<=MAX_DEPTH; }
#endif
void stop(const char* reason) {
    for(auto& m:vertical) m.stop(millis());
    for(auto& m:inactive) m.stop(millis());
#ifdef INTEGRATION_TEST
    selectedMotor=-1;
#endif
    armed=false; mode=IDLE; controller.reset(); waterLease=false;
    Serial.printf("# STOP %s\n",reason);
}
void initSensor() {
    stop("INIT"); zeroed=zeroing=valid=false;
    ready=sensor.init();
    if(ready) { sensor.setModel(DEPTH_SENSOR_MODEL); sensor.setFluidDensity(WATER_DENSITY); }
    Serial.println(DEPTH_SENSOR_MODEL==0?"# SENSOR MODEL BAR30 / MS5837-30BA":"# SENSOR MODEL BAR02 / MS5837-02BA");
    Serial.println(ready?"# SENSOR READY; ZERO in air":"# ERROR sensor init");
}
void command(char* line) {
    if(!line) { stop("line overflow"); return; }
    char* t[9]; unsigned n=0; char* save=nullptr;
    for(char* p=strtok_r(line," \t",&save);p;p=strtok_r(nullptr," \t",&save)) {
        if(n==9) { stop("too many arguments"); return; } t[n++]=p;
    }
    if(!n) return;
#ifdef INTEGRATION_TEST
    if(n==1 && !strcmp(t[0],"PING")) { lastPing=millis(); return; }
    if(n==1 && !strcmp(t[0],"STATUS")) Serial.println("# CAP INTEGRATION1 lease_ms=1000");
#endif
    if(n==1 && !strcmp(t[0],"PING")) { waterPing=millis(); return; }
#ifdef WATER_PRESSURE_ONLY
    if(n==1 && !strcmp(t[0],"STATUS")) reportCapability();
#else
    if(n==1 && !strcmp(t[0],"STATUS")) Serial.printf("# CAP WATER1 lease_ms=750 limit=0.25 max_depth=0.35 tilt_deg=%.2f imu_ok=%d\n",waterimu::tilt,waterimu::okay);
#endif
    if(n==1 && (!strcmp(t[0],"STOP") || !strcmp(t[0],"DISARM"))) { stop("operator"); return; }
    if(n==1 && !strcmp(t[0],"INIT")) { initSensor(); return; }
    if(n==1 && !strcmp(t[0],"ZERO") && ready) {
#ifndef WATER_PRESSURE_ONLY
        waterimu::reference();
#endif
        stop("ZERO"); zeroed=valid=false; zeroing=true; sum=0; samples=0; return;
    }
    if(n==1 && !strcmp(t[0],"STATUS")) {
        Serial.printf("# armed=%d mode=%d valid=%d zeroed=%d depth=%.4f limit=%.2f\n",armed,mode,valid,zeroed,depth,LIMIT); return;
    }
    if(n==1 && !strcmp(t[0],"ARM")) {
        stop("rearm"); armed=drivers && valid && zeroed && !bench::elapsed(millis(),lastGood,350) && depthAllowed(depth);
#ifdef INTEGRATION_TEST
        armed=armed && !bench::elapsed(millis(),lastPing,1000) && integration_imu::ready && !bench::elapsed(millis(),integration_imu::lastGood,250);
#endif
        armed=armed && millis()-waterPing<750 && attitudeOkay();
#ifndef WATER_PRESSURE_ONLY
        armed=armed && waterimu::referenced;
#endif
        waterLease=armed; waterSession=millis();
        Serial.println(armed?"# ARMED":"# ERROR not ready"); return;
    }
    if(n==2 && !strcmp(t[0],"DRIVE")) {
        float u=0;
        if(!armed || !waterLease || !bench::number(t[1],u) || fabsf(u)>LIMIT) { stop("invalid drive"); return; }
        mode=PULSE; effort=u; durationMs=350; started=millis(); return;
    }
    if(!armed || mode!=IDLE) { stop("arm first; stop before changing test"); return; }
    float a=0; uint32_t ms=0;
#ifdef INTEGRATION_TEST
    if(n==4 && !strcmp(t[0],"MOTOR") && bench::number(t[2],a) && fabsf(a)<=LIMIT && bench::duration(t[3],3000,ms)) {
        const char* names[]={"HL","HR","VL","VR","LAT"};
        selectedMotor=-1;
        for(int i=0;i<5;++i) if(!strcmp(t[1],names[i])) selectedMotor=i;
        if(selectedMotor<0) { stop("invalid motor"); return; }
        mode=PULSE; effort=a; durationMs=ms;
    } else
#endif
    if(n==3 && !strcmp(t[0],"PULSE") && bench::number(t[1],a) && fabsf(a)<=LIMIT && bench::duration(t[2],1200,ms)) {
        mode=PULSE; effort=a; durationMs=ms;
    } else { stop("invalid command"); return; }
    started=millis(); Serial.println("# TEST START");
}
void setup() {
#ifndef WATER_DESKTOP_TEST
    esp_task_wdt_init(2,true); esp_task_wdt_add(nullptr);
#endif
    Serial.begin(115200);
    drivers=true;
    const unsigned idleIds[]={0,1,4};
    for(unsigned i=0;i<3;++i) {
        drivers=inactive[i].begin(MOTOR_PINS[idleIds[i]],i+2) && drivers;
        inactive[i].stop(millis());
    }
    for(unsigned i=0;i<2;++i) drivers=vertical[i].begin(MOTOR_PINS[i+2],i) && drivers;
    stop("boot");
    Wire.begin(DEPTH_SDA,DEPTH_SCL); Wire.setClock(100000); Wire.setTimeOut(10);
#ifndef WATER_PRESSURE_ONLY
    waterimu::init();
#endif
    initSensor(); lastMotor=lastSample=millis();
#ifdef INTEGRATION_TEST
    Serial.println("# CAP INTEGRATION1 lease_ms=1000");
#endif
#ifdef WATER_PRESSURE_ONLY
    reportCapability();
    Serial.println("# HEAVE: only VL/VR actuate; verify the installed thrust direction");
#else
    Serial.println("# CAP WATER1 lease_ms=750 limit=0.25 max_depth=0.35");
    Serial.println("# HEAVE: unified pin map v4; only VL/VR actuate; positive effort must thrust DOWN");
#endif
    Serial.println("# Commands: INIT | ZERO in AIR | STATUS | PING | ARM | STOP | DRIVE effort");
    Serial.println("timestamp_ms,pressure_mbar,temperature_c,depth_m,valid,mode,target_m,vl,vr");
}
void loop() {
#ifndef WATER_DESKTOP_TEST
    esp_task_wdt_reset();
#endif
#ifdef INTEGRATION_TEST
    // Check the lease both before and after potentially blocking I2C acquisition.
    if(armed && bench::elapsed(millis(),lastPing,1000)) stop("USB heartbeat lost");
    integration_imu::loop();
    if(armed && (!integration_imu::ready || bench::elapsed(millis(),integration_imu::lastGood,250))) stop("IMU unavailable");
    if(armed && bench::elapsed(millis(),lastPing,1000)) stop("USB heartbeat lost");
#endif
    uint32_t now=millis();
#ifndef WATER_PRESSURE_ONLY
    waterimu::poll();
#endif
    now=millis();
    if(waterLease && (now-waterPing>=750 || now-waterSession>=150000 || !attitudeOkay())) stop("water lease, runtime or attitude fault");
    if(mode!=IDLE && (bench::elapsed(now,started,durationMs) || bench::elapsed(now,lastGood,350))) stop("deadline or stale sensor");
    for(unsigned i=0;i<32 && Serial.available();++i) lines.accept(char(Serial.read()),command);
    now=millis();
    if(ready && bench::elapsed(now,lastSample,100)) {
        uint32_t sampleStart=now;
        float dt=uint32_t(now-lastSample)*0.001f; lastSample=now;
        bool ok=sensor.read();
        now=millis(); pressure=sensor.pressure(); temp=sensor.temperature();
        ok=ok && uint32_t(now-sampleStart)<150 && isfinite(pressure) && isfinite(temp) && pressure>=700 && pressure<=2000 && temp>=0 && temp<=50;
        if(!ok) { ready=zeroed=zeroing=valid=false; depth=NAN; stop("sensor failure; INIT and ZERO required"); }
        else {
            if(zeroing) {
                sum+=pressure;
                if(++samples==25) { baseline=float(sum/samples); zeroed=true; zeroing=false; Serial.println("# ZERO COMPLETE"); }
            }
            valid=zeroed; lastGood=now;
            depth=valid?bench::depthMeters(pressure,baseline,WATER_DENSITY):NAN;
            if(mode!=IDLE && bench::elapsed(now,started,durationMs)) stop("deadline");
            if(waterLease && (!depthAllowed(depth) || millis()-waterPing>=750 || !attitudeOkay())) stop("water depth, lease or attitude fault");
            float u=0;
            if(mode==PULSE) u=effort;
            if(mode==TRIGGER) {
                bool side=above?depth>=threshold:depth<=threshold;
                if(!fired && side && !previousSide) { fired=true; pulseStarted=now; Serial.println("# TRIGGER FIRED"); }
                previousSide=side;
                if(fired) {
                    if(bench::elapsed(now,pulseStarted,pulseMs)) stop("trigger pulse complete");
                    else u=effort;
                }
            }
            if(mode==HOLD) u=controller.update(target-depth,fminf(dt,0.2f),LIMIT);
#ifdef INTEGRATION_TEST
            if(armed && bench::elapsed(now,lastPing,1000)) stop("USB heartbeat lost");
            if(selectedMotor>=0 && mode==PULSE) {
                vertical[0].set(selectedMotor==2?u:0); vertical[1].set(selectedMotor==3?u:0);
                inactive[0].set(selectedMotor==0?u:0); inactive[1].set(selectedMotor==1?u:0); inactive[2].set(selectedMotor==4?u:0);
            } else
#endif
            for(auto& m:vertical) m.set(mode==IDLE?0:u,LIMIT);
        }
#ifdef INTEGRATION_TEST
        Serial.printf("# OUTPUTS %.3f %.3f %.3f %.3f %.3f\n",inactive[0].actual(),inactive[1].actual(),vertical[0].actual(),vertical[1].actual(),inactive[2].actual());
#endif
        Serial.printf("%lu,%.3f,%.3f,%.5f,%d,%d,%.3f,%.3f,%.3f\n",(unsigned long)now,pressure,temp,depth,valid,mode,target,vertical[0].actual(),vertical[1].actual());
    }
    now=millis();
    if(waterLease && (now-waterPing>=750 || now-waterSession>=150000 || !attitudeOkay())) stop("water lease, runtime or attitude fault");
    if(mode!=IDLE && (bench::elapsed(now,started,durationMs) || bench::elapsed(now,lastGood,350))) stop("deadline or stale sensor");
    if(bench::elapsed(now,lastMotor,10)) {
        float dt=fminf(uint32_t(now-lastMotor)*0.001f,0.05f); lastMotor=now;
        for(auto& m:vertical) m.update(now,dt);
#ifdef INTEGRATION_TEST
        for(auto& m:inactive) m.update(now,dt);
        if(bench::elapsed(now,lastPing,1000) && armed) stop("USB heartbeat lost");

#endif
    }
}
