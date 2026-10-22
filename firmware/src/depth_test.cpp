#include <Arduino.h>
#include <Wire.h>
#include <MS5837.h>
#include <BenchCore.h>
#include <MotorDriver.h>
#include "board_config.h"
MS5837 sensor;
MotorDriver disabledMotors[5];
bench::LineReader lines;
bool ready=false, zeroing=false, zeroed=false;
unsigned samples=0;
double pressureSum=0;
float baseline=0;
uint32_t lastSample=0;
bool present() { Wire.beginTransmission(0x76); return Wire.endTransmission()==0; }
void initialize() {
    ready=present() && sensor.init();
    zeroed=false; zeroing=false;
    if (ready) { sensor.setModel(DEPTH_SENSOR_MODEL); sensor.setFluidDensity(WATER_DENSITY); }
    Serial.println(DEPTH_SENSOR_MODEL==0?"# SENSOR MODEL BAR30 / MS5837-30BA":"# SENSOR MODEL BAR02 / MS5837-02BA");
    Serial.println(ready?"# SENSOR READY; place face in air and send ZERO":"# ERROR sensor init; check wiring then send INIT");
}
void command(char* line) {
    if (!line) { Serial.println("# ERROR line too long"); return; }
    char* save=nullptr; char* name=strtok_r(line," \t",&save);
    if (!name) return;
    if (strtok_r(nullptr," \t",&save)) { Serial.println("# ERROR unexpected argument"); return; }
    if (!strcmp(name,"INIT")) initialize();
    else if (!strcmp(name,"ZERO") && ready) {
        zeroing=true; zeroed=false; samples=0; pressureSum=0;
        Serial.println("# ZERO collecting 25 samples; keep sensing face in air");
    } else if (!strcmp(name,"STATUS")) Serial.printf("# ready=%d zeroed=%d zeroing=%d baseline_mbar=%.3f\n",ready,zeroed,zeroing,baseline);
    else if (!strcmp(name,"HELP")) Serial.println("# INIT | ZERO | STATUS | HELP; readings stream automatically");
    else Serial.println("# ERROR unknown command or sensor not ready");
}
void setup() {
    // Unified wiring: explicitly disable every connected motor channel.
    for (unsigned i=0;i<5;++i) {
        disabledMotors[i].begin(MOTOR_PINS[i],i);
        disabledMotors[i].stop(millis());
    }
    Serial.begin(115200);
    Wire.begin(DEPTH_SDA,DEPTH_SCL); Wire.setClock(100000); Wire.setTimeOut(50);
    Serial.println("# PRESSURE standalone depth test; unified pin map v4; all motors held off");
    initialize();
    Serial.println("timestamp_ms,pressure_mbar,temperature_c,depth_m,valid,status");
}
void loop() {
    for (unsigned n=0;n<32 && Serial.available();++n) lines.accept(char(Serial.read()),command);
    uint32_t now=millis();
    if (!bench::elapsed(now,lastSample,DEPTH_INTERVAL_MS)) return;
    lastSample=now;
    if (!ready) return;
    if (!present()) {
        ready=false; zeroed=false; zeroing=false;
        Serial.printf("%lu,nan,nan,nan,0,DISCONNECTED\n",static_cast<unsigned long>(millis())); return;
    }
    sensor.read(); // Standalone only: upstream library blocks ~40 ms.
    float p=sensor.pressure(), t=sensor.temperature();
    bool plausible=present() && isfinite(p) && isfinite(t) && p>=700 && p<=2000 && t>=0 && t<=50;
    // ACK and plausibility checks are NOT a per-conversion integrity guarantee.
    // Upstream read() has no success return; see docs before closed-loop use.
    const char* state="NOT_ZEROED";
    if (!plausible) {
        if (zeroing) { zeroing=false; zeroed=false; }
        state="INVALID";
    } else if (zeroing) {
        pressureSum+=p; ++samples; state="ZEROING";
        if (samples==ZERO_SAMPLES) {
            baseline=float(pressureSum/samples); zeroed=true; zeroing=false;
            Serial.printf("# ZERO COMPLETE baseline_mbar=%.3f\n",baseline); state="OK";
        }
    } else if (zeroed) state="OK";
    float depth=(plausible && zeroed)?bench::depthMeters(p,baseline,WATER_DENSITY):NAN;
    Serial.printf("%lu,%.3f,%.3f,%.5f,%d,%s\n",static_cast<unsigned long>(millis()),p,t,depth,plausible&&zeroed,state);
}
