// Native tests for lib/drive: DriveGate (what the motors may do now) and mix() (L298N outputs).
#include <unity.h>

#include <stdint.h>
#include <stdlib.h>

#include "aapi_ids.h"
#include "drive_gate.h"
#include "l298n.h"
#include "mixer.h"

using aapi::DRIVE_TIMEOUT_MS;
using aapi::DriveCmd;
using aapi::DriveGate;
using aapi::MAX_SPEED_CM_S;
using aapi::PiWatchdog;
using aapi::StopLatch;

void setUp() {}
void tearDown() {}

static const uint32_t T0 = 5000;  // any time; tests use offsets from it

static DriveCmd cmd(int16_t speed, int16_t turn) {
  DriveCmd c;
  c.speed_cm_s = speed;
  c.turn_cdeg_s = turn;
  return c;
}

static PiWatchdog armed_at(uint32_t t) {
  PiWatchdog wd;
  wd.feed(t);
  return wd;
}

static void assert_stopped(const DriveCmd& out) {
  TEST_ASSERT_EQUAL_INT16(0, out.speed_cm_s);
  TEST_ASSERT_EQUAL_INT16(0, out.turn_cdeg_s);
}

// ---- DriveGate ----

void test_gate_without_command_is_stopped() {
  DriveGate gate;
  assert_stopped(gate.output(T0, StopLatch(), armed_at(T0)));
}

void test_gate_passes_fresh_command() {
  DriveGate gate;
  gate.command(cmd(30, -1500), T0);
  DriveCmd out = gate.output(T0, StopLatch(), armed_at(T0));
  TEST_ASSERT_EQUAL_INT16(30, out.speed_cm_s);
  TEST_ASSERT_EQUAL_INT16(-1500, out.turn_cdeg_s);
}

void test_gate_caps_speed_both_directions() {
  DriveGate gate;
  gate.command(cmd(MAX_SPEED_CM_S + 1, 0), T0);
  TEST_ASSERT_EQUAL_INT16(MAX_SPEED_CM_S, gate.output(T0, StopLatch(), armed_at(T0)).speed_cm_s);
  gate.command(cmd(-MAX_SPEED_CM_S - 1, 0), T0);
  TEST_ASSERT_EQUAL_INT16(-MAX_SPEED_CM_S, gate.output(T0, StopLatch(), armed_at(T0)).speed_cm_s);
}

void test_gate_latch_zeroes_speed_and_turn() {
  DriveGate gate;
  gate.command(cmd(30, 900), T0);
  StopLatch latch;
  latch.trip(1);
  assert_stopped(gate.output(T0, latch, armed_at(T0)));
}

void test_gate_needs_armed_watchdog() {
  DriveGate gate;
  gate.command(cmd(30, 0), T0);
  assert_stopped(gate.output(T0, StopLatch(), PiWatchdog()));
}

void test_gate_pi_lost_is_stopped() {
  DriveGate gate;
  uint32_t later = T0 + aapi::PI_HEARTBEAT_TIMEOUT_MS + 1;
  gate.command(cmd(30, 0), later);  // fresh command, but the heartbeat is stale
  assert_stopped(gate.output(later, StopLatch(), armed_at(T0)));
}

void test_gate_times_out_only_after_more_than_timeout() {
  DriveGate gate;
  gate.command(cmd(30, 0), T0);
  uint32_t t = T0 + DRIVE_TIMEOUT_MS;
  TEST_ASSERT_EQUAL_INT16(30, gate.output(t, StopLatch(), armed_at(t)).speed_cm_s);
  assert_stopped(gate.output(t + 1, StopLatch(), armed_at(t + 1)));
}

void test_gate_drop_forgets_until_new_command() {
  DriveGate gate;
  gate.command(cmd(30, 0), T0);
  gate.drop();
  assert_stopped(gate.output(T0, StopLatch(), armed_at(T0)));
  gate.command(cmd(20, 0), T0 + 1);
  TEST_ASSERT_EQUAL_INT16(20, gate.output(T0 + 1, StopLatch(), armed_at(T0 + 1)).speed_cm_s);
}

void test_gate_timeout_survives_millis_wrap() {
  DriveGate gate;
  uint32_t before_wrap = UINT32_MAX - 10;
  gate.command(cmd(30, 0), before_wrap);
  uint32_t not_wrapped_yet = UINT32_MAX - 5;  // 5 ms after the command, before the wrap
  TEST_ASSERT_EQUAL_INT16(
      30, gate.output(not_wrapped_yet, StopLatch(), armed_at(not_wrapped_yet)).speed_cm_s);
  uint32_t still_fresh = DRIVE_TIMEOUT_MS - 20;  // wrapped: TIMEOUT - 9 ms after the command
  TEST_ASSERT_EQUAL_INT16(30,
                          gate.output(still_fresh, StopLatch(), armed_at(still_fresh)).speed_cm_s);
  uint32_t stale = DRIVE_TIMEOUT_MS;  // TIMEOUT + 11 ms after the command
  assert_stopped(gate.output(stale, StopLatch(), armed_at(stale)));
}

// ---- mix ----

// Frozen test values, not the rover's (those are untuned placeholders).
static const aapi::DriveParams P{/*track_cm=*/20.0f, /*full_speed_cm_s=*/100.0f,
                                 /*min_duty=*/55, /*max_speed_cm_s=*/100.0f};

void test_mix_zero_is_stopped() {
  aapi::Wheels w = aapi::mix(cmd(0, 0), P);
  TEST_ASSERT_EQUAL_INT8(0, w.left.dir);
  TEST_ASSERT_EQUAL_UINT8(0, w.left.duty);
  TEST_ASSERT_EQUAL_INT8(0, w.right.dir);
  TEST_ASSERT_EQUAL_UINT8(0, w.right.duty);
}

void test_mix_straight_forward_and_reverse() {
  aapi::Wheels fwd = aapi::mix(cmd(50, 0), P);
  TEST_ASSERT_EQUAL_INT8(1, fwd.left.dir);
  TEST_ASSERT_EQUAL_INT8(1, fwd.right.dir);
  TEST_ASSERT_EQUAL_UINT8(fwd.left.duty, fwd.right.duty);
  aapi::Wheels rev = aapi::mix(cmd(-50, 0), P);
  TEST_ASSERT_EQUAL_INT8(-1, rev.left.dir);
  TEST_ASSERT_EQUAL_INT8(-1, rev.right.dir);
  TEST_ASSERT_EQUAL_UINT8(fwd.left.duty, rev.left.duty);
}

void test_mix_positive_turn_speeds_up_the_right_wheel() {
  aapi::Wheels w = aapi::mix(cmd(50, 3000), P);  // +30 deg/s = left
  TEST_ASSERT_EQUAL_INT8(1, w.left.dir);
  TEST_ASSERT_EQUAL_INT8(1, w.right.dir);
  TEST_ASSERT_GREATER_THAN_UINT8(w.left.duty, w.right.duty);
}

void test_mix_spin_on_the_spot() {
  aapi::Wheels w = aapi::mix(cmd(0, -9000), P);  // -90 deg/s = right
  TEST_ASSERT_EQUAL_INT8(1, w.left.dir);
  TEST_ASSERT_EQUAL_INT8(-1, w.right.dir);
  TEST_ASSERT_EQUAL_UINT8(w.left.duty, w.right.duty);
}

void test_mix_deadband_and_full_speed() {
  // the slowest nonzero command still gets at least min_duty (else the wheel wouldn't turn)
  uint8_t slowest = aapi::mix(cmd(1, 0), P).left.duty;
  TEST_ASSERT_GREATER_OR_EQUAL_UINT8(P.min_duty, slowest);
  TEST_ASSERT_LESS_THAN_UINT8(P.min_duty + 5, slowest);
  TEST_ASSERT_EQUAL_UINT8(
      255, aapi::mix(cmd(static_cast<int16_t>(P.full_speed_cm_s), 0), P).left.duty);
}

void test_mix_scales_both_wheels_over_the_cap() {
  // 100 cm/s + a left turn: the right wheel would exceed the cap, so both scale down together.
  aapi::Wheels w = aapi::mix(cmd(100, 6000), P);
  aapi::Wheels gentle = aapi::mix(cmd(50, 3000), P);  // same shape at half the speed
  TEST_ASSERT_EQUAL_UINT8(255, w.right.duty);          // fastest wheel exactly at the cap
  TEST_ASSERT_LESS_THAN_UINT8(255, w.left.duty);       // the slower wheel kept slower
  // ratio kept: left/right wheel speed is the same as for the half-speed command
  float r_capped = (w.left.duty - P.min_duty) / static_cast<float>(w.right.duty - P.min_duty);
  float r_gentle =
      (gentle.left.duty - P.min_duty) / static_cast<float>(gentle.right.duty - P.min_duty);
  TEST_ASSERT_FLOAT_WITHIN(0.02f, r_gentle, r_capped);
}

// ---- l298n_levels ----

static aapi::MotorOut motor(int8_t dir, uint8_t duty) {
  aapi::MotorOut m;
  m.dir = dir;
  m.duty = duty;
  return m;
}

static void assert_levels(bool in1, bool in2, uint8_t duty, const aapi::ChannelLevels& got) {
  TEST_ASSERT_EQUAL(in1, got.in1);
  TEST_ASSERT_EQUAL(in2, got.in2);
  TEST_ASSERT_EQUAL_UINT8(duty, got.en_duty);
}

void test_l298n_forward_and_reverse() {
  assert_levels(true, false, 120, aapi::l298n_levels(motor(1, 120), false));
  assert_levels(false, true, 90, aapi::l298n_levels(motor(-1, 90), false));
}

void test_l298n_flip_swaps_direction() {
  assert_levels(false, true, 120, aapi::l298n_levels(motor(1, 120), true));
  assert_levels(true, false, 90, aapi::l298n_levels(motor(-1, 90), true));
}

void test_l298n_stop_brakes_with_or_without_flip() {
  assert_levels(false, false, 255, aapi::l298n_levels(motor(0, 0), false));
  assert_levels(false, false, 255, aapi::l298n_levels(motor(0, 0), true));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_gate_without_command_is_stopped);
  RUN_TEST(test_gate_passes_fresh_command);
  RUN_TEST(test_gate_caps_speed_both_directions);
  RUN_TEST(test_gate_latch_zeroes_speed_and_turn);
  RUN_TEST(test_gate_needs_armed_watchdog);
  RUN_TEST(test_gate_pi_lost_is_stopped);
  RUN_TEST(test_gate_times_out_only_after_more_than_timeout);
  RUN_TEST(test_gate_drop_forgets_until_new_command);
  RUN_TEST(test_gate_timeout_survives_millis_wrap);
  RUN_TEST(test_mix_zero_is_stopped);
  RUN_TEST(test_mix_straight_forward_and_reverse);
  RUN_TEST(test_mix_positive_turn_speeds_up_the_right_wheel);
  RUN_TEST(test_mix_spin_on_the_spot);
  RUN_TEST(test_mix_deadband_and_full_speed);
  RUN_TEST(test_mix_scales_both_wheels_over_the_cap);
  RUN_TEST(test_l298n_forward_and_reverse);
  RUN_TEST(test_l298n_flip_swaps_direction);
  RUN_TEST(test_l298n_stop_brakes_with_or_without_flip);
  return UNITY_END();
}
