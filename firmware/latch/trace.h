// SPDX-License-Identifier: Apache-2.0
// Passive diagnostics, read only after acquisition stops. Never replaces an OWLAT3F result.
#pragma once
#include "edge.h"
enum { TRACE_DEPTH=32 };
typedef struct {
    uint32_t total;
    uint32_t tick[TRACE_DEPTH];
    uint32_t word[TRACE_DEPTH];
} edge_trace;

static inline void trace_push(edge_trace *tr, uint32_t bits, uint32_t tick) {
    unsigned i=tr->total++%TRACE_DEPTH;
    tr->tick[i]=tick;
    tr->word[i]=bits;
}

static inline void trace_output(const edge_trace *tr, const edge_log *log) {
    unsigned n=tr->total>TRACE_DEPTH?TRACE_DEPTH:tr->total;
    uint32_t crc=UINT32_MAX;
    unsigned fields[]={EDGE_HZ,EDGE_REPEAT,log->state,log->frames,tr->total,n};
    printf("OWTRACE1");
    for (unsigned j=0;j<sizeof(fields)/sizeof(fields[0]);j++) {
        crc=edge_crc(crc,fields[j]);
        printf(",%u",fields[j]);
    }
    putchar('\n');
    for (unsigned j=0;j<n;j++) {
        unsigned i=(tr->total-n+j)%TRACE_DEPTH;
        crc=edge_crc(edge_crc(crc,tr->tick[i]),tr->word[i]);
        printf("%lu,%lu\n",(unsigned long)tr->tick[i],(unsigned long)tr->word[i]);
    }
    printf("END,%lu\n",(unsigned long)~crc);
}
