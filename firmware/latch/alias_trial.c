// SPDX-License-Identifier: Apache-2.0
// Host-only aliasing counterexample. No digital output or hardware access.
#define OW_MOVING_CAPTURE
#include "latch.h"

static unsigned bus(unsigned index, unsigned edges, unsigned high) {
    const unsigned ab[]={0,1,3,2};
    unsigned id=(index+100)&31;
    return L_VALID|L_GATE|((id^(id>>1))<<11)|ab[edges%4]|(high?L_PULSE:0);
}

int main(void) {
    // At 100 kHz, ticks are 10000 ns apart. Four hypothetical transitions
    // 1038 ns apart occupy only 3114 ns between the first edge and the last.
    puts("spacing_ns,edges,phase_offset_ns,state,expected_count,recorded_count");
    for (unsigned edges=1;edges<=4;++edges) {
        for (unsigned offset=100;offset<10000;offset+=500) {
            latch s={0};
            sample_latch(&s,0);
            unsigned spacing=1038;
            for (unsigned tick=0;tick<640 && s.state<DONE;++tick) {
                unsigned n=0;
                for (unsigned j=0;j<edges;j++)
                    n+=tick*10000>=100000+offset+j*spacing;
                // Two strobes 2 ms apart. Only the first two events of a burst are needed.
                unsigned tag=tick>=150;
                unsigned high=(tick>=50 && tick<55)||(tick>=250 && tick<255);
                sample_latch(&s,bus(tag,n,high));
            }
            if (s.state!=RUN && s.state!=PHASE) return 2;
            if (s.state==RUN && s.count!=2) return 3;
            printf("%u,%u,%u,%s,%u,",spacing,edges,offset,s.state==PHASE?"phase fault":"partial",edges);
            if (s.state==RUN) printf("%ld",(long)s.rows[1].position[0]);
            putchar('\n');
        }
    }
    return 0;
}
