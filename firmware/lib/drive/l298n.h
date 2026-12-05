// L298N channel levels for one motor (no Arduino: native-tested; main.cpp writes them to pins).
//   forward: IN1 H, IN2 L, EN duty | reverse: IN1 L, IN2 H, EN duty
//   stop (dir 0): IN1 L, IN2 L, EN full = brake (motor ends shorted: stops fast, doesn't roll)
#pragma once

#include <stdint.h>

#include "mixer.h"

namespace aapi {

struct ChannelLevels {
  bool in1 = false;
  bool in2 = false;
  uint8_t en_duty = 0;
};

// flip swaps forward and reverse (a motor wired the other way round); brake is unaffected.
ChannelLevels l298n_levels(const MotorOut& m, bool flip);

}  // namespace aapi
