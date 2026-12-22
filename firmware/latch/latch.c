// SPDX-License-Identifier: Apache-2.0
// Single-shot bench capture. PIO inputs only. USB starts after capture stops.
#include "pico/stdlib.h"
#include "hardware/clocks.h"
#include "hardware/pio.h"
#include "latch.h"

static latch log_data;

int main(void) {
    PIO io=pio0;
    const unsigned sm=0;
    uint16_t instruction=pio_encode_in(pio_pins,16);
    const struct pio_program loop={.instructions=&instruction,.length=1,.origin=-1};
    unsigned offset=pio_add_program(io,&loop);
    for (unsigned pin=2;pin<=17;pin++) {
        pio_gpio_init(io,pin);
        gpio_pull_down(pin);
    }
    pio_sm_set_consecutive_pindirs(io,sm,2,16,false);
    pio_sm_config cfg=pio_get_default_sm_config();
    sm_config_set_in_pins(&cfg,2);
    sm_config_set_wrap(&cfg,offset,offset);
    sm_config_set_clkdiv(&cfg,clock_get_hz(clk_sys)/(float)L_RATE);
    sm_config_set_in_shift(&cfg,true,true,32);
    sm_config_set_fifo_join(&cfg,PIO_FIFO_JOIN_RX);
    pio_sm_init(io,sm,offset,&cfg);
    uint32_t stall=1u<<(PIO_FDEBUG_RXSTALL_LSB+sm);
    io->fdebug=stall;
    pio_sm_set_enabled(io,sm,true);
    while (log_data.state<DONE) {
        uint32_t samples=pio_sm_get_blocking(io,sm);
        for(unsigned i=0;i<2;i++,samples>>=16)
            sample_latch(&log_data,(uint16_t)samples);
        if (io->fdebug&stall) log_data.state=STALLED;
    }
    pio_sm_set_enabled(io,sm,false);
    stdio_init_all();
    while(true) {
        if (getchar()=='R') {
            print_latch(&log_data);
            fflush(stdout);
        }
    }
}
