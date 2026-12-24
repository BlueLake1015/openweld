// SPDX-License-Identifier: Apache-2.0
// Run with host cc -DOW_FULL_FIELD -DOW_WATCH. Replay the gate, sleep and unrelated events.
#include "watch.h"
#include <assert.h>

int main(void) {
    for (int delta=-7;delta<=7;delta++) {
        edge_log test={0};
        unsigned data=EDGE_WINDOW|EDGE_VALID;
        edge_event(&test,EDGE_VALID,0);
        edge_event(&test,data,10);
        if (delta<0) edge_event(&test,data|1,100+delta);
        edge_event(&test,data|EDGE_SHOT|(delta<=0),100);
        if (delta>0) edge_event(&test,data|EDGE_SHOT|1,100+delta);
        assert(test.state==((delta==-7 || delta==7)?E_RUN:E_AMBIGUOUS));
    }
    puts("frames,high,timeout_us,fault");
    for (unsigned i=0;i<=EDGE_FRAMES;i++) {
        for (unsigned high=0;high<=1;high++) {
            if (!i && high) continue;
            edge_watch w={0};
            edge_log s={.state=E_RUN,.frames=i,.bits=high?EDGE_SHOT:0};
            uint64_t now=UINT32_MAX-100;
            unsigned interval=high ? 12000 : (i%5 ? 6000 : 650000);
            assert(watch_progress(&w,&s,now));
            s.bits^=1;
            assert(watch_progress(&w,&s,now+interval-1));
            assert(!watch_progress(&w,&s,now+interval));
            assert(s.state==(high?E_WIDTH:E_CADENCE));
            assert(!healthy(&s,true,true,true));
            assert(s.state==(high?E_WIDTH:E_CADENCE));
            if (i<=5 || i==EDGE_FRAMES) printf("%u,%u,%u,%u\n",i,high,interval,s.state);
        }
    }
    edge_watch w={0};
    edge_log s={0};
    unsigned valid=EDGE_VALID|EDGE_WINDOW;
    edge_event(&s,EDGE_VALID,0);
    edge_event(&s,valid,10);
    for (unsigned i=0;i<EDGE_FRAMES;i++) {
        unsigned tag=i&31, t=1000+(i/5)*1500000+(i%5)*EDGE_REPEAT;
        unsigned data=valid|((tag^(tag>>1))<<11);
        if (i) edge_event(&s,data,t-50);
        assert(watch_progress(&w,&s,t/5));
        edge_event(&s,data|EDGE_SHOT,t);
        assert(watch_progress(&w,&s,t/5));
        edge_event(&s,data,t+200);
        assert(watch_progress(&w,&s,t/5+40));
    }
    edge_event(&s,s.bits^EDGE_WINDOW,s.last+20);
    assert(s.state==E_DONE && watch_progress(&w,&s,UINT64_MAX));
}
