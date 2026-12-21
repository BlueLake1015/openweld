// SPDX-License-Identifier: GPL-2.0-only
// Pilot process diagnostics. No machine stop circuit or safety function.
#ifndef OW_FEEDBACK_H
#define OW_FEEDBACK_H
#include "ow_offset.h"

enum ow_feedback_fault { OW_ENCODER_FRAME=20, OW_X_ERROR, OW_Y_ERROR, OW_EXTERNAL, OW_Y_STALL };
typedef struct {
    unsigned frame_no;
    int valid, request_stop;
    double command_x, command_y, encoder_x, encoder_y;
} ow_feedback;

typedef struct {
    ow_pass pass;
    unsigned previous, stationary_ticks;
    double last_y, reference_y;
    int started;
} ow_supervised;

static inline void ow_supervise(ow_supervised *s, ow_input input, ow_feedback f) {
    ow_pass *p = &s->pass;
    if (p->fault) return;
    if (f.request_stop) p->fault=OW_EXTERNAL;
    else if (!f.valid || (s->started && f.frame_no != s->previous+1u))
        p->fault=OW_ENCODER_FRAME;
    else if (!ow_between(f.command_x,0,380) || !ow_between(f.encoder_x,0,380) ||
             !ow_between(f.encoder_x-f.command_x,-.05,.05)) p->fault=OW_X_ERROR;
    else if (!ow_between(f.command_y,285,295) || !ow_between(f.encoder_y,285,295) ||
             !ow_between(f.encoder_y-f.command_y,-.05,.05)) p->fault=OW_Y_ERROR;
    else if (input.limited) p->fault=OW_LIMIT;
    else if (!input.homed || !input.valid) p->fault=OW_STATE;
    if (p->fault) return;
    // A slowly advancing command can take hundreds of ticks to cross
    // the following error gate. Monitor the raw quantized count separately.
    if (!s->started || f.encoder_y != s->last_y) {
        s->stationary_ticks=0;
        s->last_y=f.encoder_y;
        s->reference_y=f.command_y;
    } else {
        if (s->stationary_ticks<50) ++s->stationary_ticks;
        if (s->stationary_ticks==50 &&
            !ow_between(f.command_y-s->reference_y,-.005,.005)) {
            p->fault=OW_Y_STALL;
            return;
        }
    }
    s->started=1;
    s->previous=f.frame_no;
    input.x=f.encoder_x;
    ow_tick(p,input);
    // Quantization may report X=237 one tick before the trajectory arrives.
    if (p->done && f.command_x < 237.0) p->done=0;
}
#endif
