// SPDX-License-Identifier: Apache-2.0
#include "pico/stdlib.h"
#include "hardware/adc.h"
#include "bench.h"

int main() {
    for (unsigned pin=2;pin<=17;pin++) {
        gpio_init(pin);
        gpio_set_dir(pin,GPIO_IN);
        if (pin<10) gpio_pull_up(pin);
        else gpio_pull_down(pin);
    }
    adc_init();
    for(unsigned pin=26;pin<=28;pin++) adc_gpio_init(pin);
    stdio_init_all();
    bench::Shadow logic;
    for(;;) {
        uint32_t raw[3]={};
        for(unsigned channel=0;channel<3;channel++){
            adc_select_input(channel);
            (void)adc_read();
            for(unsigned i=0;i<bench::samples;i++) raw[channel]+=adc_read();
        }
        uint32_t now=to_ms_since_boot(get_absolute_time());
        uint32_t inputs=(~gpio_get_all()>>2)&0xffu;
        logic.step(now,inputs,raw);
        char msg[wis::kMaxResp]={};
        for(unsigned i=0;i<64;i++){
            int b=getchar_timeout_us(0);
            if (b<0) break;
            if(logic.command(static_cast<char>(b),now,msg,sizeof(msg))) printf("BENCH %s\n",msg);
        }
        while(logic.event(msg,sizeof(msg))) printf("BENCH %s\n",msg);
        sleep_us(850);
    }
}
