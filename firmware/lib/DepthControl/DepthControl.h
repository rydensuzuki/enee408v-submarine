#pragma once
#include <math.h>
namespace heave {
inline float clamp(float x,float lo,float hi) { return fmaxf(lo,fminf(hi,x)); }
struct DepthPI {
    float kp=0,ki=0,integral=0;
    void reset() { integral=0; }
    // Positive error requests downward thrust. Integral stores effort, not error.
    float update(float error,float dt,float limit) {
        float candidate=integral+ki*error*dt;
        float trial=kp*error+candidate;
        if ((trial<=limit && trial>=-limit) || (trial>limit && error<0) || (trial<-limit && error>0))
            integral=clamp(candidate,-limit,limit);
        return clamp(kp*error+integral,-limit,limit);
    }
};
}
