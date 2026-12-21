// SPDX-License-Identifier: GPL-2.0-only
// Pilot-specific monotonic X pass. No I/O, allocation, or unbounded loops.
#ifndef OW_OFFSET_H
#define OW_OFFSET_H
#define OW_N 95
#define OW_SCALE 0.0025
enum ow_code {
    OW_OK, OW_STATE, OW_CLOCK, OW_SEQUENCE, OW_RANGE, OW_LATE, OW_UNDERRUN,
    OW_FOLLOWING, OW_LIMIT
};
typedef struct {
    double y[OW_N], prev_x, lead_distance;
    unsigned ack, age, heartbeat, ticks;
    int counts, fault, active, done;
} ow_pass;

typedef struct {
    double x, lead, offset, applied;
    unsigned seq, heartbeat;
    int valid, homed, limited;
} ow_input;

static inline int ow_between(double v, double lo, double hi) {
    return v >= lo && v <= hi; // Also rejects NaN.
}

static inline int ow_update(ow_pass *s, ow_input in) {
    if (!in.valid || !in.homed) return OW_STATE;
    if (in.limited) return OW_LIMIT;
    if (!(in.lead == 30 || in.lead == 60) ||
        !ow_between(in.x, 143 - in.lead - .001, 237.001)) return OW_RANGE;
    if (!s->active) {
        if (in.seq || !ow_between(in.x, 143-in.lead-.001, 143-in.lead+.001) ||
            !ow_between(in.applied,-.001,.001)) return OW_STATE;
        s->active = 1;
        s->lead_distance = in.lead;
        s->prev_x = in.x;
        s->heartbeat = in.heartbeat;
    }
    if (s->lead_distance != in.lead) return OW_STATE;
    if (!ow_between(in.x-s->prev_x, -1e-8, .00500001)) return OW_CLOCK;
    double advance_mm = s->ticks++ * .003;
    if (!ow_between(in.x+in.lead-143-advance_mm,-.005,.005)) return OW_CLOCK;
    s->prev_x = in.x;
    if (in.heartbeat == s->heartbeat) {
        if (++s->age > 100) return OW_CLOCK;
    } else {
        s->age = 0;
        s->heartbeat = in.heartbeat;
    }
    if (!ow_between(in.applied-s->counts*OW_SCALE, -.05, .05)) return OW_FOLLOWING;
    if (in.seq != s->ack) {
        if (in.seq != s->ack+1 || in.seq > OW_N) return OW_SEQUENCE;
        if (!ow_between(in.offset,-1.25,1.25) ||
            !ow_between(in.offset-(s->ack?s->y[s->ack-1]:0),-.250001,.250001)) return OW_RANGE;
        // A station must be available before its incoming segment is locked.
        if (in.x >= 143.0+s->ack-2.5) return OW_LATE;
        if (!ow_between(in.x+in.lead-(143.0+s->ack),-.001,.305)) return OW_LATE;
        s->y[s->ack++] = in.offset;
    }
    if (s->ack < OW_N && (advance_mm > s->ack+.305 || in.x >= 143.0+s->ack-2.5)) return OW_UNDERRUN;
    // Ramp the first offset over the final millimetre of approach.
    if (in.x < 142) return OW_OK;
    double target;
    if (in.x < 143) {
        target = (in.x-142)*s->y[0];
    } else if (in.x < 237) {
        unsigned left = (unsigned)(in.x-143);
        double t = in.x-(143+left);
        target = s->y[left]+t*(s->y[left+1]-s->y[left]);
    } else {
        target = s->y[OW_N-1];
        s->done = 1;
    }
    s->counts = (int)(target/OW_SCALE+(target<0?-.5:.5));
    return OW_OK;
}

static inline void ow_tick(ow_pass *s, ow_input in) {
    // Faults freeze the last offset. Release/stop is the surrounding controller's job.
    if (!s->fault && !s->done) s->fault = ow_update(s,in);
}
#endif
