// SPDX-License-Identifier: Apache-2.0
// Passive fixture instrument. GP2..GP9 sampled together at 100 kHz.
#pragma once
#include <stdint.h>
#include <stdio.h>
#include <stdbool.h>

#define CAP_LIMIT 7600u
#define CAP_MAX_TICKS 6000000u
enum cap_status { WAIT_LOW, ARMED, RECORDING, COMPLETE, BAD_EDGE, FIFO_STALL,
                  LOG_FULL, TIMEOUT, OVERLAP, PARTIAL_STROBE };
enum cap_mask { STROBE=16, WINDOW=32, BOTH=192 };
typedef struct {
    uint32_t tick;
    int32_t x, y;
    uint8_t rising, loads;
} cap_row;
typedef struct {
    enum cap_status state;
    uint8_t last;
    int32_t x, y;
    uint32_t tick, size;
    cap_row data[CAP_LIMIT];
} capture;

static inline int step_ab(unsigned old, unsigned next) {
    // 00 -> 01 -> 11 -> 10 -> 00 is positive. 2 denotes an illegal two-bit jump.
    static const int8_t delta[] = {0,1,-1,2,-1,0,2,1,1,2,0,-1,2,-1,1,0};
    return delta[((old&3)<<2)|(next&3)];
}

static inline void cap_sample(capture *c, uint8_t pins) {
    if (c->state >= COMPLETE) return;
    if (c->state == WAIT_LOW && !(pins & (WINDOW|STROBE))) c->state=ARMED;
    if (c->state == ARMED && (pins & WINDOW)) {
        if (c->last & STROBE) {c->state=PARTIAL_STROBE; return;}
        c->state=RECORDING;
    }
    if (c->state == RECORDING) {
        if (c->tick >= CAP_MAX_TICKS) {c->state=TIMEOUT; return;}
        if (c->tick) {
            int dx=step_ab(c->last,pins), dy=step_ab(c->last>>2,pins>>2);
            if (dx==2 || dy==2) {c->state=BAD_EDGE; return;}
            c->x+=dx;
            c->y+=dy;
        }
        bool edge=(pins&STROBE) && !(c->last&STROBE);
        bool end=!(pins&WINDOW);
        if (end && (pins&STROBE)) {c->state=PARTIAL_STROBE; return;}
        if (edge || end || c->tick%1000==0 || ((c->last^pins)&BOTH)) {
            if (c->size==CAP_LIMIT) {c->state=LOG_FULL; return;}
            c->data[c->size++]=(cap_row){c->tick,c->x,c->y,edge,pins>>6};
        }
        if ((pins&BOTH)==BOTH) c->state=OVERLAP;
        else if (end) c->state=COMPLETE;
        c->tick++;
    }
    c->last=pins;
}

static inline void cap_print(const capture *c) {
    if (c->state!=COMPLETE) {
        printf("OWCAP1,FAULT,%u,%lu\n",(unsigned)c->state,(unsigned long)c->tick);
        return;
    }
    printf("OWCAP1,100000,%lu\n",(unsigned long)c->size);
    for (unsigned i=0;i<c->size;++i) {
        const cap_row *r=&c->data[i];
        printf("%u,%lu,%ld,%ld,%u,%u\n",i,(unsigned long)r->tick,
               (long)r->x,(long)r->y,(unsigned)r->rising,(unsigned)r->loads);
    }
    printf("END,%lu\n",(unsigned long)c->size);
}
