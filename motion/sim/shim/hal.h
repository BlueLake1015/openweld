// SPDX-License-Identifier: GPL-2.0-only
// In-memory pins used only by the standalone LinuxCNC motion test.
#pragma once
#include <stdlib.h>
#include <stdint.h>
typedef double hal_float_t;
typedef int32_t hal_s32_t;
typedef bool hal_bit_t;
#define HAL_IN 1
#define HAL_OUT 2
#define hal_malloc(n) calloc(1,n)
#define PIN(T) static inline int hal_pin_##T##_newf(int d, hal_##T##_t **p, int c, const char *f, ...) { \
    (void)d; (void)c; (void)f; *p = calloc(1,sizeof(**p)); return !*p; }
PIN(bit)
PIN(s32)
PIN(float)
