// SPDX-License-Identifier: Apache-2.0
// Feed an invented digital bus through the same C state machine as the Pico.
#include "latch.h"
#include <assert.h>

static uint16_t bus(unsigned tag, int32_t *positions) {
    unsigned code[]={0,1,3,2};
    tag &= 31;
    unsigned word=((tag^(tag>>1))<<11)|L_VALID|L_GATE;
    for (int j=0;j<4;j++) word|=code[((unsigned)positions[j])&3]<<(2*j);
    return (uint16_t)word;
}

int main(void) {
    int32_t position[4]={0};
    for (unsigned tag=0;tag<32;tag++) assert(decode_gray(bus(tag,position)>>11)==tag);
    latch s={0};
    sample_latch(&s,0);
    uint16_t start=bus(0,position);
    sample_latch(&s,start);
    latch fail=s;
    sample_latch(&fail,start|3);
    assert(fail.state==PHASE);
    fail=s; sample_latch(&fail,start^L_VALID); assert(fail.state==DISCONNECT);
    fail=s; sample_latch(&fail,0); assert(fail.state==DISCONNECT);
    fail=s; sample_latch(&fail,start|L_PULSE); sample_latch(&fail,start); assert(fail.state==WIDTH);
    fail=s; sample_latch(&fail,start|L_PULSE|2048); assert(fail.state==CODE);
    fail=s; sample_latch(&fail,L_VALID); assert(fail.state==LENGTH);
    for (unsigned i=0;i<L_COUNT;i++) {
        unsigned tag;
        int target[4];
        if (scanf("%u%d%d%d%d",&tag,target,target+1,target+2,target+3)!=5) return 2;
#ifdef OW_MOVING_CAPTURE
        unsigned trigger;
        if (scanf("%u",&trigger)!=1 || trigger>4000000) return 2;
#else
        unsigned trigger=200+(100000*i+1)/3;
#endif
        while (s.tick<trigger && s.state==RUN) {
            for (int j=0;j<4;j++)
                if (!(s.tick%4)) position[j]+=(target[j]>position[j])-(target[j]<position[j]);
            sample_latch(&s,bus(tag,position));
        }
        if (s.state!=RUN) break;
        for (int j=0;j<4;j++) assert(target[j]==position[j]);
        for (unsigned high=0;high<5;high++) sample_latch(&s,bus(tag,position)|L_PULSE);
        sample_latch(&s,bus(tag,position));
    }
    sample_latch(&s,s.last & ~L_GATE);
    print_latch(&s);
    return s.state==DONE ? 0 : 3;
}
