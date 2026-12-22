// SPDX-License-Identifier: Apache-2.0
// Standalone synthetic source. Frame counts frozen from the v6 shadow fixture.
// Only OW-SIM to OW-LAT at logic level. No clock or feedback from a machine.
#pragma once
#include <stdint.h>

enum { FRAME_COUNT = 95, RATE = 100000, HIGH_BIT = 256, WINDOW_BIT = 512, VALID_BIT = 1024 };

static inline unsigned exposure_tick(unsigned frame) {
    return 200 + (RATE * frame + 1) / 3;
}

typedef struct {
    unsigned tick, frame;
    int position[4];
} pattern;

static inline uint16_t next_sample(pattern *s) {
    static const unsigned quad[4] = {0, 1, 3, 2};
    unsigned t = s->tick++;
    if (s->frame == FRAME_COUNT) return VALID_BIT;
    unsigned i = s->frame;
    unsigned edge = exposure_tick(i);
    int dy = i < 34 ? 0 : i == 34 ? 92 : i == 35 ? 115 : 120;
    int goal[] = {(int)i * 1000, dy, -dy, dy / 2};
    unsigned tag = (100 + i) & 31;
    unsigned bits = VALID_BIT | WINDOW_BIT | ((tag ^ (tag >> 1)) << 11);
    for (unsigned j = 0; j < 4; ++j) {
        if (t % 24 == 0) {
            s->position[j] += (goal[j] > s->position[j]) - (goal[j] < s->position[j]);
        }
        bits |= quad[(unsigned)s->position[j] & 3] << (2 * j);
    }
    if (t >= edge && t < edge + 8) bits |= HIGH_BIT;
    if (t == edge + 40) s->frame++;
    return (uint16_t)bits;
}
