#pragma once
// ADXL345 relative tilt guard. Reference is captured at each explicit ARM.
namespace waterimu {
bool okay=false,referenced=false;
float tilt=0,ref[3]={0,0,1},g[3]={0,0,1};
uint32_t last=0;
bool rd(uint8_t reg,uint8_t* b,uint8_t n){
 Wire.beginTransmission(0x53);Wire.write(reg);
 if(Wire.endTransmission(false))return false;
 if(Wire.requestFrom(uint8_t(0x53),n)!=n)return false;
 for(unsigned i=0;i<n;++i){b[i]=Wire.read();}
 return true;
}
bool wr(uint8_t reg,uint8_t val){Wire.beginTransmission(0x53);Wire.write(reg);Wire.write(val);return Wire.endTransmission()==0;}
void init(){uint8_t id=0;okay=rd(0,&id,1)&&id==0xE5&&wr(0x31,0x08)&&wr(0x2C,0x0A)&&wr(0x2D,0x08);}
void poll(){
 if(millis()-last<100)return;
 last=millis();uint8_t b[6];
 if(!okay||!rd(0x32,b,6)){okay=false;return;}
 float norm=0;for(unsigned i=0;i<3;++i){g[i]=int16_t(uint16_t(b[2*i])|(uint16_t(b[2*i+1])<<8));norm+=g[i]*g[i];}
 norm=sqrtf(norm);if(norm<180||norm>330){okay=false;return;}
 for(float &v:g)v/=norm;
 if(referenced){float dot=0;for(unsigned i=0;i<3;++i)dot+=g[i]*ref[i];tilt=acosf(constrain(dot,-1.0f,1.0f))*57.29578f;}
}
void reference(){poll();referenced=true;for(unsigned i=0;i<3;++i)ref[i]=g[i];tilt=0;}
}
