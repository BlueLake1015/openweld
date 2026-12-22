// SPDX-License-Identifier: Apache-2.0
// OW-SIM bench fixture only. One USB request, one pattern, no repeats.
#include "pico/stdlib.h"
#include "hardware/clocks.h"
#include "hardware/pio.h"
#include "pattern.h"

static uint32_t pair(pattern *s) {
    uint32_t low = next_sample(s);
    return low | ((uint32_t)next_sample(s) << 16);
}

int main(void) {
    stdio_init_all();
    while (getchar() != 'T') tight_loop_contents();
    PIO io = pio0;
    const unsigned sm = 0;
    uint16_t instruction = pio_encode_out(pio_pins, 16);
    const struct pio_program loop = {.instructions=&instruction, .length=1, .origin=-1};
    unsigned offset = pio_add_program(io, &loop);
    pio_sm_config cfg = pio_get_default_sm_config();
    sm_config_set_out_pins(&cfg, 2, 16);
    sm_config_set_wrap(&cfg, offset, offset);
    sm_config_set_clkdiv(&cfg, clock_get_hz(clk_sys)/(float)RATE);
    sm_config_set_out_shift(&cfg, true, true, 32);
    sm_config_set_fifo_join(&cfg, PIO_FIFO_JOIN_TX);
    pio_sm_init(io, sm, offset, &cfg);
    for (unsigned i = 2; i <= 17; i++) pio_gpio_init(io, i);
    pio_sm_set_pins_with_mask(io, sm, 0, 0x3fffc);
    pio_sm_set_consecutive_pindirs(io, sm, 2, 16, true);
    sleep_ms(20);
    pattern s = {0};
    uint32_t stall = 1u << (PIO_FDEBUG_TXSTALL_LSB + sm);
    while (!pio_sm_is_tx_fifo_full(io, sm)) pio_sm_put(io, sm, pair(&s));
    io->fdebug = stall;
    pio_sm_set_enabled(io, sm, true);
    while (s.tick < exposure_tick(FRAME_COUNT - 1) + 150 && !(io->fdebug & stall))
        pio_sm_put_blocking(io, sm, pair(&s));
    // Check before the expected FIFO drain. A late stall in the idle tail is harmless.
    bool failed = (io->fdebug & stall) != 0;
    if (!failed) sleep_ms(2);
    pio_sm_set_enabled(io, sm, false);
    pio_sm_set_pins_with_mask(io, sm, 0, 0x3fffc);
    pio_sm_set_consecutive_pindirs(io, sm, 2, 16, false);
    puts(failed ? "OWSIM1,INVALID,STALL" : "OWSIM1,TEST,100,95");
    while (true) tight_loop_contents();
}
