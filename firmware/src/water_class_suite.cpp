#include <Arduino.h>
#include <Wire.h>
#include <MS5837.h>
#include <BenchCore.h>
#include <MotorDriver.h>
#include "board_config.h"
#ifndef WATER_DESKTOP_TEST
#include <esp_task_wdt.h>
#endif

namespace {
enum class Mode { Idle, Wet, Bench };
constexpr uint32_t LeaseMs = 750, DriveMs = 350, BenchMs = MAX_PULSE_MS, SessionMs = 150000;
constexpr float ArmDepthM = .03f, SurfaceStopM = .015f;
constexpr float WetMaxEffort = WATER_MAX_EFFORT, BenchMaxEffort = WATER_MAX_EFFORT;
MS5837 sensor;
MotorDriver motors[5];
bench::LineReader reader;
Mode mode = Mode::Idle;
bool driversReady = false, sensorReady = false, zeroed = false, zeroing = false;
uint32_t lastPing = 0, armedAt = 0, lastDrive = 0, pulseAt = 0, pulseLength = 0;
uint32_t lastSample = 0, lastGood = 0, lastUpdate = 0;
bool pingSeen = false, driving = false, continuous = false;
unsigned zeroCount = 0;
float zeroSum = 0, surface = 0, depth = NAN;

void stop(const char* reason) {
    for (auto& motor : motors) motor.stop(millis());
    mode = Mode::Idle;
    driving = continuous = false;
    Serial.printf("# STOP %s\n", reason);
}

void initPressure() {
    zeroed = zeroing = false;
    depth = NAN;
    sensorReady = sensor.init();
    if (sensorReady) sensor.setModel(DEPTH_SENSOR_MODEL);
}

void status() {
    // The legacy limit field is the fallback for runners that predate per-mode limits.
    Serial.printf("# CAP WATER4 pressure_only=1 lease_ms=750 limit=%.2f suite=1 telemetry=2 bench_max_ms=%lu wet_limit=%.2f bench_limit=%.2f\n",
                  BENCH_MAX_EFFORT, static_cast<unsigned long>(BenchMs), WetMaxEffort, BenchMaxEffort);
    Serial.printf("# armed=%d mode=%d zeroed=%d sensor=%d\n",
                  mode != Mode::Idle, int(mode), zeroed, sensorReady);
}

bool effort(const char* token, float& value, float limit) {
    return bench::number(token, value) && fabsf(value) <= limit;
}

void command(char* line) {
    if (!line) { stop("line overflow"); return; }
    char* tokens[4];
    unsigned count = 0;
    char* save = nullptr;
    for (char* t = strtok_r(line, " \t", &save); t; t = strtok_r(nullptr, " \t", &save)) {
        if (count == 4) { stop("too many arguments"); return; }
        tokens[count++] = t;
    }
    if (!count) return;
    const char* action = tokens[0];
    const uint32_t now = millis();
    if (count == 1 && !strcmp(action, "STOP")) { stop("operator"); return; }
    if (count == 1 && !strcmp(action, "STATUS")) { status(); return; }
    if (count == 1 && !strcmp(action, "PING")) { pingSeen = true; lastPing = now; return; }

    if (count == 2 && !strcmp(action, "SNAP")) {
        uint32_t tag;
        if (!bench::duration(tokens[1], 9999, tag)) { stop("invalid status tag"); return; }
        int duty[5];
        for (unsigned i = 0; i < 5; ++i) duty[i] = int(lroundf(100 * motors[i].actual()));
        Serial.printf("@%lu %d %d %d %d %d %d\n", static_cast<unsigned long>(tag), int(mode),
                      duty[0], duty[1], duty[2], duty[3], duty[4]);
        return;
    }
    if (mode == Mode::Idle && count == 1 && !strcmp(action, "INIT")) {
        initPressure(); return;
    }
    if (mode == Mode::Idle && count == 1 && !strcmp(action, "ZERO") && sensorReady) {
        zeroed = false; zeroing = true; zeroSum = 0; zeroCount = 0; return;
    }
    const bool leased = pingSeen && now - lastPing < LeaseMs;
    if (mode == Mode::Idle && !strcmp(action, "ARM") &&
        (count == 1 || (count == 2 && !strcmp(tokens[1], "LIVE")))) {
        if (!driversReady || !leased || !zeroed || !isfinite(depth) ||
            depth < ArmDepthM || now-lastGood>=DriveMs) {
            stop("wet arm refused"); return;
        }
        mode = Mode::Wet; armedAt = now; continuous = count == 2;
        Serial.println("# ARMED"); return;
    }
    if (mode == Mode::Wet && leased && (count == 2 || count == 3) && !strcmp(action, "DRIVE")) {
        float left, right;
        if (!effort(tokens[1], left, WetMaxEffort) || (count == 3 && !effort(tokens[2], right, WetMaxEffort))) {
            stop("invalid wet effort"); return;
        }
        motors[2].set(left, WetMaxEffort);
        motors[3].set(count == 3 ? right : left, WetMaxEffort);
        lastDrive = now; driving = true; return;
    }
    if (mode == Mode::Idle && !zeroing && driversReady && leased && count == 4 && !strcmp(action, "BENCH")) {
        const int channel = bench::motorId(tokens[1]);
        float value;
        if (channel < 0 || !effort(tokens[2], value, BenchMaxEffort) || !bench::duration(tokens[3], BenchMs, pulseLength)) {
            stop("invalid bench pulse"); return;
        }
        mode = Mode::Bench; pulseAt = now;
        motors[channel].set(value, BenchMaxEffort); return;
    }
    stop("command refused");
}

void samplePressure(uint32_t now) {
    if (mode == Mode::Bench || !sensorReady || now-lastSample<100) return;
    lastSample = now;
    bool good = sensor.read();
    const float pressure = sensor.pressure(), temperature = sensor.temperature();
    now = millis();
    if (!good || now-lastSample>=150 || !isfinite(pressure) || pressure<700 || pressure>2000 ||
        !isfinite(temperature) || temperature<0 || temperature>50) {
        sensorReady = zeroed = zeroing = false;
        depth = NAN;
        stop("Bar30 failure"); return;
    }
    lastGood = now;
    if (zeroing) {
        zeroSum += pressure;
        if (++zeroCount == ZERO_SAMPLES) {
            surface = zeroSum / ZERO_SAMPLES;
            zeroed = true; zeroing = false;
            Serial.println("# ZERO COMPLETE");
        }
    }
    depth = zeroed ? bench::depthMeters(pressure, surface, WATER_DENSITY) : NAN;
    if (mode == Mode::Wet && (!isfinite(depth) || depth <= SurfaceStopM))
        stop("surfaced");
    Serial.printf("%lu,%.3f,%.3f,%.5f,%d,%d,0,%.3f,%.3f,%.3f,%.3f,%.3f\n", static_cast<unsigned long>(now),
                  pressure, temperature, depth, zeroed, int(mode), motors[2].actual(), motors[3].actual(),
                  motors[0].actual(), motors[1].actual(), motors[4].actual());
}

void expire(uint32_t now) {
    if (mode != Mode::Idle && now-lastPing>=LeaseMs) { stop("heartbeat expired"); return; }
    if (mode == Mode::Bench && now-pulseAt>=pulseLength) stop("bench pulse complete");
    if (mode == Mode::Wet && ((!continuous && now-armedAt>=SessionMs) || now-lastGood>=DriveMs ||
        (driving && now-lastDrive>=DriveMs))) stop("wet time or pressure deadline");
}
} // namespace

void setup() {
#ifndef WATER_DESKTOP_TEST
    esp_task_wdt_init(2, true);
    esp_task_wdt_add(nullptr);
#endif
    Serial.begin(115200);
    driversReady = true;
    for (unsigned i=0; i<5; ++i) driversReady = motors[i].begin(MOTOR_PINS[i],i) && driversReady;
    stop("boot");
    Wire.begin(DEPTH_SDA,DEPTH_SCL);
    Wire.setClock(100000);
    Wire.setTimeOut(10);
    initPressure();
    status();
}

void loop() {
#ifndef WATER_DESKTOP_TEST
    esp_task_wdt_reset();
#endif
    expire(millis());
    for (unsigned i=0; i<32 && Serial.available(); ++i) reader.accept(char(Serial.read()),command);
    samplePressure(millis());
    const uint32_t now = millis();
    expire(now);
    if (now-lastUpdate >= 10) {
        const float dt = fminf((now-lastUpdate)*.001f,.05f);
        lastUpdate = now;
        for (auto& motor : motors) motor.update(now,dt);
    }
}
