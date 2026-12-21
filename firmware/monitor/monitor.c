// SPDX-License-Identifier: Apache-2.0
// Passive OW-MON A monitor. No commands, welding outputs or machine permissions.
#include <stdio.h>
#include "pico/stdlib.h"

int main(void) {
    for (unsigned pin = 2; pin <= 8; ++pin) {
        gpio_init(pin);
        gpio_set_dir(pin, GPIO_IN);
        gpio_pull_up(pin);
    }
    stdio_init_all();
    unsigned seq = 0;
    while (true) {
        unsigned active = (~gpio_get_all() >> 2) & 0x7fu;
        printf("OWMON1,%u,%llu,%u\n", seq++,
               (unsigned long long)time_us_64(), active);
        sleep_ms(20);
    }
}
