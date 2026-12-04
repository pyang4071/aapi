// Native tests for lib/safety: StopLatch, PiWatchdog.
#include <unity.h>

#include <stdint.h>

#include "aapi_ids.h"
#include "pi_watchdog.h"
#include "stop_latch.h"

using aapi::PI_HEARTBEAT_TIMEOUT_MS;
using aapi::PiWatchdog;
using aapi::StopLatch;

void setUp() {}
void tearDown() {}

void test_new_latch_passes_speed_through() {
  StopLatch latch;
  TEST_ASSERT_FALSE(latch.active());
  TEST_ASSERT_EQUAL_INT16(50, latch.limit(50));
  TEST_ASSERT_EQUAL_INT16(-50, latch.limit(-50));
}

void test_tripped_latch_forces_zero_both_directions() {
  StopLatch latch;
  latch.trip(1);
  TEST_ASSERT_TRUE(latch.active());
  TEST_ASSERT_EQUAL_INT16(0, latch.limit(50));
  TEST_ASSERT_EQUAL_INT16(0, latch.limit(-50));
}

void test_clear_releases() {
  StopLatch latch;
  latch.trip(1);
  latch.clear();
  TEST_ASSERT_FALSE(latch.active());
  TEST_ASSERT_EQUAL_INT16(50, latch.limit(50));
  TEST_ASSERT_EQUAL_INT16(-50, latch.limit(-50));
}

void test_repeat_trip_keeps_first_reason() {
  StopLatch latch;
  latch.trip(1);
  latch.trip(2);  // repeated STOP while latched
  TEST_ASSERT_EQUAL_UINT8(1, latch.reason());
  latch.clear();
  latch.trip(3);  // a new stop after a clear
  TEST_ASSERT_EQUAL_UINT8(3, latch.reason());
}

void test_clear_on_new_latch_is_harmless() {
  StopLatch latch;
  latch.clear();
  TEST_ASSERT_FALSE(latch.active());
  TEST_ASSERT_EQUAL_INT16(50, latch.limit(50));
}

// --- PiWatchdog ---

void test_watchdog_not_armed_is_never_lost() {
  PiWatchdog wd;
  TEST_ASSERT_FALSE(wd.armed());
  TEST_ASSERT_FALSE(wd.lost(0));
  TEST_ASSERT_FALSE(wd.lost(10 * PI_HEARTBEAT_TIMEOUT_MS));  // no Pi ever attached
}

void test_watchdog_lost_only_after_more_than_timeout() {
  PiWatchdog wd;
  const uint32_t t = 1000;
  wd.feed(t);
  TEST_ASSERT_TRUE(wd.armed());
  TEST_ASSERT_FALSE(wd.lost(t));
  TEST_ASSERT_FALSE(wd.lost(t + PI_HEARTBEAT_TIMEOUT_MS));
  TEST_ASSERT_TRUE(wd.lost(t + PI_HEARTBEAT_TIMEOUT_MS + 1));
}

void test_watchdog_recovers_when_fed_again() {
  PiWatchdog wd;
  wd.feed(0);
  const uint32_t later = 5 * PI_HEARTBEAT_TIMEOUT_MS;
  TEST_ASSERT_TRUE(wd.lost(later));
  wd.feed(later);
  TEST_ASSERT_FALSE(wd.lost(later + 1));
}

void test_watchdog_survives_millis_wrap() {
  PiWatchdog wd;
  wd.feed(UINT32_MAX - 10);
  TEST_ASSERT_FALSE(wd.lost(UINT32_MAX));  // 10 ms later, last + TIMEOUT has overflowed, now hasn't
  // now wrapped past 0: TIMEOUT - 9 ms after the feed, though numerically far smaller
  TEST_ASSERT_FALSE(wd.lost(PI_HEARTBEAT_TIMEOUT_MS - 20));
  TEST_ASSERT_TRUE(wd.lost(PI_HEARTBEAT_TIMEOUT_MS));  // TIMEOUT + 11 ms after the feed
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_new_latch_passes_speed_through);
  RUN_TEST(test_tripped_latch_forces_zero_both_directions);
  RUN_TEST(test_clear_releases);
  RUN_TEST(test_repeat_trip_keeps_first_reason);
  RUN_TEST(test_clear_on_new_latch_is_harmless);
  RUN_TEST(test_watchdog_not_armed_is_never_lost);
  RUN_TEST(test_watchdog_lost_only_after_more_than_timeout);
  RUN_TEST(test_watchdog_recovers_when_fed_again);
  RUN_TEST(test_watchdog_survives_millis_wrap);
  return UNITY_END();
}
