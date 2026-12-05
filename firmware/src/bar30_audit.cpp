// Motor-off, bounded Bar30 diagnosis. No air zero, ARM or motor command handling.
#include <Arduino.h>
#include <Wire.h>
#include <MS5837.h>
#include "board_config.h"
// Exact upstream v1.1.1 source, renamed to coexist with checked driver.
#undef MS5837_H_BLUEROBOTICS
#define MS5837 OfficialMS5837
#include "../../tools/reference/ms5837-1.1.1/MS5837.cpp"
#undef MS5837
MS5837 checked;
OfficialMS5837 official;
constexpr unsigned SDA_PIN=21,SCL_PIN=22;
void low(unsigned p){digitalWrite(p,LOW);pinMode(p,OUTPUT_OPEN_DRAIN);}
void release(unsigned p){pinMode(p,INPUT_PULLUP);}
bool highClock(){release(SCL_PIN);uint32_t t=micros();while(!digitalRead(SCL_PIN)){if(uint32_t(micros()-t)>10000)return false;}return true;}
void recover(){
 Wire.end();release(SDA_PIN);release(SCL_PIN);delay(2);
 for(unsigned i=0;i<9;++i){low(SCL_PIN);delayMicroseconds(50);highClock();delayMicroseconds(50);}
 low(SCL_PIN);low(SDA_PIN);delayMicroseconds(50);highClock();delayMicroseconds(50);release(SDA_PIN);delayMicroseconds(50);
 Serial.printf("# RECOVERY SDA=%d SCL=%d\n",digitalRead(SDA_PIN),digitalRead(SCL_PIN));
}
void beginWire(unsigned hz){Wire.begin(SDA_PIN,SCL_PIN);Wire.setClock(hz);Wire.setTimeOut(50);delay(20);}
uint8_t crc4(uint16_t* p){uint16_t r=0;p[0]&=0xfff;p[7]=0;for(unsigned i=0;i<16;++i){r^=(i&1)?p[i>>1]&255:p[i>>1]>>8;for(unsigned b=0;b<8;++b)r=(r&0x8000)?uint16_t((r<<1)^0x3000):uint16_t(r<<1);}return (r>>12)&15;}
void rawWire(unsigned hz,unsigned trial){
 Wire.beginTransmission(0x76);unsigned a=Wire.endTransmission();
 Wire.beginTransmission(0x76);Wire.write(0x1e);unsigned reset=Wire.endTransmission();delay(20);
 Serial.printf("# WIRE hz=%u trial=%u address=%u reset=%u\n",hz,trial,a,reset);
 uint16_t p[8]={};bool good=true;
 for(unsigned i=0;i<7;++i){
  Wire.beginTransmission(0x76);Wire.write(0xa0+2*i);unsigned e=Wire.endTransmission();
  unsigned n=e==0?Wire.requestFrom(uint8_t(0x76),uint8_t(2)):0;
  int v=-1;if(n==2){v=Wire.read()<<8;v|=Wire.read();p[i]=v;}else good=false;
  Serial.printf("# WIRE_PROM hz=%u trial=%u index=%u tx=%u bytes=%u value=%d\n",hz,trial,i,e,n,v);
 }
 if(good){unsigned expected=p[0]>>12;bool nonzero=false;for(unsigned i=1;i<=6;++i)nonzero|=p[i]!=0 && p[i]!=0xffff;
  unsigned calculated=crc4(p);Serial.printf("# WIRE_CRC expected=%u actual=%u plausible=%d\n",expected,calculated,nonzero);
 }
 // Independent low-level ADC transactions: address/commands do not use driver math.
 for(unsigned cmd:{0x4au,0x5au}){
  Wire.beginTransmission(0x76);Wire.write(cmd);unsigned e=Wire.endTransmission();delay(25);
  Wire.beginTransmission(0x76);Wire.write(0x00);unsigned re=Wire.endTransmission();
  unsigned n=re==0?Wire.requestFrom(uint8_t(0x76),uint8_t(3)):0;
  long adc=-1;if(n==3){adc=Wire.read();adc=(adc<<8)|Wire.read();adc=(adc<<8)|Wire.read();}
  Serial.printf("# WIRE_ADC cmd=0x%02x tx=%u read_tx=%u bytes=%u raw=%ld\n",cmd,e,re,n,adc);
 }
}
unsigned halfUs=50;
bool startBit(){release(SDA_PIN);if(!highClock())return false;delayMicroseconds(halfUs);if(!digitalRead(SDA_PIN))return false;low(SDA_PIN);delayMicroseconds(halfUs);low(SCL_PIN);return true;}
void stopBit(){low(SCL_PIN);low(SDA_PIN);delayMicroseconds(halfUs);highClock();delayMicroseconds(halfUs);release(SDA_PIN);delayMicroseconds(halfUs);}
bool writeBitByte(uint8_t v){
 for(unsigned i=0;i<8;++i){if(v&0x80)release(SDA_PIN);else low(SDA_PIN);delayMicroseconds(halfUs);if(!highClock())return false;delayMicroseconds(halfUs);low(SCL_PIN);v<<=1;}
 release(SDA_PIN);delayMicroseconds(halfUs);if(!highClock())return false;delayMicroseconds(halfUs);bool ack=!digitalRead(SDA_PIN);low(SCL_PIN);return ack;
}
int readBitByte(bool ack){
 uint8_t v=0;release(SDA_PIN);for(unsigned i=0;i<8;++i){delayMicroseconds(halfUs);if(!highClock())return -1;v=(v<<1)|digitalRead(SDA_PIN);delayMicroseconds(halfUs);low(SCL_PIN);}
 if(ack)low(SDA_PIN);else release(SDA_PIN);delayMicroseconds(halfUs);if(!highClock())return -1;delayMicroseconds(halfUs);low(SCL_PIN);release(SDA_PIN);return v;
}
bool bitCommand(uint8_t cmd){bool ok=startBit()&&writeBitByte(0xec)&&writeBitByte(cmd);stopBit();return ok;}
void rawBits(unsigned half,unsigned trial){
 halfUs=half;
 for(uint8_t address:{uint8_t(0x1e),uint8_t(0x6b)}){
  bool a=startBit()&&writeBitByte(address<<1);stopBit();
  bool w=startBit()&&writeBitByte(address<<1)&&writeBitByte(0x0f);stopBit();
  bool r=startBit()&&writeBitByte((address<<1)|1);int id=r?readBitByte(false):-1;stopBit();
  Serial.printf("# BIT_CONTROL half_us=%u trial=%u address=0x%02x ack=%d write=%d read=%d whoami=%d\n",half,trial,address,a,w,r,id);
 }
 bool ack=startBit()&&writeBitByte(0xec);stopBit();bool reset=bitCommand(0x1e);delay(20);
 Serial.printf("# BITBANG half_us=%u trial=%u address_ack=%d reset_ack=%d\n",half,trial,ack,reset);
 for(unsigned i=0;i<7;++i){
  bool cmd=bitCommand(0xa0+i*2);bool rd=startBit()&&writeBitByte(0xed);int a=-1,b=-1;
  if(rd){a=readBitByte(true);b=readBitByte(false);}stopBit();
  Serial.printf("# BIT_PROM index=%u cmd_ack=%d read_ack=%d value=%d\n",i,cmd,rd,a<0||b<0?-1:(a<<8)|b);
 }
}
void runAudit(){
 Serial.println("# AUDIT_BEGIN motors off; GPIO21 SDA / GPIO22 SCL; no IMU acquisition");
 recover();beginWire(100000);
 unsigned found=0;for(uint8_t a=8;a<120;++a){Wire.beginTransmission(a);if(Wire.endTransmission()==0){Serial.printf("# SCAN_ACK 0x%02x\n",a);++found;}delay(1);}Serial.printf("# SCAN_FOUND %u\n",found);
 for(uint8_t a:{uint8_t(0x1e),uint8_t(0x6b)}){
  Wire.beginTransmission(a);Wire.write(0x0f);unsigned e=Wire.endTransmission();
  unsigned n=e==0?Wire.requestFrom(a,uint8_t(1)):0;int id=n==1?Wire.read():-1;
  Serial.printf("# WIRE_CONTROL address=0x%02x tx=%u bytes=%u whoami=%d\n",a,e,n,id);
 }
 for(unsigned hz:{100000u,50000u,10000u}){
  recover();beginWire(hz);
  for(unsigned i=0;i<3;++i){rawWire(hz,i);delay(100);}
  bool a=checked.init();checked.setModel(MS5837::MS5837_30BA);
  bool b=official.init();official.setModel(OfficialMS5837::MS5837_30BA);
  Serial.printf("# DRIVER hz=%u checked_init=%d official_v111_init=%d\n",hz,a,b);
  if(a){bool ok=checked.read();Serial.printf("# CHECKED_READ ok=%d pressure=%.3f temperature=%.3f\n",ok,checked.pressure(),checked.temperature());}
  if(b){official.read();Serial.printf("# OFFICIAL_UNCHECKED_READ pressure=%.3f temperature=%.3f\n",official.pressure(),official.temperature());}
 }
 recover();for(unsigned half:{50u,100u})for(unsigned i=0;i<3;++i){rawBits(half,i);delay(100);}
 // Last, check a physically reversed Bar30 pair. The IMU is not expected to
 // answer in this orientation; recover and restore normal mapping afterward.
 recover();Wire.begin(22,21);Wire.setClock(10000);Wire.setTimeOut(50);delay(20);
 for(unsigned i=0;i<3;++i){
  Wire.beginTransmission(0x76);unsigned a=Wire.endTransmission();
  Wire.beginTransmission(0x76);Wire.write(0x1e);unsigned r=Wire.endTransmission();delay(20);
  Wire.beginTransmission(0x76);Wire.write(0xa0);unsigned c=Wire.endTransmission();
  unsigned n=c==0?Wire.requestFrom(uint8_t(0x76),uint8_t(2)):0;
  int v=-1;if(n==2){v=Wire.read()<<8;v|=Wire.read();}
  Serial.printf("# REVERSED_PINS trial=%u address=%u reset=%u prom_tx=%u bytes=%u value=%d\n",i,a,r,c,n,v);
 }
 recover();beginWire(100000);Serial.println("# AUDIT_COMPLETE motors remain off");
}
void setup(){
 for(const auto& p:MOTOR_PINS){for(unsigned pin:{p.pwm,p.in1,p.in2}){digitalWrite(pin,LOW);pinMode(pin,OUTPUT);}}
 Serial.begin(115200);delay(1500);runAudit();
}
void loop(){delay(2000);Serial.printf("# AUDIT_IDLE uptime=%lu\n",(unsigned long)millis());}
