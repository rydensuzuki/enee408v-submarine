#include <BenchCore.h>
#include <assert.h>
#include <stdio.h>
#include <limits>
int main() {
    float out[5]; bench::mix(.2f,0,.1f,0,.05f,.3f,out);
    assert(fabsf(out[0]-.2f)<1e-6f && fabsf(out[2]-.15f)<1e-6f && fabsf(out[3]-.05f)<1e-6f);
    bench::mix(.3f,0,0,.3f,0,.3f,out);
    assert(out[0]==0 && fabsf(out[1]-.3f)<1e-6f);
    float n; assert(!bench::number("nan",n)); assert(!bench::number("inf",n));
    assert(!bench::number("0.2junk",n)); assert(bench::number("-0.2",n));
    uint32_t duration; assert(!bench::duration("-1",3000,duration));
    assert(!bench::duration("3001",3000,duration)); assert(!bench::duration("0",3000,duration));
    assert(bench::duration("3000",3000,duration));
    assert(bench::elapsed(10,UINT32_MAX-9,20));
    float pressure=1013.f+997.f*9.80665f*.3f/100.f;
    assert(fabsf(bench::depthMeters(pressure,1013,997)-.3f)<1e-5f);
    bench::Ramp r; r.target=.2f; r.update(100,.4f,.5f,150); assert(fabsf(r.actual-.2f)<1e-6f);
    r.target=-.2f; r.update(200,.4f,.5f,150); assert(r.actual==0);
    r.update(300,.1f,.5f,150); assert(r.actual==0);
    r.update(350,.1f,.5f,150); assert(r.actual<0);
    r.stop(400); r.target=.2f; r.update(450,.1f,.5f,150); assert(r.actual==0);
    r.update(550,.1f,.5f,150); assert(r.actual>0);
    bench::LineReader lines; bool rejected=false, recovered=false;
    for (unsigned i=0;i<150;++i) lines.accept('A',[&](char*){});
    lines.accept('\n',[&](char* s){rejected=s==nullptr;});
    lines.accept('X',[&](char*){}); lines.accept('\n',[&](char* s){recovered=s && !strcmp(s,"X");});
    assert(rejected && recovered);
    puts("Core tests passed: mixer, parsing, timer wrap, depth units, reversal, overflow.");
}
