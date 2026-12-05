// DRIVE safety gate (§5 rules 1, 2, 4, 6)
// Holds the last DRIVE from the Pi and decides, every loop, what the motors may do right now.
// Evaluated, not latched: output() re-checks every condition each call, so no single missed
// event can leave the motors on. No Arduino: native-tested.
#pragma once

#include <stdint.h>

#include "pi_watchdog.h"
#include "serial_msgs.h"
#include "stop_latch.h"

namespace aapi {

class DriveGate {
 public:
  // A DRIVE frame arrived at now_ms (millis()). The caller only passes it once the watchdog is
  // armed (DRIVE is ignored before the first HEARTBEAT).
  void command(const DriveCmd& cmd, uint32_t now_ms);

  // Forget the command: on a STOP trip and on PI_LOST, so it can't come back when they clear.
  void drop() { has_ = false; }

  // The command to apply now; {0, 0} unless all hold: a command since the last drop(), watchdog
  // armed and not lost, latch not active, and the command no older than DRIVE_TIMEOUT_MS
  // (wrap-safe). Speed is clamped to +-MAX_SPEED_CM_S; the mixer caps each wheel too.
  DriveCmd output(uint32_t now_ms, const StopLatch& latch, const PiWatchdog& watchdog) const;

 private:
  bool has_ = false;
  DriveCmd cmd_;
  uint32_t last_ms_ = 0;
};

}  // namespace aapi
