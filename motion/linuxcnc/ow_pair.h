// SPDX-License-Identifier: GPL-2.0-only
// Synchronized Y/Z diagnostic counts. No machine stop or actuation.
#ifndef OW_PAIR_H
#define OW_PAIR_H
#include "ow_feedback.h"

enum ow_pair_fault { OW_SKEW=30, OW_Z_ERROR, OW_Z_RANGE };
typedef struct {
    ow_supervised y;
    ow_pass z;
    int fault, y_out, z_out;
    unsigned ack;
} ow_pair;

static inline void ow_pair_tick(ow_pair *s, ow_input input, ow_feedback f,
                                double y2, double command_z, double measured_z,
                                double correction_z, double applied_z) {
    if (s->fault || s->z.done) return;
    if (!ow_between(y2-f.encoder_y,-.05,.05) ||
        !ow_between(y2-f.command_y,-.05,.05)) {
        s->fault=OW_SKEW;
        return;
    }
    if (!ow_between(command_z,95,105) || !ow_between(measured_z,95,105) ||
        !ow_between(measured_z-command_z,-.05,.05)) {
        s->fault=OW_Z_ERROR;
        return;
    }
    ow_supervise(&s->y,input,f);
    if (s->y.pass.fault) {
        s->fault=s->y.pass.fault;
        return;
    }
    // ow_supervise checked sequence and array bounds before either output is published.
    if (input.seq!=s->ack) {
        double previous=s->ack?s->z.y[s->ack-1]:0;
        if (!ow_between(correction_z,-.75,.75) ||
            !ow_between(correction_z-previous,-.150001,.150001)) {
            s->fault=OW_Z_RANGE;
            return;
        }
    }
    input.x=f.encoder_x;
    input.offset=correction_z;
    input.applied=applied_z;
    ow_tick(&s->z,input);
    if (s->z.done && f.command_x<237.) s->z.done=0;
    if (s->z.fault) s->fault=s->z.fault;
    else if (s->z.ack!=s->y.pass.ack || s->z.done!=s->y.pass.done) s->fault=OW_STATE;
    else {
        s->y_out=s->y.pass.counts;
        s->z_out=s->z.counts;
        s->ack=s->z.ack;
    }
}
#endif
