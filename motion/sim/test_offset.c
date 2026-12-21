// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include "ow_offset.h"

static ow_input sample(unsigned tick) {
    ow_input sample={113+.003*tick,30,0,0,0,tick/20,1,1,0};
    return sample;
}

static void expect(int reason, ow_input input) {
    ow_pass s={0};
    ow_tick(&s,sample(0));
    ow_tick(&s,input);
    assert(s.fault==reason);
    ow_tick(&s,sample(2));
    assert(s.fault==reason && !s.counts && !s.done);
}

int main(void) {
    ow_input s=sample(1);
    s.homed=0; expect(OW_STATE,s);
    s=sample(1); s.valid=0; expect(OW_STATE,s);
    s=sample(1); s.applied=.06; expect(OW_FOLLOWING,s);
    s=sample(1); s.limited=1; expect(OW_LIMIT,s);
    s=sample(1); s.lead=60; expect(OW_STATE,s);
    s=sample(1); s.x=NAN; expect(OW_RANGE,s);
    s=sample(1); s.x=113.01; expect(OW_CLOCK,s);
    s=sample(1); s.seq=2; expect(OW_SEQUENCE,s);
    s.seq=1; s.offset=.251; expect(OW_RANGE,s);
    s.offset=NAN; expect(OW_RANGE,s);
    ow_pass missed={0}, stalled={0}, drift={0}, reverse={0};
    for(unsigned i=0;i<110;i++) {
        s=sample(i);
        ow_tick(&missed,s);
        s.heartbeat=0; ow_tick(&stalled,s);
        s.x=113; ow_tick(&drift,s);
        s=sample(i); s.seq=i?1:0; s.offset=-.1; ow_tick(&reverse,s);
    }
    assert(missed.fault==OW_UNDERRUN && stalled.fault==OW_CLOCK && drift.fault==OW_CLOCK);
    assert(reverse.ack==1 && !reverse.fault);
    s=sample(110); ow_tick(&reverse,s);
    assert(reverse.fault==OW_SEQUENCE);
    ow_pass running={0};
    for(unsigned i=0;i<=10500;i++) {
        s=sample(i);
        s.seq= i ? 1+(3*i-1)/1000:0;
        s.applied=running.counts*OW_SCALE;
        s.offset=-.125;
        ow_tick(&running,s);
        assert(!running.fault);
    }
    assert(running.counts==-50);
    s.valid=0;
    ow_tick(&running,s);
    assert(running.fault==OW_STATE && running.counts==-50);
    puts("Offset fault, timing and negative correction tests passed");
}
