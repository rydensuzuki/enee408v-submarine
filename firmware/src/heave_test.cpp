#include <Arduino.h>
#include <Wire.h>
#include <MS5837.h>
#include <BenchCore.h>
#include <MotorDriver.h>
#include <DepthControl.h>
#include "board_config.h"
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
constexpr float LIMIT=0.40f,MAX_DEPTH=0.60f; // Fixture envelope; adjust to your tank before testing.
void stop(const char* reason) {
    for(auto& m:vertical) m.stop(millis());
    for(auto& m:inactive) m.stop(millis());
#ifdef INTEGRATION_TEST
    selectedMotor=-1;
#endif
    armed=false; mode=IDLE; controller.reset();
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
    if(n==1 && (!strcmp(t[0],"STOP") || !strcmp(t[0],"DISARM"))) { stop("operator"); return; }
    if(n==1 && !strcmp(t[0],"INIT")) { initSensor(); return; }
    if(n==1 && !strcmp(t[0],"ZERO") && ready) {
        stop("ZERO"); zeroed=valid=false; zeroing=true; sum=0; samples=0; return;
    }
    if(n==1 && !strcmp(t[0],"STATUS")) {
        Serial.printf("# armed=%d mode=%d valid=%d zeroed=%d depth=%.4f limit=%.2f max_depth=%.2f\n",armed,mode,valid,zeroed,depth,LIMIT,MAX_DEPTH); return;
    }
    if(n==1 && !strcmp(t[0],"ARM")) {
        stop("rearm"); armed=drivers && valid && zeroed && !bench::elapsed(millis(),lastGood,350) && depth>=-0.05f && depth<=MAX_DEPTH;
#ifdef INTEGRATION_TEST
        armed=armed && !bench::elapsed(millis(),lastPing,1000) && integration_imu::ready && !bench::elapsed(millis(),integration_imu::lastGood,250);
#endif
        Serial.println(armed?"# ARMED":"# ERROR not ready"); return;
    }
    if(!armed || mode!=IDLE) { stop("arm first; stop before changing test"); return; }
    float a=0,b=0,c=0; uint32_t ms=0,window=0;
#ifdef INTEGRATION_TEST
    if(n==4 && !strcmp(t[0],"MOTOR") && bench::number(t[2],a) && fabsf(a)<=LIMIT && bench::duration(t[3],3000,ms)) {
        const char* names[]={"HL","HR","VL","VR","LAT"};
        selectedMotor=-1;
        for(int i=0;i<5;++i) if(!strcmp(t[1],names[i])) selectedMotor=i;
        if(selectedMotor<0) { stop("invalid motor"); return; }
        mode=PULSE; effort=a; durationMs=ms;
    } else
#endif
    if(n==3 && !strcmp(t[0],"PULSE") && bench::number(t[1],a) && fabsf(a)<=LIMIT && bench::duration(t[2],3000,ms)) {
        mode=PULSE; effort=a; durationMs=ms;
    } else if(n==6 && !strcmp(t[0],"TRIGGER") && (!strcmp(t[1],"ABOVE") || !strcmp(t[1],"BELOW")) &&
        bench::number(t[2],a) && a>=0 && a<=MAX_DEPTH && bench::number(t[3],b) && fabsf(b)<=LIMIT &&
        bench::duration(t[4],3000,ms) && bench::duration(t[5],30000,window)) {
        mode=TRIGGER; above=!strcmp(t[1],"ABOVE"); threshold=a; effort=b; pulseMs=ms; durationMs=window; fired=false;
        previousSide=above?depth>=threshold:depth<=threshold;
    } else if(n==5 && !strcmp(t[0],"HOLD") && bench::number(t[1],a) && a>=0.05f && a<=MAX_DEPTH-0.05f &&
        bench::number(t[2],b) && b>=0 && b<=10 && bench::number(t[3],c) && c>=0 && c<=10 && bench::duration(t[4],30000,ms)) {
        mode=HOLD; target=a; controller.kp=b; controller.ki=c; controller.reset(); durationMs=ms;
    } else { stop("invalid command"); return; }
    started=millis(); Serial.println("# TEST START");
}
void setup() {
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
    initSensor(); lastMotor=lastSample=millis();
#ifdef INTEGRATION_TEST
    Serial.println("# CAP INTEGRATION1 lease_ms=1000");
#endif
    Serial.println("# HEAVE: unified pin map v4; only VL/VR actuate; positive effort must thrust DOWN");
    Serial.println("# INIT | ZERO | STATUS | ARM | STOP | PULSE effort ms | TRIGGER ABOVE|BELOW depth_m effort pulse_ms window_ms | HOLD depth_m kp ki ms");
    Serial.println("timestamp_ms,pressure_mbar,temperature_c,depth_m,valid,mode,target_m,vl,vr");
}
void loop() {
#ifdef INTEGRATION_TEST
    // Check the lease both before and after potentially blocking I2C acquisition.
    if(armed && bench::elapsed(millis(),lastPing,1000)) stop("USB heartbeat lost");
    integration_imu::loop();
    if(armed && (!integration_imu::ready || bench::elapsed(millis(),integration_imu::lastGood,250))) stop("IMU unavailable");
    if(armed && bench::elapsed(millis(),lastPing,1000)) stop("USB heartbeat lost");
#endif
    uint32_t now=millis();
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
            if(valid && (depth< -0.05f || depth>MAX_DEPTH)) stop("depth outside fixture envelope");
            if(mode!=IDLE && bench::elapsed(now,started,durationMs)) stop("deadline");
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
            for(auto& m:vertical) m.set(mode==IDLE?0:u);
        }
#ifdef INTEGRATION_TEST
        Serial.printf("# OUTPUTS %.3f %.3f %.3f %.3f %.3f\n",inactive[0].actual(),inactive[1].actual(),vertical[0].actual(),vertical[1].actual(),inactive[2].actual());
#endif
        Serial.printf("%lu,%.3f,%.3f,%.5f,%d,%d,%.3f,%.3f,%.3f\n",(unsigned long)now,pressure,temp,depth,valid,mode,target,vertical[0].actual(),vertical[1].actual());
    }
    now=millis();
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
