// SPDX-License-Identifier: GPL-2.0-only
// Live seam correction, indexed by measured X. One instance per tracked pass.
//
// The host sends knots (x, dy, dz) ahead of the torch. Every servo period this
// code interpolates the correction at the measured X. On any fault it holds the
// last correction and sets `fault`. The caller must then stop the motion.
// Bounded loops, no allocation, no I/O. This is not a safety function.
#ifndef OW_SEAM_H
#define OW_SEAM_H
#define OWS_CAP 256

enum ows_fault {
    OWS_OK = 0,
    OWS_STATE = 60, // bad setup, or a knot sent while not running
    OWS_SEQUENCE,   // knot lost, repeated or out of order
    OWS_RANGE,      // correction larger than allowed
    OWS_SLOPE,      // correction changes too fast along the seam
    OWS_SPACING,    // knots too far apart, or the first one misplaced
    OWS_LATE,       // knot arrived too close to the torch
    OWS_UNDERRUN,   // torch caught up with the last knot
    OWS_HOST,       // host heartbeat stopped
    OWS_LAG,        // applied offset does not follow the correction
    OWS_REVERSE,    // torch moved backwards
    OWS_FULL        // too many knots queued
};

typedef struct {
    double max_y, max_z; // mm
    double max_slope;    // mm of correction per mm of travel
    double max_spacing;  // mm between knots
    double guard;        // mm, minimum distance from torch to newest knot
    double max_lag;      // mm between requested and applied offset
    unsigned host_ticks; // servo periods without a heartbeat
} ows_limits;

typedef struct { double x, y, z; } ows_knot;

typedef struct {
    ows_limits lim;
    ows_knot k[OWS_CAP];
    double first_x, end_x, far_x, y, z;
    unsigned next, at, beat, age;
    int running, final, done, fault, seen;
} ows_seam;

static inline int ows_in(double v, double lo, double hi) {
    return v >= lo && v <= hi; // false for NaN
}

static inline int ows_start(ows_seam *s, ows_limits lim, double first_x, double end_x) {
    ows_seam clear = {0};
    *s = clear;
    if (!ows_in(lim.max_y, 0.01, 10) || !ows_in(lim.max_z, 0.01, 10) ||
        !ows_in(lim.max_slope, 0.001, 1) || !ows_in(lim.max_spacing, 0.1, 5) ||
        !ows_in(lim.guard, 0.5, 50) || !ows_in(lim.max_lag, 0.01, 2) ||
        lim.host_ticks < 10 || lim.host_ticks > 1000 ||
        !ows_in(end_x - first_x, 5, 5000))
        return s->fault = OWS_STATE;
    s->lim = lim;
    s->first_x = first_x;
    s->end_x = end_x;
    s->running = 1;
    return 0;
}

// seq starts at 1. `now_x` is the measured torch position.
static inline int ows_push(ows_seam *s, unsigned seq, ows_knot n, int final, double now_x) {
    if (s->fault) return s->fault;
    if (!s->running || s->final) return s->fault = OWS_STATE;
    if (seq != s->next + 1) return s->fault = OWS_SEQUENCE;
    if (!ows_in(n.y, -s->lim.max_y, s->lim.max_y) || !ows_in(n.z, -s->lim.max_z, s->lim.max_z))
        return s->fault = OWS_RANGE;
    if (!s->next) {
        if (!ows_in(n.x, s->first_x - s->lim.max_spacing, s->first_x + 1e-6))
            return s->fault = OWS_SPACING;
    } else {
        const ows_knot *p = &s->k[(s->next - 1) % OWS_CAP];
        double dx = n.x - p->x, step = s->lim.max_slope * dx + 1e-6;
        if (!ows_in(dx, 0.01, s->lim.max_spacing + 1e-6)) return s->fault = OWS_SPACING;
        if (!ows_in(n.y - p->y, -step, step) || !ows_in(n.z - p->z, -step, step))
            return s->fault = OWS_SLOPE;
    }
    if (!(n.x - now_x >= s->lim.guard)) return s->fault = OWS_LATE;
    if (final && n.x < s->end_x - 1e-6) return s->fault = OWS_SPACING;
    if (s->next - s->at >= OWS_CAP) return s->fault = OWS_FULL;
    s->k[s->next++ % OWS_CAP] = n;
    s->final = final;
    return 0;
}

static inline void ows_tick(ows_seam *s, double x, double applied_y, double applied_z, unsigned beat) {
    if (s->fault || !s->running) return;
    if (!ows_in(x, -1e5, 1e5)) { s->fault = OWS_STATE; return; }
    if (!s->seen || beat != s->beat) {
        s->beat = beat;
        s->age = 0;
    } else if (++s->age > s->lim.host_ticks) {
        s->fault = OWS_HOST;
        return;
    }
    if (!s->seen) s->far_x = x;
    s->seen = 1;
    if (x < s->far_x - 0.05) { s->fault = OWS_REVERSE; return; }
    if (x > s->far_x) s->far_x = x;
    if (!s->final) {
        double horizon = s->next ? s->k[(s->next - 1) % OWS_CAP].x : s->first_x;
        if (x > horizon - s->lim.guard) { s->fault = OWS_UNDERRUN; return; }
    }
    // Compare with the previous request. The planner has had one period to act.
    if (x >= s->first_x && (!ows_in(applied_y - s->y, -s->lim.max_lag, s->lim.max_lag) ||
                            !ows_in(applied_z - s->z, -s->lim.max_lag, s->lim.max_lag))) {
        s->fault = OWS_LAG;
        return;
    }
    if (!s->next) return;
    while (s->at + 1 < s->next && x >= s->k[(s->at + 1) % OWS_CAP].x) s->at++;
    const ows_knot *a = &s->k[s->at % OWS_CAP];
    s->y = a->y;
    s->z = a->z;
    if (s->at + 1 < s->next && x > a->x) {
        const ows_knot *b = &s->k[(s->at + 1) % OWS_CAP];
        double t = (x - a->x) / (b->x - a->x);
        s->y += t * (b->y - a->y);
        s->z += t * (b->z - a->z);
    }
    if (s->final && x >= s->end_x - 0.05) s->done = 1;
}
#endif
