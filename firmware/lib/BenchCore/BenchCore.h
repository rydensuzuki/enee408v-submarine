#pragma once
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
namespace bench {
constexpr unsigned MOTOR_COUNT = 5;
inline int motorId(const char* name) {
    const char* names[] = {"HL", "HR", "VL", "VR", "LAT"};
    for (unsigned i=0;i<MOTOR_COUNT;++i) if (!strcmp(name,names[i])) return i;
    return -1;
}
inline bool number(const char* s, float& out) {
    if (!s || !*s) return false;
    char* end; errno=0; out=strtof(s,&end);
    return end!=s && *end=='\0' && errno!=ERANGE && isfinite(out);
}
inline bool duration(const char* s, uint32_t max, uint32_t& out) {
    if (!s || !*s) return false;
    for (const char* p=s;*p;++p) if (*p<'0'||*p>'9') return false;
    char* end; errno=0; unsigned long n=strtoul(s,&end,10);
    if (*end || errno==ERANGE || !n || n>max) return false;
    out=static_cast<uint32_t>(n); return true;
}
inline bool elapsed(uint32_t now,uint32_t start,uint32_t interval) {
    return uint32_t(now-start)>=interval;
}
// Geometry sign convention must be verified on the mounted motors.
// Positive: forward, right sway, down heave, positive yaw, positive roll.
inline void mix(float surge,float sway,float heave,float yaw,float roll,
                float limit,float out[5]) {
    out[0]=surge-yaw; out[1]=surge+yaw;
    out[2]=heave+roll; out[3]=heave-roll; out[4]=sway;
    float peak=limit;
    for (unsigned i=0;i<5;++i) peak=fmaxf(peak,fabsf(out[i]));
    if (peak>limit) for (unsigned i=0;i<5;++i) out[i]*=limit/peak;
}
inline float depthMeters(float pressureMbar,float surfaceMbar,float density) {
    return (pressureMbar-surfaceMbar)*100.0f/(density*9.80665f);
}
// State-only ramp, independent of GPIO, allowing desktop tests.
struct Ramp {
    float actual=0, target=0;
    int previousSign=0;
    bool waiting=false;
    uint32_t stoppedAt=0;
    void stop(uint32_t now) {
        if (actual!=0) { previousSign=actual>0?1:-1; stoppedAt=now; waiting=true; }
        actual=target=0;
    }
    void update(uint32_t now,float dt,float rate,uint32_t reversePause) {
        int desired=target>0?1:target<0?-1:0;
        if (actual==0 && desired!=0 && desired!=previousSign && waiting &&
            !elapsed(now,stoppedAt,reversePause)) return;
        float destination=(actual*target<0)?0:target;
        float step=rate*dt;
        if (actual<destination) actual=fminf(actual+step,destination);
        else if (actual>destination) actual=fmaxf(actual-step,destination);
        if (actual==0 && previousSign!=0 && !waiting) { stoppedAt=now; waiting=true; }
        if (actual!=0) { previousSign=actual>0?1:-1; waiting=false; }
    }
};
// Fixed-size line parser. Overflow rejects the ENTIRE line, not a prefix.
class LineReader {
    char data[128]; unsigned used=0; bool overflow=false;
public:
    template<class Callback> void accept(char ch, Callback callback) {
        if (ch=='\r') return;
        if (ch=='\n') {
            data[used]=0; callback(overflow?nullptr:data);
            used=0; overflow=false;
        } else if (used<sizeof(data)-1 && !overflow) data[used++]=ch;
        else overflow=true;
    }
};
}
