#include "pi_watchdog.h"

#include "aapi_ids.h"

namespace aapi {

void PiWatchdog::feed(uint32_t now_ms) {
  last_ms_ = now_ms;
  armed_ = true;
}

bool PiWatchdog::lost(uint32_t now_ms) const {
  // Unsigned subtraction gives the elapsed time even across a millis() wrap.
  return armed_ && now_ms - last_ms_ > PI_HEARTBEAT_TIMEOUT_MS;
}

}  // namespace aapi
