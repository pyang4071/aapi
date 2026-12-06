// Pin map for the Heltec WiFi LoRa 32 V3 (ESP32-S3) and what's wired to it. The only place pin
// numbers live. No Arduino: plain constants plus compile-time checks, so a pin clash fails the
// build instead of driving the wrong output.
//
// Unverified until checked on the real board (see heltec_radio.h): verify against the Heltec V3
// pinout before wiring anything new.
#pragma once

#include <stdint.h>

namespace aapi {
namespace pins {

constexpr int8_t UNSET = -1;  // not wired yet

// --- On the board ---
constexpr int8_t LED = 35;  // white user LED
// SX1262 radio (SPI SCK 9, MOSI 10, MISO 11 are used by the radio too)
constexpr int8_t RADIO_NSS = 8;
constexpr int8_t RADIO_DIO1 = 14;
constexpr int8_t RADIO_RST = 12;
constexpr int8_t RADIO_BUSY = 13;

// --- L298N motor driver, differential drive: channel A = left, channel B = right ---
// EN pins take PWM (speed); IN pins set direction. Wired 2026-12-06 in L298N header order
// (ENA IN1 IN2 IN3 IN4 ENB = GPIO 2-7). GPIO 3 is an ESP32-S3 strapping pin (JTAG select, only
// read at boot with an eFuse set): harmless here.
constexpr int8_t LEFT_EN = 2;    // ENA
constexpr int8_t LEFT_IN1 = 3;   // IN1
constexpr int8_t LEFT_IN2 = 4;   // IN2
constexpr int8_t RIGHT_IN3 = 5;  // IN3
constexpr int8_t RIGHT_IN4 = 6;  // IN4
constexpr int8_t RIGHT_EN = 7;   // ENB
// Swap a motor's direction in code instead of rewiring it.
// TODO(team): set true if that wheel turns backwards on a forward command.
constexpr bool LEFT_FLIP = false;
constexpr bool RIGHT_FLIP = false;

// Pins the board already uses: never wire a motor to these.
// 0 PRG button (strapping) | 1, 37 battery ADC + its control | 8-14 radio + SPI | 17, 18, 21 OLED
// 19, 20 USB | 26-32 flash/PSRAM | 35 LED | 36 Vext power switch | 43, 44 UART0 (USB serial)
constexpr int8_t RESERVED[] = {0,  1,  8,  9,  10, 11, 12, 13, 14, 17, 18, 19, 20, 21,
                               26, 27, 28, 29, 30, 31, 32, 35, 36, 37, 43, 44};
constexpr int8_t MOTOR[] = {LEFT_EN, LEFT_IN1, LEFT_IN2, RIGHT_EN, RIGHT_IN3, RIGHT_IN4};
constexpr unsigned RESERVED_N = sizeof(RESERVED) / sizeof(RESERVED[0]);
constexpr unsigned MOTOR_N = sizeof(MOTOR) / sizeof(MOTOR[0]);

// --- Compile-time checks (C++11-style recursion: one return per constexpr function) ---
constexpr bool in_list(int8_t pin, const int8_t* list, unsigned n) {
  return n > 0 && (list[0] == pin || in_list(pin, list + 1, n - 1));
}
// No set motor pin is a board pin.
constexpr bool motors_avoid_reserved(unsigned i = 0) {
  return i >= MOTOR_N ||
         ((MOTOR[i] == UNSET || !in_list(MOTOR[i], RESERVED, RESERVED_N)) &&
          motors_avoid_reserved(i + 1));
}
// No two set motor pins are the same.
constexpr bool motors_distinct(unsigned i = 0) {
  return i >= MOTOR_N ||
         ((MOTOR[i] == UNSET || !in_list(MOTOR[i], MOTOR + i + 1, MOTOR_N - i - 1)) &&
          motors_distinct(i + 1));
}
constexpr bool all_set(unsigned i = 0) {
  return i >= MOTOR_N || (MOTOR[i] != UNSET && all_set(i + 1));
}
// The motor code refuses to drive until this is true.
constexpr bool motors_wired() { return all_set(); }

static_assert(motors_avoid_reserved(), "a motor pin is one the board already uses (see RESERVED)");
static_assert(motors_distinct(), "two motor pins share a GPIO");

}  // namespace pins
}  // namespace aapi
