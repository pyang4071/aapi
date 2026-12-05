#include "drive_gate.h"

#include "aapi_ids.h"

namespace aapi {

void DriveGate::command(const DriveCmd& cmd, uint32_t now_ms) {
  cmd_ = cmd;
  last_ms_ = now_ms;
  has_ = true;
}

DriveCmd DriveGate::output(uint32_t now_ms, const StopLatch& latch,
                           const PiWatchdog& watchdog) const {
  const DriveCmd stop;
  if (!has_ || !watchdog.armed() || watchdog.lost(now_ms) || latch.active()) {
    return stop;
  }
  // Unsigned subtraction gives the age even across a millis() wrap.
  if (now_ms - last_ms_ > DRIVE_TIMEOUT_MS) {
    return stop;  // the Pi stopped sending DRIVE: never keep a stale command (rule 6)
  }
  DriveCmd out = cmd_;
  if (out.speed_cm_s > MAX_SPEED_CM_S) out.speed_cm_s = MAX_SPEED_CM_S;
  if (out.speed_cm_s < -MAX_SPEED_CM_S) out.speed_cm_s = -MAX_SPEED_CM_S;
  return out;
}

}  // namespace aapi
