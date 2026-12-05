// Differential-drive mixer: (speed, turn rate) -> left/right direction + PWM duty for the L298N.
// Open loop (no encoders yet): duty grows with the commanded wheel speed, above a deadband.
// No Arduino: native-tested.
#pragma once

#include <stdint.h>

#include "serial_msgs.h"

namespace aapi {

struct DriveParams {
  float track_cm;         // distance between the left and right wheel centres
  float full_speed_cm_s;  // wheel speed at duty 255
  uint8_t min_duty;       // lowest duty that turns the wheel (L298N + motor deadband)
  float max_speed_cm_s;   // no wheel faster than this (§5 rule 4)
};

struct MotorOut {
  int8_t dir = 0;    // +1 forward, -1 reverse, 0 stopped
  uint8_t duty = 0;  // PWM 0-255
};

struct Wheels {
  MotorOut left;
  MotorOut right;
};

// left = v - w*track/2, right = v + w*track/2 (w in rad/s, + = turn left / counter-clockwise).
// If either wheel is over max_speed_cm_s, both are scaled down by the same factor (keeps the
// turn's shape). A wheel at 0 -> dir 0, duty 0; otherwise
// duty = min_duty + (255 - min_duty) * |wheel| / full_speed_cm_s, at most 255.
Wheels mix(const DriveCmd& cmd, const DriveParams& p);

}  // namespace aapi
