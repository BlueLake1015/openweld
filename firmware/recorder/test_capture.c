// SPDX-License-Identifier: Apache-2.0
#include "capture.h"
#include <assert.h>
#include <stdlib.h>
#include <string.h>
static capture c;
static void start(void) {
    memset(&c,0,sizeof(c));
    cap_sample(&c,0);
    cap_sample(&c,WINDOW);
    assert(c.state==RECORDING);
}
int main(int argc,char **argv) {
    start();
    cap_sample(&c,WINDOW|3);
    assert(c.state==BAD_EDGE);
    start();
    cap_sample(&c,WINDOW|BOTH);
    assert(c.state==OVERLAP);
    start();
    c.tick=CAP_MAX_TICKS;
    cap_sample(&c,WINDOW);
    assert(c.state==TIMEOUT);
    start();
    c.size=CAP_LIMIT;
    cap_sample(&c,WINDOW|STROBE);
    assert(c.state==LOG_FULL);
    start();
    cap_sample(&c,STROBE);
    assert(c.state==PARTIAL_STROBE);
    start();
    cap_sample(&c,WINDOW|9);
    cap_sample(&c,WINDOW|15);
    cap_sample(&c,WINDOW|6);
    cap_sample(&c,0);
    assert(c.state==COMPLETE && c.x==4 && c.y==-4);
    if(argc==1) return 0;
    int lead=atoi(argv[1]);
    assert(lead==30 || lead==60);
    memset(&c,0,sizeof(c));
    cap_sample(&c,0);
    unsigned last=((94+lead)*100000u+1)/3;
    unsigned next=0;
    unsigned t0=0, t1=0;
    int y0=0, y1=0;
    int replay=argc==3 && !strcmp(argv[2],"--trace");
    for(unsigned tick=0;tick<=last;tick++) {
        unsigned counts=(tick*12+500)/1000;
        unsigned pins;
        // Repeat a four-state quadrature cycle, including every wrap.
        counts%=4;
        pins=counts^(counts>>1);
        if(replay) {
            if(tick>=t1) {
                t0=t1;
                y0=y1;
                if(scanf("%u %d",&t1,&y1)!=2 || t1<=t0 || t1>CAP_MAX_TICKS ||
                   y1< -2000 || y1>2000 || (unsigned)abs(y1-y0)>t1-t0) return 2;
            }
            // Recreate a legal 4-state count stream between 10 ms samples.
            int y=y0+(int)((int64_t)(y1-y0)*(tick-t0)/(t1-t0));
            unsigned phase=(unsigned)y&3;
            pins|=(phase^(phase>>1))<<2;
        }
        if(tick<last) pins|=WINDOW;
        if(next<95 && tick==(next*100000u+1)/3) {pins|=STROBE;next++;}
        cap_sample(&c,pins);
    }
    assert(c.state==COMPLETE && next==95);
    cap_print(&c);
}
