// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include "ow_feedback.h"

int main(void) {
    ow_input sample={113,30,0,0,0,0,1,1,0};
    ow_feedback fb={0,1,0,113,290,113,290};
    ow_supervised s={0};
    for (unsigned i=0;i<60;i++) {
        fb.frame_no=i;
        fb.command_x=fb.encoder_x=113+i*.003;
        ow_supervise(&s,sample,fb);
        assert(!s.pass.fault); // commanded dwell must not trip the Y stall gate
    }
    ++fb.frame_no;
    fb.command_y+=.01;
    ow_supervise(&s,sample,fb);
    assert(s.pass.fault==OW_Y_STALL);
    fb.encoder_y=fb.command_y;
    ow_supervise(&s,sample,fb);
    assert(s.pass.fault==OW_Y_STALL); // no automatic rearm
    ow_supervised invalid={0};
    fb.encoder_y=NAN;
    ow_supervise(&invalid,sample,fb);
    assert(invalid.pass.fault==OW_Y_ERROR);
    ow_supervised complete={0};
    complete.pass.done=1;
    fb.encoder_y=fb.command_y;
    fb.request_stop=1;
    ow_supervise(&complete,sample,fb);
    assert(complete.pass.fault==OW_EXTERNAL);
    puts("Feedback dwell, jam, invalid input and post-pass latch checks passed");
}
