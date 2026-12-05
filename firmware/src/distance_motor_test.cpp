#include <Arduino.h>
#include <BenchCore.h>
#include <MotorDriver.h>
#include "board_config.h"
// Temporary profile: I2C devices DISCONNECTED. UART2 RX21, TX22.
HardwareSerial sonar(2);
MotorDriver motors[5];
bench::LineReader lines;
constexpr float LIMIT=.40f;
constexpr uint32_t LEASE=750,STALE=350;
bool drivers=false,armed=false,valid=false,waiting=false,fired=false,previousSide=false,below=false;
uint8_t frame[4]; unsigned used=0;
uint32_t lastPoll=0,pollAt=0,lastGood=0,lastPing=0,lastMotor=0,lastReport=0,started=0,durationMs=0,pulseMs=0,firedAt=0;
float distanceMm=NAN,nearMm=100,farMm=500,nearU=0,farU=.2f,effort=0,threshold=200,requested=0;
int selection=0; // motor 0..4, HEAVE=5, SURGE=6
bool paused=false;unsigned goodStreak=0;
unsigned mode=0; // idle/pulse/mapping/trigger
void stop(const char* why) {
 for(auto& m:motors) m.stop(millis());
 armed=false;mode=0;requested=0;paused=false;goodStreak=0;
 Serial.printf("# STOP %s\n",why);
}
bool fresh(uint32_t now) {return valid && !bench::elapsed(now,lastGood,STALE);}
void status() {
 Serial.printf("# DISTANCE1 armed=%d mode=%u valid=%d limit=%.2f lease_ms=750\n",armed,mode,fresh(millis()),LIMIT);
}
bool continuous(){return mode==2&&durationMs==0;}
void badRange(const char* why) {
 valid=false;distanceMm=NAN;goodStreak=0;
 if(continuous()){
  for(auto& m:motors){m.stop(millis());}
  requested=0;
  if(!paused)Serial.printf("# PAUSED %s; resumes after 3 valid readings\n",why);
  paused=true;
 }else if(armed||mode)stop(why);
}
void receive(uint8_t b,uint32_t now) {
 if(!waiting) return;
 if(!used && b!=0xff) return;
 frame[used++]=b;
 if(used<4) return;
 used=0;
 if(uint8_t(frame[0]+frame[1]+frame[2])!=frame[3]) {waiting=false;badRange("checksum");return;}
 waiting=false;
 unsigned mm=unsigned(frame[1])*256+frame[2];
 if(mm<20 || mm>3000) {badRange("no echo or out of range");return;}
 distanceMm=mm;valid=true;lastGood=now;
 if(paused&&++goodStreak>=3){paused=false;Serial.println("# RESUMED valid range");}
 if(mode==3) {
  bool side=below?distanceMm<=threshold:distanceMm>=threshold;
  if(!fired && side && !previousSide) {fired=true;firedAt=now;Serial.println("# TRIGGER FIRED");}
  previousSide=side;
 }
}
int selected(const char* s) {int i=bench::motorId(s);return i>=0?i:!strcmp(s,"HEAVE")?5:!strcmp(s,"SURGE")?6:-1;}
void command(char* line) {
 if(!line){stop("line overflow");return;}
 char* t[10];unsigned n=0;char* save=nullptr;
 for(char* p=strtok_r(line," \t",&save);p;p=strtok_r(nullptr," \t",&save)){if(n==10){stop("too many arguments");return;}t[n++]=p;}
 if(!n)return;
 if(n==1 && (!strcmp(t[0],"STOP")||!strcmp(t[0],"DISARM"))){stop("operator");return;}
 if(n==1 && !strcmp(t[0],"STATUS")){status();return;}
 if(n==1 && !strcmp(t[0],"PING")){lastPing=millis();return;}
 if(n==1 && !strcmp(t[0],"ARM")){
  stop("rearm");armed=drivers&&fresh(millis());lastPing=millis();
  Serial.println(armed?"# ARMED":"# ERROR fresh range required");return;
 }
 if(!armed||mode){stop("arm first; stop before changing test");return;}
 float a=0,b=0,c=0,d=0;uint32_t ms=0,window=0;int s=n>=2?selected(t[1]):-1;
 if(s<0){stop("invalid motor selection");return;}
 if(n==4&&!strcmp(t[0],"PULSE")&&bench::number(t[2],a)&&fabsf(a)<=LIMIT&&bench::duration(t[3],3000,ms)){
  mode=1;effort=a;durationMs=ms;
 }else if(((n==7&&!strcmp(t[0],"MAP"))||(n==6&&!strcmp(t[0],"FOLLOW")))&&bench::number(t[2],a)&&a>=20&&bench::number(t[3],b)&&b<=3000&&b>a&&
  bench::number(t[4],c)&&fabsf(c)<=LIMIT&&bench::number(t[5],d)&&fabsf(d)<=LIMIT&&c*d>=0&&(n==6||bench::duration(t[6],30000,ms))){
  mode=2;nearMm=a;farMm=b;nearU=c;farU=d;durationMs=ms;
 }else if(n==7&&!strcmp(t[0],"TRIGGER")&&(!strcmp(t[2],"BELOW")||!strcmp(t[2],"ABOVE"))&&
  bench::number(t[3],a)&&a>=20&&a<=3000&&bench::number(t[4],b)&&fabsf(b)<=LIMIT&&bench::duration(t[5],3000,ms)&&bench::duration(t[6],30000,window)){
  mode=3;below=!strcmp(t[2],"BELOW");threshold=a;effort=b;pulseMs=ms;durationMs=window;fired=false;
  previousSide=below?distanceMm<=threshold:distanceMm>=threshold;
 }else{stop("invalid command");return;}
 selection=s;started=millis();paused=false;goodStreak=0;Serial.println("# TEST START");
}
void setup(){
 Serial.begin(115200);drivers=true;
 for(unsigned i=0;i<5;++i) drivers=motors[i].begin(MOTOR_PINS[i],i)&&drivers;
 stop("boot");sonar.begin(115200,SERIAL_8N1,21,22);
 Serial.println("# DISTANCE MOTOR TEST v1; UART2 RX21 TX22; I2C disconnected");status();
 Serial.println("timestamp_ms,range_mm,valid,mode,requested,hl,hr,vl,vr,lat");
}
void loop(){
 uint32_t now=millis();
 if(armed && (bench::elapsed(now,lastPing,LEASE)||(!fresh(now)&&!continuous())))stop("lease or stale range");
 if(continuous()&&!fresh(now))badRange("stale range");
 if(mode&&durationMs&&bench::elapsed(now,started,durationMs))stop("deadline");
 for(unsigned i=0;i<32&&Serial.available();++i)lines.accept(char(Serial.read()),command);
 for(unsigned i=0;i<32&&sonar.available();++i)receive(uint8_t(sonar.read()),now);
 if(waiting&&bench::elapsed(now,pollAt,100)){waiting=false;used=0;badRange("range timeout");}
 if(!waiting&&bench::elapsed(now,lastPoll,100)){
  // Drain unsolicited/late bytes before each single outstanding request.
  for(unsigned i=0;i<64&&sonar.available();++i)sonar.read();
  used=0;sonar.write(uint8_t(0x55));waiting=true;pollAt=lastPoll=now;
 }
 if(mode==3&&fired&&bench::elapsed(now,firedAt,pulseMs))stop("trigger complete");
 requested=0;
 if(mode==1||(mode==3&&fired))requested=effort;
 if(mode==2&&fresh(now)&&!paused)requested=nearU+(farU-nearU)*constrain((distanceMm-nearMm)/(farMm-nearMm),0.0f,1.0f);
 for(unsigned i=0;i<5;++i)motors[i].set(mode&&fresh(now)&&!paused&&(selection==int(i)||(selection==5&&(i==2||i==3))||(selection==6&&i<2))?requested:0);
 if(bench::elapsed(now,lastMotor,10)){
  float dt=fminf(uint32_t(now-lastMotor)*.001f,.05f);lastMotor=now;
  for(auto& m:motors)m.update(now,dt);
 }
 if(bench::elapsed(now,lastReport,100)){
  lastReport=now;
  Serial.printf("%lu,%.1f,%d,%u,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f\n",(unsigned long)now,distanceMm,fresh(now),mode,requested,
   motors[0].actual(),motors[1].actual(),motors[2].actual(),motors[3].actual(),motors[4].actual());
 }
}
