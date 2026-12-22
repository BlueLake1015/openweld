// SPDX-License-Identifier: Apache-2.0
// Drive the real latch decoder with independently sampled synthetic GPIO words.
#include <assert.h>
#include "pattern.h"
#include "../latch/latch.h"

static void exercise(int ppm, unsigned fault, int expected) {
    pattern p = {0};
    latch s = {0};
    sample_latch(&s, 0);
    int next = 500000;
    while (p.tick < exposure_tick(94) + 100 && s.state < DONE) {
        unsigned t = p.tick;
        uint16_t bits = next_sample(&p);
        if (fault == 1 && t == 100) bits ^= 3;
        if (fault == 2 && t == 100) bits ^= VALID_BIT;
        if (fault == 3 && t == exposure_tick(50)) bits ^= 2048;
        if (fault == 4 && t >= exposure_tick(10) && t < exposure_tick(10)+8) bits &= ~HIGH_BIT;
        if (fault == 5 && t == exposure_tick(10)+1) bits &= ~HIGH_BIT;
        if (fault == 6 && t == exposure_tick(10)+20) bits &= ~WINDOW_BIT;
        if (fault == 7 && t >= exposure_tick(10)+18 && t < exposure_tick(10)+28) {
            unsigned n = (100 + 11) & 31;
            bits = (bits & 2047) | ((n ^ (n >> 1)) << 11) | (t >= exposure_tick(10)+20 ? HIGH_BIT : 0);
        }
        next -= 1000000;
        while (next < 0) {
            sample_latch(&s, bits);
            next += 1000000 + ppm;
        }
    }
    assert((int)s.state == expected);
    if (expected != DONE) return;
    print_latch(&s);
    assert(s.count == 95);
    for (unsigned i = 0; i < 95; i++) {
        exposure row = s.rows[i];
        assert(row.tag == ((100+i)&31));
        assert(row.position[0] == (int)i*1000);
        assert(row.position[1] == -row.position[2]);
        assert(row.position[3] == row.position[1]/2);
    }
}

int main(void) {
    for (int ppm = -100; ppm <= 100; ppm += 25) exercise(ppm, 0, DONE);
    int errors[] = {PHASE, DISCONNECT, CODE, CODE, WIDTH, LENGTH, DEADLINE};
    for (unsigned i = 0; i < 7; i++) exercise(0, i+1, errors[i]);
}
