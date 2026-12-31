// SPDX-License-Identifier: Apache-2.0
//
// Stand-in for Micro-Epsilon's libmescan, for testing without a scanner. It has the same
// functions, error codes and profile bytes as the real library, so openweld/io/scancontrol.py
// does not know the difference. Written from the interface documentation, linLLT 1.0.0:
//   profile bytes 3.2.1, timestamp 3.2.3, partial profile 3.2.7, registers: manual part B, 30xx.
//
// The ow_fake_* functions exist only here. By default a thread exposes a V-groove in real time.
// With ow_fake_set("manual", 1) the caller supplies the profiles and the time.
#include <math.h>
#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

enum { OK = 1, NOT_AVAILABLE = 0, UNSUPPORTED = 4, NOT_CONNECTED = -1001, NO_POINTER = -1006 };
enum { ACTIVE = -1009, NOT_ACTIVE = -1010, WRONG_CONFIG = -152, BAD_RESOLUTION = -153, BAD_REGISTER = -155 };
enum { NO_PARTIAL = -350, TOO_MANY_BYTES = -351, TOO_MANY_POINTS = -352, NO_POINTS = -353, NOT_MOD_4 = -354 };
enum { R_EXPOSURE = 0xf0f0081c, R_IDLE = 0xf0f00800, R_LASER = 0xf0f00824, R_CALIBRATION = 0xf0b02020 };
enum { REGS = 24, QUEUE = 256, LOG = 4096 };
#define WRAP 128.0

typedef struct { uint32_t start_point, start_data, points, width; } Partial;
typedef void (*FrameCb)(const void *, size_t, void *);
typedef void (*LostCb)(void *);
typedef struct { double due; size_t size; uint8_t *data; } Frame;

typedef struct LLT {
    const char *id;
    int connected, sending, config, stop;
    uint32_t resolution, counter;
    Partial part;
    FrameCb frame_cb;
    LostCb lost_cb;
    void *frame_user, *lost_user;
    uint32_t addr[REGS], value[REGS];
    Frame queue[QUEUE];
    int queued;
    uint64_t completed, failures;
    pthread_t thread;
    pthread_mutex_t lock;
} LLT;

static struct {
    double manual, devices, clock_start, drift_ppm, latency, jitter, loss, swap, counter_start, freeze, cut, garbage, seed;
    char model[64];
} sim = {.devices = 1, .clock_start = 100, .latency = 0.004, .model = "scanCONTROL 3000-25   "};
static struct { uint32_t counter; double middle; } truth[LOG];
static LLT *last;
static uint32_t rng = 1;

static double uniform(void) {  // xorshift, so runs repeat exactly
    rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5;
    return (rng >> 1) / 2147483648.0;
}
static double gauss(void) { return sqrt(-2 * log(1 - uniform())) * cos(6.283185307 * uniform()); }
static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec * 1e-9;
}

// ------------------------------------------------------------------ control of the stand-in
int ow_fake_set(const char *key, double value) {
    const struct { const char *name; double *field; } keys[] = {
        {"manual", &sim.manual}, {"devices", &sim.devices}, {"clock_start", &sim.clock_start},
        {"drift_ppm", &sim.drift_ppm}, {"latency", &sim.latency}, {"jitter", &sim.jitter}, {"loss", &sim.loss},
        {"swap", &sim.swap}, {"counter_start", &sim.counter_start}, {"freeze", &sim.freeze}, {"cut", &sim.cut},
        {"garbage", &sim.garbage}, {"seed", &sim.seed}};
    for (size_t i = 0; i < sizeof keys / sizeof *keys; i++)
        if (!strcmp(keys[i].name, key)) {
            *keys[i].field = value;
            if (keys[i].field == &sim.seed) rng = (uint32_t)value * 2654435761u + 1;
            return OK;
        }
    return 0;
}
void ow_fake_model(const char *name) { strncpy(sim.model, name, sizeof sim.model - 1); }

// True middle of an exposure in host time, to measure how well the driver recovers it.
double ow_fake_truth(uint32_t counter) {
    return truth[counter % LOG].counter == counter ? truth[counter % LOG].middle : NAN;
}

static uint32_t stamp(double t) {
    t = fmod(t, WRAP);
    uint32_t s = (uint32_t)t, c = (uint32_t)((t - s) * 8000), o = (uint32_t)(((t - s) * 8000 - c) * 3072);
    return s << 25 | c << 12 | o;
}
static void be32(uint8_t *p, uint32_t v) { p[0] = v >> 24; p[1] = v >> 16; p[2] = v >> 8; p[3] = v; }
static uint32_t raw16(double v) { return v < 1 ? 1 : v > 65535 ? 65535 : (uint32_t)lround(v); }

// Encode one exposure and queue it. x and z in scanner coordinates (z = distance, NaN = no reflection).
int ow_fake_expose(double open, double close, const double *x, const double *z, const uint16_t *intensity,
                   const uint16_t *width) {
    LLT *l = last;
    if (!l || !l->sending || sim.freeze) return 0;
    pthread_mutex_lock(&l->lock);
    uint32_t n = l->part.points, w = l->part.width, count = l->counter;
    l->counter = (l->counter + 1) & 0xffffff;
    truth[count % LOG].counter = count;
    truth[count % LOG].middle = (open + close) / 2;
    if (uniform() < sim.loss || l->queued == QUEUE) {
        l->failures++;
        pthread_mutex_unlock(&l->lock);
        return 0;
    }
    Frame f = {.size = (size_t)n * w, .data = calloc(n, w)};
    for (uint32_t i = 0; i < n; i++) {
        uint8_t p[16] = {0}, *q = f.data + i * w;
        int seen = isfinite(z[i]);
        be32(p, seen ? (uint32_t)(width[i] & 1023) << 20 | (uint32_t)(intensity[i] & 1023) << 10 | 128 : 128);
        if (seen) be32(p + 4, raw16(x[i] / 0.001 + 32768) << 16 | raw16((z[i] - 85) / 0.001 + 32768));
        memcpy(q, p, w < 16 ? w : 16);
        if (sim.garbage) q[0] |= 0x80;
    }
    uint8_t *t = f.data + f.size - 16;  // the timestamp replaces the last 16 bytes
    double rate = 1 + sim.drift_ppm * 1e-6;
    be32(t, count);
    be32(t + 4, stamp(sim.clock_start + open * rate));
    be32(t + 8, 0);
    be32(t + 12, stamp(sim.clock_start + close * rate));
    f.due = close + sim.latency - sim.jitter * log(1 - uniform()) + (uniform() < sim.swap ? 0.06 : 0);
    if (sim.cut) f.size /= 2;
    l->queue[l->queued++] = f;
    pthread_mutex_unlock(&l->lock);
    return OK;
}

// Arrival time of the next frame, or infinity.
double ow_fake_next(void) {
    double t = INFINITY;
    for (int i = 0; last && i < last->queued; i++) t = fmin(t, last->queue[i].due);
    return t;
}

// Hand over every frame that is due, in order of arrival.
int ow_fake_deliver(double at) {
    LLT *l = last;
    int sent = 0;
    while (l && l->sending) {
        pthread_mutex_lock(&l->lock);
        int k = -1;
        for (int i = 0; i < l->queued; i++)
            if (l->queue[i].due <= at && (k < 0 || l->queue[i].due < l->queue[k].due)) k = i;
        if (k < 0) {
            pthread_mutex_unlock(&l->lock);
            break;
        }
        Frame f = l->queue[k];
        l->queue[k] = l->queue[--l->queued];
        l->completed++;
        pthread_mutex_unlock(&l->lock);
        l->frame_cb(f.data, f.size, l->frame_user);
        free(f.data);
        sent++;
    }
    return sent;
}

// Cable pulled. The real library forgets the camera and calls the callback without checking it.
void ow_fake_unplug(void) {
    LLT *l = last;
    if (!l || !l->connected) return;
    l->stop = 1;
    l->sending = l->connected = 0;
    l->lost_cb(l->lost_user);
}

// ------------------------------------------------------------------ registers
static uint32_t *reg(LLT *l, uint32_t a) {
    for (int i = 0; i < REGS && l->addr[i]; i++)
        if (l->addr[i] == a) return &l->value[i];
    return NULL;
}
static double micros(LLT *l, uint32_t a) {
    uint32_t v = *reg(l, a);
    return (v & 0xfff) * 10 + (v >> 12 & 15);
}

static void groove(double *x, double *z, uint16_t *intensity, uint16_t *width, int n, double t, double exposure_us, int laser) {
    double centre = 0.5 * sin(t), light = 700 * exposure_us / 500 * laser / 2;
    for (int i = 0; i < n; i++) {
        x[i] = (i - (n - 1) / 2.0) * 25.0 / n;
        double side = fabs(x[i] - centre), depth = (3.887 - side) / 0.57735;
        depth = depth < 0 ? 0 : depth > 5 ? 5 : depth;
        if (side < 1) depth = 6;
        z[i] = laser && uniform() > 0.01 ? 83.5 + depth + 0.02 * gauss() : NAN;
        double bright = light * (1 + 0.15 * gauss());
        intensity[i] = bright > 1023 ? 1023 : bright < 0 ? 0 : (uint16_t)bright;
        width[i] = (uint16_t)(6 + light / 100 + 2 * uniform());
    }
}

static void *run(void *arg) {
    LLT *l = arg;
    double next = now();
    uint32_t n = l->part.points;
    double *x = malloc(n * 8), *z = malloc(n * 8);
    uint16_t *a = malloc(n * 2), *b = malloc(n * 2);
    while (!l->stop) {
        double exposure = micros(l, R_EXPOSURE), idle = micros(l, R_IDLE), t = now();
        if (t >= next + exposure * 1e-6) {
            groove(x, z, a, b, n, t, exposure, *reg(l, R_LASER) & 3);
            ow_fake_expose(next, next + exposure * 1e-6, x, z, a, b);
            next += (exposure + idle) * 1e-6;
        }
        ow_fake_deliver(now());
        nanosleep(&(struct timespec){0, 200000}, NULL);
    }
    free(x); free(z); free(a); free(b);
    return NULL;
}

// ------------------------------------------------------------------ functions of the real library
LLT *create_llt_device(void) {
    LLT *l = calloc(1, sizeof *l);
    pthread_mutex_init(&l->lock, NULL);
    // Factory settings from manual part B. The top bits mark a register as present.
    static const uint32_t start[][2] = {
        {R_EXPOSURE, 0x8300000a}, {R_IDLE, 0x830001ea}, {R_LASER, 0x82000002}, {0xf0f00804, 0x8200020f},
        {0xf0f00810, 0x82000c80}, {0xf0f00818, 0x82000c00}, {0xf0f00830, 0x82000000}, {0xf0f00834, 0x82fff001},
        {0xf0f00880, 0x82000000}, {0xf0f0088c, 0x82000000}, {0xf0b02000, 0x01000002}, {0xf0b02004, 0xffff0000},
        {0xf0b02008, 0x0000ffff}, {0xf0b0200c, 0x0000ffff}, {0xf0b02100, 0x00004010}, {R_CALIBRATION, 0xc0400000}, {0xf0000410, 220240018}};
    for (size_t i = 0; i < sizeof start / sizeof *start; i++) l->addr[i] = start[i][0], l->value[i] = start[i][1];
    l->resolution = 2048;
    return last = l;
}
int32_t get_device_interfaces(char *out[], uint32_t size) {
    static char names[6][64] = {"MICRO-EPSILON Optronic GmbH-220240018", "MICRO-EPSILON Optronic GmbH-220240019"};
    if (!out) return NO_POINTER;
    if ((uint32_t)sim.devices >= size) return -251;
    for (int i = 0; i < (int)sim.devices; i++) out[i] = names[i];
    return (int32_t)sim.devices;
}
int32_t set_device_interface(LLT *l, const char *id) { l->id = id; return OK; }
int32_t connect_llt(LLT *l) {
    if (l->connected) return -302;
    if (!l->id) return -305;
    l->connected = 1;
    l->config = 1;
    l->counter = (uint32_t)sim.counter_start & 0xffffff;
    return OK;
}
int32_t get_llt_type(LLT *l, int32_t *type) {
    if (!l->connected) return NOT_CONNECTED;
    *type = -1;
    if (strlen(sim.model) < 20 || strncmp(sim.model + 12, "30", 2)) return UNSUPPORTED;
    const char *range[] = {"25 ", "50 ", "200", "100"};
    for (int i = 0; i < 4; i++)
        if (!strncmp(sim.model + 17, range[i], 3)) return *type = 4000 + i, OK;
    return UNSUPPORTED;
}
int32_t get_device_name(LLT *l, char *name, uint32_t size, char *vendor, uint32_t vendor_size) {
    if (!l->connected) return NOT_CONNECTED;
    if (size < 75 || vendor_size < 75) return -1;
    strcpy(name, sim.model);
    strcat(name, "v53-C3-0");
    strcpy(vendor, "MICRO-EPSILON Optronic GmbH");
    return OK;
}
int32_t set_resolution(LLT *l, uint32_t n) {
    if (!l->connected) return NOT_CONNECTED;
    if (l->sending) return ACTIVE;
    if (n != 256 && n != 512 && n != 1024 && n != 2048) return BAD_RESOLUTION;
    l->resolution = n;
    return OK;
}
int32_t get_feature(LLT *l, uint32_t address, uint32_t *value) {
    if (!l->connected) return NOT_CONNECTED;
    uint32_t *r = reg(l, address);
    if (!r) return BAD_REGISTER;
    *value = *r;
    return OK;
}
int32_t set_feature(LLT *l, uint32_t address, uint32_t value) {
    if (!l->connected) return NOT_CONNECTED;
    uint32_t *r = reg(l, address);
    if (!r || address == 0xf0000410) return BAD_REGISTER;
    *r = (address & 0xfff00000) == 0xf0f00000 ? (*r & 0xf0000000) | (value & 0x0fffffff) : value;
    return OK;
}
int32_t reset_custom_calibration(LLT *l) { return set_feature(l, R_CALIBRATION, 0); }
int32_t set_profile_config(LLT *l, int32_t config) {
    if (l->sending) return ACTIVE;
    if (config != 1 && config != 5 && config != 6 && config != 7) return WRONG_CONFIG;
    l->config = config;
    return OK;
}
int32_t set_partial_profile(LLT *l, Partial *p) {
    if (!l->connected) return NOT_CONNECTED;
    if (l->config != 5) return NO_PARTIAL;
    if (p->width + p->start_data > 64) return TOO_MANY_BYTES;
    if (p->start_point + p->points > l->resolution) return TOO_MANY_POINTS;
    if (!p->points || !p->width) return NO_POINTS;
    if (p->points % 4 || p->start_point % 4 || p->width % 4 || p->start_data % 4) return NOT_MOD_4;
    l->part = *p;
    return OK;
}
int32_t register_buffer_callback(LLT *l, void *cb, void *user) { l->frame_cb = (FrameCb)cb; l->frame_user = user; return OK; }
int32_t register_control_lost_callback(LLT *l, void *cb, void *user) { l->lost_cb = (LostCb)cb; l->lost_user = user; return OK; }
int32_t transfer_profiles(LLT *l, int32_t kind, int32_t on) {
    (void)kind;
    if (!l->connected) return NOT_CONNECTED;
    if (!on) {
        if (!l->sending) return NOT_ACTIVE;
        l->stop = 1;
        if (!sim.manual) pthread_join(l->thread, NULL);
        l->sending = 0;
        return OK;
    }
    if (l->sending) return ACTIVE;
    if (l->config != 5) return WRONG_CONFIG;
    l->sending = 1;
    l->stop = 0;
    if (!sim.manual) pthread_create(&l->thread, NULL, run, l);
    return (int32_t)(l->part.points * l->part.width);
}
int32_t get_stream_statistics(LLT *l, uint64_t *completed, uint64_t *failures, uint64_t *underruns) {
    if (!l->connected) return NOT_CONNECTED;
    if (!l->sending) return NOT_ACTIVE;
    *completed = l->completed;
    *failures = l->failures;
    *underruns = 0;
    return OK;
}
int32_t disconnect_llt(LLT *l) {
    if (!l->connected) return NOT_CONNECTED;
    if (l->sending) transfer_profiles(l, 0, 0);
    l->connected = 0;
    return OK;
}
int32_t del_device(LLT *l) {
    if (l->connected) disconnect_llt(l);
    if (last == l) last = NULL;
    for (int i = 0; i < l->queued; i++) free(l->queue[i].data);
    free(l);
    return OK;
}
int32_t translate_error_value(int32_t code, char *text, uint32_t size) {
    if (size < 150) return -451;
    strcpy(text, code == NOT_CONNECTED ? "No connection to a sensor" : "error of the stand-in library");
    return OK;
}
