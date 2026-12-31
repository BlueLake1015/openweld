// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 OpenWeld contributors
//
// wis_analog.h - integer ADC scaling for the arc current and voltage channels.
// Pure functions (no Arduino), unit-tested on the host.
//
// Signal chain (both analog channels use the same divider, k = 15k/(10k+15k) = 0.6):
//
//   Hall transducer out (0.5..4.5 V) --10k--+--> ADC0 (GP26)
//                                           15k  || 100 nF  (fc ~ 265 Hz)
//   Hall transducer 5 V supply      --10k--+--> ADC1 (GP27)   ratiometric reference
//                                           15k  || 100 nF
//
// RATIOMETRIC TRICK: an open-loop Hall sensor's zero point (Vsup/2) and gain
// both scale with its supply. Measuring the supply through an identical
// divider on the same ADC makes the ratio code_out/code_sup independent of the
// supply voltage, the ADC reference (3.3 V rail) and the divider ratio:
//
//   Vout = Vsup/2 + S * (Vsup/Vnom) * I         S = sensitivity at Vnom (V/A)
//   code_out/code_sup = 1/2 + S*I/Vnom
//   I = (2*code_out - code_sup) / (2*code_sup) * (Vnom/S)
//
// A 400 A sensor with 2.5 V +- 1.5 V has S = 3.75 mV/A: Vnom/S = 1333 A = 13333 dA.
// MIG short circuits reach 300 to 400 A, so a 200 A sensor would hit its limit.
//
// One ADC code is 3.3 V / 4095 / k = 1.34 mV at the sensor, or 0.36 A. No current
// reads 1861 at a 5 V supply. The RP2040 ADC has small jumps near codes 512, 1536,
// 2560 (about 250 A) and 3584. Good enough to see whether the arc burns and to log
// it, not to qualify a welding procedure.
#pragma once

#include <cstdint>

namespace wis {

struct HallScale {
  int32_t vnom_over_s_da = 13333;  // Vnom / S in 0.1 A (5 V / 3.75 mV/A = 1333 A), CFG hall_da
  // Supply plausibility window, as code per sample (12-bit, k = 0.6, 3.3 V ref):
  // 4.0 V -> 2978, 5.0 V -> 3723, 5.37 V -> 4000.
  uint32_t sup_min_code = 3000;
  uint32_t sup_max_code = 4000;
};

// Rounded signed division (round half away from zero).
inline int64_t div_round(int64_t num, int64_t den) {
  return (num >= 0) ? (num + den / 2) / den : -((-num + den / 2) / den);
}

// Convert sums of n samples into deciamps. Returns false (and *out_da = 0) if
// the sensor supply is out of range or the output sits within 5 % of a rail
// (unplugged sensor / broken wire), so the core can refuse to rely on it.
inline bool hall_current_da(uint32_t out_sum, uint32_t sup_sum, uint32_t n,
                            const HallScale& hs, int32_t* out_da) {
  *out_da = 0;
  if (n == 0) return false;
  if (sup_sum < hs.sup_min_code * n || sup_sum > hs.sup_max_code * n) return false;
  // Normal open-loop outputs stay within 10..90 % of the supply; 5/95 % means
  // the output is stuck at a rail (e.g. disconnected -> divider pulls to 0 V).
  if (static_cast<uint64_t>(out_sum) * 100u < static_cast<uint64_t>(sup_sum) * 5u) return false;
  if (static_cast<uint64_t>(out_sum) * 100u > static_cast<uint64_t>(sup_sum) * 95u) return false;
  const int64_t num = (2 * static_cast<int64_t>(out_sum) - static_cast<int64_t>(sup_sum)) *
                      static_cast<int64_t>(hs.vnom_over_s_da);
  const int64_t den = 2 * static_cast<int64_t>(sup_sum);
  *out_da = static_cast<int32_t>(div_round(num, den));
  return true;
}

// Arc voltage from an isolated transducer with 0..5 V out for 0..100 V in,
// through the same k = 0.6 divider, 3.3 V reference, 12-bit ADC:
//   V[V] = code/4095 * 3.3 / 0.6 / 0.05  ->  V[dV] = code * 3300 / 12285
inline int32_t arc_voltage_dv(uint32_t code_sum, uint32_t n) {
  if (n == 0) return 0;
  return static_cast<int32_t>(div_round(static_cast<int64_t>(code_sum) * 3300,
                                        static_cast<int64_t>(n) * 12285));
}

}  // namespace wis
