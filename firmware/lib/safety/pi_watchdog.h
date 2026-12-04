// Pi-heartbeat watchdog (§5 safety rule 1)
// The rover Pi sends HEARTBEAT every HEARTBEAT_PERIOD_MS. If none arrives for more than
// PI_HEARTBEAT_TIMEOUT_MS, the Pi is treated as lost: the ESP32 stops the motors.
// Armed by the first HEARTBEAT, so a board with no Pi attached is never "lost".
// Not latched: lost() goes false again as soon as heartbeats return.
#pragma once

#include <stdint.h>

namespace aapi {

class PiWatchdog {
 public:
  // A HEARTBEAT frame arrived at now_ms (millis()). Arms the watchdog.
  void feed(uint32_t now_ms);

  // True if armed and the last HEARTBEAT is more than PI_HEARTBEAT_TIMEOUT_MS old.
  // Must stay correct when millis() wraps (every ~49 days): compare `now - since > limit`.
  bool lost(uint32_t now_ms) const;

  bool armed() const { return armed_; }

 private:
  bool armed_ = false;
  uint32_t last_ms_ = 0;
};

}  // namespace aapi
