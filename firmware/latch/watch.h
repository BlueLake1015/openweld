// SPDX-License-Identifier: Apache-2.0
// Optional 250 Hz passive recorder. Reject silent inputs even in the absence
// of further PIO changes. CPU time is a liveness veto, never an exposure tag.
#pragma once
#include "edge.h"
#ifndef OW_FULL_FIELD
#error "Liveness study requires the 250 Hz cadence"
#endif

typedef struct {
    uint64_t deadline;
    unsigned frames;
    bool high;
} edge_watch;

static inline bool watch_progress(edge_watch *w, edge_log *s, uint64_t now) {
    if (s->state != E_RUN) return s->state <= E_DONE;
    // Poll before consuming a new event. Unrelated encoder traffic cannot
    // postpone a deadline. Backlog can cause a conservative rejection.
    if (w->deadline && now >= w->deadline) {
        s->state = w->high ? E_WIDTH : E_CADENCE;
        return false;
    }
    bool high = (s->bits & EDGE_SHOT) != 0;
    if (!w->deadline || w->frames != s->frames || w->high != high) {
        w->high = high;
        w->frames = s->frames;
        // Includes startup and end-of-gate policy specific to this fixture.
        w->deadline = now + (high ? 12000u : (s->frames % 5 ? 6000u : 650000u));
    }
    return true;
}
