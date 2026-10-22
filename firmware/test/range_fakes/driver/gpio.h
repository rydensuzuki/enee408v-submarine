#pragma once
#define GPIO_NUM_0 0
#define GPIO_MODE_OUTPUT_OD 3
extern int openDrainPin;
inline int gpio_set_direction(int pin,int) { openDrainPin=pin;return 0; }
