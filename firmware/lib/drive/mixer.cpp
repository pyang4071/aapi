#include "mixer.h"

#include <math.h>

namespace aapi {

static MotorOut to_motor(float wheel_cm_s, const DriveParams& p) {
  MotorOut out;
  if (wheel_cm_s == 0.0f) {
    return out;
  }
  out.dir = wheel_cm_s > 0.0f ? 1 : -1;
  float duty = p.min_duty + (255.0f - p.min_duty) * fabsf(wheel_cm_s) / p.full_speed_cm_s;
  out.duty = static_cast<uint8_t>(lroundf(fminf(duty, 255.0f)));
  return out;
}

Wheels mix(const DriveCmd& cmd, const DriveParams& p) {
  const float kDegToRad = 3.14159265f / 180.0f;
  float w_rad_s = cmd.turn_cdeg_s / 100.0f * kDegToRad;
  float left = cmd.speed_cm_s - w_rad_s * p.track_cm / 2.0f;
  float right = cmd.speed_cm_s + w_rad_s * p.track_cm / 2.0f;

  float fastest = fmaxf(fabsf(left), fabsf(right));
  if (fastest > p.max_speed_cm_s) {
    float scale = p.max_speed_cm_s / fastest;
    left *= scale;
    right *= scale;
  }
  return Wheels{to_motor(left, p), to_motor(right, p)};
}

}  // namespace aapi
