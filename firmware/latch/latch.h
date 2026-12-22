// SPDX-License-Identifier: Apache-2.0
// Passive four-axis fixture. Only publish a whole, closed capture.
#pragma once
#include "../recorder/capture.h"

enum latch_state { INITIAL, LOW, RUN, DONE, DISCONNECT, PHASE, CODE, WIDTH,
                   DEADLINE, LENGTH, STALLED };
#ifdef OW_MOVING_CAPTURE
#define L_FORMAT "OWLAT2"
enum { L_COUNT=475 };
#else
#define L_FORMAT "OWLAT1"
enum { L_COUNT=95 };
#endif
enum { L_PULSE=256, L_GATE=512, L_VALID=1024, L_RATE=100000 };
typedef struct {
    uint32_t tick;
    int32_t position[4];
    uint8_t tag;
} exposure;
typedef struct {
    enum latch_state state;
    uint16_t last;
    unsigned tick, count, high;
    int32_t position[4];
    exposure rows[L_COUNT];
} latch;

static inline unsigned decode_gray(unsigned v) {
    v ^= v>>1;
    v ^= v>>2;
    return v ^ (v>>4);
}

static inline void sample_latch(latch *s, uint16_t bits) {
    if (s->state>=DONE) return;
    if (s->state==INITIAL && !(bits&(L_GATE|L_PULSE))) s->state=LOW;
    if (s->state==LOW && (bits&L_GATE)) {
        if ((bits|s->last)&L_PULSE) {s->state=WIDTH; return;}
        s->state=RUN;
    }
    if (s->state==RUN) {
        if (!(bits&L_VALID)) {s->state=DISCONNECT; return;}
        if (s->tick>=40*L_RATE) {s->state=DEADLINE; return;}
        if (s->tick) {
            for (unsigned j=0;j<4;++j) {
                int d=step_ab(s->last>>(2*j),bits>>(2*j));
                if (d==2) {s->state=PHASE; return;}
                s->position[j]+=d;
            }
        }
        if (!(bits&L_GATE)) {
            if ((bits|s->last)&L_PULSE) s->state=WIDTH;
            else s->state=s->count==L_COUNT ? DONE : LENGTH;
            return;
        }
        if (bits&L_PULSE) {
            if ((bits>>11)!=(s->last>>11)) {s->state=CODE; return;}
            if (++s->high>1000) {s->state=WIDTH; return;}
            if (s->high==1) {
                if (s->count>=L_COUNT) {s->state=LENGTH; return;}
                unsigned tag=decode_gray(bits>>11);
                if (s->count) {
                    exposure *prev=s->rows+s->count-1;
                    if (tag!=((prev->tag+1u)&31u)) {s->state=CODE; return;}
                    unsigned dt=s->tick-prev->tick;
#ifdef OW_MOVING_CAPTURE
                    // 2 ms repeats. The gap excludes the previous four intervals.
                    if ((s->count%5) ? (dt<199 || dt>201) :
                        (s->tick-s->rows[s->count-5].tick<19900 ||
                         s->tick-s->rows[s->count-5].tick>60100)) {
                        s->state=DEADLINE; return;
                    }
#else
                    if (dt<31333 || dt>35334) {s->state=DEADLINE; return;}
#endif
                }
                exposure *r=s->rows+s->count++;
                r->tick=s->tick;
                r->tag=tag;
                for (unsigned j=0;j<4;++j) r->position[j]=s->position[j];
            }
        } else {
            if (s->high==1) {s->state=WIDTH; return;}
            s->high=0;
        }
        s->tick++;
    }
    s->last=bits;
}

static inline void print_latch(const latch *s) {
    if (s->state!=DONE) {
        printf(L_FORMAT ",FAULT,%u,%u\n",(unsigned)s->state,s->tick);
        return;
    }
    printf(L_FORMAT ",%u,%u\n",L_RATE,s->count);
    for (unsigned i=0;i<s->count;i++) {
        const exposure *r=s->rows+i;
        printf("%u,%lu,%u",i,(unsigned long)r->tick,(unsigned)r->tag);
        for (unsigned k=0;k<4;k++) printf(",%ld",(long)r->position[k]);
        printf("\n");
    }
    printf("END,%u\n",s->count);
}
