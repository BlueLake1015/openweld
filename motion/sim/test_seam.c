// SPDX-License-Identifier: GPL-2.0-only
#include "ow_seam.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
static const ows_limits L = {3, 2, 0.15, 1.5, 5, 0.5, 100};
static ows_seam s;
static void begin(void) { assert(!ows_start(&s, L, 100, 150)); }
static int push(unsigned q, double x, double y, double z, int f, double now) {
    ows_knot k = {x, y, z};
    return ows_push(&s, q, k, f, now);
}
int main(void) {
    unsigned beat = 0;
    // Nominal pass: triangle correction, torch 55 mm behind the newest knot.
    begin();
    unsigned q = 0;
    double worst = 0;
    for (int i = 0; i <= 110000; i++) {
        double x = 40 + i * 0.001;
        while (!s.final && 100 + q <= x + 55) {
            double kx = 100 + q, y = 0.1 * (25 - fabs(kx - 125));
            assert(!push(q + 1, kx, y, -y / 2, kx >= 150, x));
            q++;
        }
        ows_tick(&s, x, s.y, s.z, i % 10 ? beat : ++beat);
        assert(!s.fault);
        if (x > 100) worst = fmax(worst, fabs(s.y - 0.1 * (25 - fabs(x - 125))));
    }
    assert(s.done && q == 51 && worst < 1e-6);
    // Every fault latches and keeps the last correction.
    begin(); assert(push(2, 100, 0, 0, 0, 50) == OWS_SEQUENCE);
    begin(); assert(push(1, 100, 3.1, 0, 0, 50) == OWS_RANGE);
    begin(); assert(push(1, 100, 0, NAN, 0, 50) == OWS_RANGE);
    begin(); assert(push(1, 101, 0, 0, 0, 50) == OWS_SPACING);
    begin(); assert(!push(1, 100, 0, 0, 0, 50)); assert(push(2, 101, 0.2, 0, 0, 50) == OWS_SLOPE);
    begin(); assert(!push(1, 100, 0, 0, 0, 50)); assert(push(2, 102, 0, 0, 0, 50) == OWS_SPACING);
    begin(); assert(push(1, 100, 0, 0, 0, 96) == OWS_LATE);
    begin(); assert(!push(1, 100, 0, 0, 0, 50)); assert(push(2, 101, 0, 0, 1, 50) == OWS_SPACING);
    begin(); ows_tick(&s, 95.1, 0, 0, 1); assert(s.fault == OWS_UNDERRUN);
    begin(); assert(!push(1, 100, 1, 0, 0, 50)); ows_tick(&s, 60, 0, 0, 1); assert(s.y == 1);
    ows_tick(&s, 95.1, 1, 0, 2); assert(s.fault == OWS_UNDERRUN && s.y == 1);
    begin(); for (int i = 0; i < 102; i++) ows_tick(&s, 60, 0, 0, 7); assert(s.fault == OWS_HOST);
    begin(); ows_tick(&s, 60, 0, 0, 1); ows_tick(&s, 59.9, 0, 0, 2); assert(s.fault == OWS_REVERSE);
    begin(); ows_tick(&s, NAN, 0, 0, 1); assert(s.fault == OWS_STATE);
    begin(); for (q = 0; q < 20; q++) assert(!push(q + 1, 100 + q, 1, 0, 0, 50));
    ows_tick(&s, 60, 0, 0, 1); ows_tick(&s, 101, 0.2, 0, 2); assert(s.fault == OWS_LAG);
    assert(!ows_start(&s, L, 0, 4000));
    for (q = 0; q < OWS_CAP; q++) assert(!push(q + 1, q, 0, 0, 0, -50));
    assert(push(q + 1, q, 0, 0, 0, -50) == OWS_FULL);
    ows_limits bad = L; bad.guard = NAN;
    assert(ows_start(&s, bad, 0, 50) == OWS_STATE && push(1, 0, 0, 0, 0, -9) == OWS_STATE);
    puts("Seam correction, ordering, range, timing and latch checks passed");
}
