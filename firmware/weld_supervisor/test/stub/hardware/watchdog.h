// SPDX-License-Identifier: Apache-2.0
// Host stand-in for the Pico SDK's hardware/watchdog.h (see ../Arduino.h).
#pragma once
inline bool watchdog_caused_reboot() { return false; }
