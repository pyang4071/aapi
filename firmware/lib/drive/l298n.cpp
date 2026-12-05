#include "l298n.h"

namespace aapi {

ChannelLevels l298n_levels(const MotorOut& m, bool flip) {
  ChannelLevels out;
  if (m.dir == 0) {
    out.en_duty = 255;  // brake: IN1 = IN2 = L with the channel enabled
    return out;
  }
  bool forward = (m.dir > 0) != flip;
  out.in1 = forward;
  out.in2 = !forward;
  out.en_duty = m.duty;
  return out;
}

}  // namespace aapi
