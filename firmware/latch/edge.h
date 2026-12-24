// SPDX-License-Identifier: Apache-2.0
// Passive OWLAT3. All time checks use hardware sample numbers, never CPU arrival times.
#pragma once
#include "../recorder/capture.h"

// Choose a single cadence at compile time. No fallback or automatic rate detection.
#ifdef OW_FULL_FIELD
#define EDGE_FORMAT "OWLAT3F"
enum { EDGE_REPEAT=20000 };
#else
#define EDGE_FORMAT "OWLAT3"
enum { EDGE_REPEAT=10000 };
#endif

enum { EDGE_HZ=5000000, EDGE_FRAMES=475, EDGE_WINDOW=512, EDGE_VALID=1024,
       EDGE_SHOT=256, EDGE_RING_BITS=15, EDGE_WORDS=(1u<<EDGE_RING_BITS)/4 };
// Conservative veto on the optional monitoring build. The historical
// replay formats and their original threshold are unchanged.
#ifdef OW_WATCH
enum { EDGE_MIN_GAP=7 };
#else
enum { EDGE_MIN_GAP=2 };
#endif

enum edge_state {
    E_BOOT, E_READY, E_RUN, E_DONE, E_SYNC, E_TIME, E_INPUT, E_PHASE,
    E_RATE, E_AMBIGUOUS, E_CODE, E_WIDTH, E_COUNT, E_CADENCE, E_STALL, E_DMA, E_OVERRUN
};

typedef struct {
    uint32_t tick;
    int32_t count[4];
    unsigned tag;
} edge_row;

typedef struct {
    enum edge_state state;
    uint32_t last, gate, changed[4], tag_time, peak_words, events;
    uint16_t bits;
    unsigned frames;
    int32_t count[4];
    edge_row rows[EDGE_FRAMES];
} edge_log;

// A transport error invalidates even a just-completed frame set. Preserve the first fault.
static inline bool healthy(edge_log *s, bool stall, bool dma_error, bool timeout) {
    if (s->state>E_DONE) return false;
    if (stall) s->state=E_STALL;
    else if (dma_error) s->state=E_DMA;
    else if (timeout) s->state=E_TIME;
    return s->state<=E_DONE;
}

// The DMA write pointer wraps; the completed transfer count does not.
// Check before and after the volatile two-word copy to catch an overwrite.
static inline bool pending(edge_log *s, uint32_t produced, uint32_t consumed) {
    if (produced<consumed || produced-consumed>=EDGE_WORDS) {
        s->state=E_OVERRUN;
        return false;
    }
    uint32_t words=produced-consumed;
    if (words>s->peak_words) s->peak_words=words;
    return words>=2;
}

static inline unsigned edge_gray(unsigned v) {
    v ^= v>>1;
    v ^= v>>2;
    return v ^ (v>>4);
}

static inline enum edge_state transition(edge_log *s, uint32_t input, uint32_t t) {
    if (input>UINT16_MAX) return E_INPUT;
    uint16_t bits=(uint16_t)input, prev=s->bits;
    if (s->state==E_BOOT) {
        if (t || (bits&(EDGE_WINDOW|EDGE_SHOT))) return E_SYNC;
    } else if (t<=s->last || bits==prev) return E_TIME;
    s->last=t;
    s->bits=bits;
    unsigned diff=bits^prev;
    if (diff>>11) s->tag_time=t;
    if (s->state!=E_RUN) {
        if (bits&EDGE_SHOT) return E_SYNC;
        if (!(bits&EDGE_WINDOW)) return E_READY;
        if (!(bits&EDGE_VALID)) return E_INPUT;
        if (diff&255) return E_AMBIGUOUS;
        s->gate=t;
        for (unsigned j=0;j<4;j++) s->changed[j]=t;
        return E_RUN;
    }
    uint32_t tick=t-s->gate;
    if (tick>=40u*EDGE_HZ) return E_TIME;
    if (!(bits&EDGE_VALID)) return E_INPUT;
    s->events++;
    bool rise=(bits&EDGE_SHOT) && !(prev&EDGE_SHOT);
    if ((prev&EDGE_SHOT) && (diff>>11)) return E_CODE;
    uint32_t since=s->frames ? tick-s->rows[s->frames-1].tick : 0;
    if (prev&EDGE_SHOT) {
        if (since>50000 || (!(bits&EDGE_SHOT) && since<100)) return E_WIDTH;
    }
    for (unsigned j=0;j<4;j++) {
        if ((diff>>(2*j))&3) {
            int d=step_ab(prev>>(2*j),bits>>(2*j));
            if (d==2) return E_PHASE;
            if (rise || (s->frames && since<EDGE_MIN_GAP) || !(bits&EDGE_WINDOW)) return E_AMBIGUOUS;
            if (t-s->changed[j]<5) return E_RATE;
            s->changed[j]=t;
            s->count[j]+=d;
        }
        // Reject steps adjacent to the sampled rising edge on either side.
        if (rise && t-s->changed[j]<EDGE_MIN_GAP) return E_AMBIGUOUS;
    }
    if (!(bits&EDGE_WINDOW)) {
        if ((bits|prev)&EDGE_SHOT) return E_WIDTH;
        return s->frames==EDGE_FRAMES ? E_DONE : E_COUNT;
    }
    if (rise) {
        unsigned i=s->frames;
        if (i>=EDGE_FRAMES) return E_COUNT;
        unsigned tag=edge_gray(bits>>11);
        if (t-s->tag_time<2 || (i && tag!=((s->rows[i-1].tag+1)&31))) return E_CODE;
        if (i%5) {
            if (since<EDGE_REPEAT-50 || since>EDGE_REPEAT+50) return E_CADENCE;
        } else if (i) {
            uint32_t spacing=tick-s->rows[i-5].tick;
            if (spacing<995000 || spacing>3005000) return E_CADENCE;
        }
        s->rows[i].tick=tick;
        s->rows[i].tag=tag;
        for (unsigned j=0;j<4;j++) s->rows[i].count[j]=s->count[j];
        s->frames++;
    }
    return E_RUN;
}

static inline void edge_event(edge_log *s, uint32_t bits, uint32_t tick) {
    if (s->state<E_DONE) s->state=transition(s,bits,tick);
}

// Transfer check after capture only. CRC-32 of little-endian 32-bit numeric fields.
static inline uint32_t edge_crc(uint32_t crc, uint32_t value) {
    crc^=value;
    for (unsigned bit=0;bit<32;bit++)
        crc=(crc>>1)^((crc&1)?0xedb88320u:0);
    return crc;
}

static inline void edge_output(const edge_log *s) {
    if (s->state!=E_DONE || s->frames!=EDGE_FRAMES) {
        printf(EDGE_FORMAT ",FAULT,%u,%lu\n",(unsigned)s->state,(unsigned long)s->last);
        return;
    }
    uint32_t crc=UINT32_MAX;
    printf(EDGE_FORMAT ",%u,%u\n",EDGE_HZ,EDGE_FRAMES);
    for (unsigned i=0;i<EDGE_FRAMES;i++) {
        const edge_row *r=&s->rows[i];
        crc=edge_crc(edge_crc(edge_crc(crc,i),r->tick),r->tag);
        for (unsigned j=0;j<4;j++) crc=edge_crc(crc,(uint32_t)r->count[j]);
        printf("%u,%lu,%u",i,(unsigned long)r->tick,r->tag);
        for (unsigned j=0;j<4;j++) printf(",%ld",(long)r->count[j]);
        putchar('\n');
    }
    crc=edge_crc(edge_crc(crc,s->frames),s->last-s->gate);
    crc=edge_crc(edge_crc(crc,s->events),s->peak_words);
    printf("END,%u,%lu,%lu,%lu,%lu\n",s->frames,(unsigned long)(s->last-s->gate),
           (unsigned long)s->events,(unsigned long)s->peak_words,(unsigned long)~crc);
}
