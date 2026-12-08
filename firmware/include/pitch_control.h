#pragma once
#include <math.h>
namespace pitch_control {
struct V { float x,y,z; };
inline float dot(V a,V b){return a.x*b.x+a.y*b.y+a.z*b.z;}
inline V cross(V a,V b){return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}
inline bool unit(V &v){float n=sqrtf(dot(v,v));if(!isfinite(n)||n<1e-6f)return false;v={v.x/n,v.y/n,v.z/n};return true;}
inline float angle(V zero,V direction,V current){return atan2f(dot(current,direction),dot(current,zero))*57.2957795f;}
inline bool reference(V zero,V up,V &direction){float d=dot(zero,up);direction={up.x-d*zero.x,up.y-d*zero.y,up.z-d*zero.z};float degrees=acosf(fminf(1,fmaxf(-1,d)))*57.2957795f;return degrees>=5&&degrees<=60&&unit(direction);}
inline float effort(float degrees){return isfinite(degrees)?fminf(.30f,fmaxf(0,degrees*.01f)):0;}
}
