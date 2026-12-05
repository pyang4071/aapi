// Rover ESP32: LoRa <-> UART for the rover Pi, the STOP latch, and the L298N drive motors

#include <Arduino.h>

#include "aapi_ids.h"
#include "board_pins.h"
#include "drive_gate.h"
#include "drive_params.h"
#include "framing.h"
#include "heltec_radio.h"
#include "l298n.h"
#include "lora_header.h"
#include "pi_watchdog.h"
#include "serial_msgs.h"
#include "stop_latch.h"

constexpr unsigned long BAUD = 460800;
constexpr size_t SERIAL_RX_BUFFER = 4 * aapi::MAX_FRAME_LEN;

constexpr int LED_PIN = aapi::pins::LED;  // steady on = STOP latched; slow blink = PI_LOST; fast = radio failure
constexpr unsigned long PI_LOST_BLINK_MS = 500;  // LED toggle period while PI_LOST

aapi::FrameDecoder decoder;
aapi::Identity identity;  // unconfigured (any STOP counts) until the Pi sends CONFIG
aapi::StopLatch latch;
aapi::PiWatchdog watchdog;  // armed by the first HEARTBEAT
aapi::DriveGate gate;       // last DRIVE + the rules for using it

// L298N PWM on the EN pins. The L298N switches slowly, so keep the frequency low.
constexpr uint32_t PWM_FREQ_HZ = 1000;  // placeholder, untuned (may whine; tune on the rover)
constexpr uint8_t PWM_BITS = 8;         // duty 0-255, as mix() gives it
constexpr uint8_t LEFT_PWM_CH = 0;
constexpr uint8_t RIGHT_PWM_CH = 1;

// fast blink => error
void fail_forever() {
  pinMode(LED_PIN, OUTPUT);
  while (true) {
    digitalWrite(LED_PIN, !digitalRead(LED_PIN));
    delay(100);
  }
}

// Write one L298N channel. Only called when the motor pins are set.
void write_channel(int8_t in_a, int8_t in_b, uint8_t pwm_ch, const aapi::ChannelLevels& lv) {
  digitalWrite(static_cast<uint8_t>(in_a), lv.in1 ? HIGH : LOW);
  digitalWrite(static_cast<uint8_t>(in_b), lv.in2 ? HIGH : LOW);
  ledcWrite(pwm_ch, lv.en_duty);
}

// Drive both motors. Skipped until the pins are set (motors_wired() is constexpr, so this
// compiles away). Pins are only rewritten when the output changes.
void apply(const aapi::Wheels& w) {
  if (!aapi::pins::motors_wired()) {
    return;
  }
  static bool written = false;
  static aapi::Wheels last;
  if (written && w.left.dir == last.left.dir && w.left.duty == last.left.duty &&
      w.right.dir == last.right.dir && w.right.duty == last.right.duty) {
    return;
  }
  using namespace aapi::pins;
  write_channel(LEFT_IN1, LEFT_IN2, LEFT_PWM_CH, aapi::l298n_levels(w.left, LEFT_FLIP));
  write_channel(RIGHT_IN3, RIGHT_IN4, RIGHT_PWM_CH, aapi::l298n_levels(w.right, RIGHT_FLIP));
  last = w;
  written = true;
}

// Brake both motors now (Wheels{} = both stopped).
void stop_motors() {
  apply(aapi::Wheels{});
}

void motors_begin() {
  if (!aapi::pins::motors_wired()) {
    return;
  }
  using namespace aapi::pins;
  for (int8_t pin : {LEFT_IN1, LEFT_IN2, RIGHT_IN3, RIGHT_IN4}) {
    pinMode(static_cast<uint8_t>(pin), OUTPUT);
  }
  ledcSetup(LEFT_PWM_CH, PWM_FREQ_HZ, PWM_BITS);
  ledcSetup(RIGHT_PWM_CH, PWM_FREQ_HZ, PWM_BITS);
  ledcAttachPin(static_cast<uint8_t>(LEFT_EN), LEFT_PWM_CH);
  ledcAttachPin(static_cast<uint8_t>(RIGHT_EN), RIGHT_PWM_CH);
  stop_motors();
}

void setup() {
  motors_begin();  // first: brake the motors as soon as possible after a reset
  Serial.setRxBufferSize(SERIAL_RX_BUFFER); 
  Serial.begin(BAUD);
  pinMode(LED_PIN, OUTPUT);

  if (!aapi::radio_begin()) {
    fail_forever();  // wrong pins, wrong TCXO voltage, or radio not answering
  }
}

// A good frame came in over serial. payload() is only valid until the next feed().
void handle_frame() {
  switch (decoder.type()) {
    case aapi::serial::LORA_TX:
      aapi::radio_send(decoder.payload(), decoder.payload_len());  // rejects lengths it can't send
      break;
    case aapi::serial::STOP_CLEAR:
      latch.clear();
      break;
    case aapi::serial::HEARTBEAT:
      watchdog.feed(millis());
      break;
    case aapi::serial::DRIVE: {
      aapi::DriveCmd cmd;
      if (watchdog.armed() && aapi::decode_drive(decoder.payload(), decoder.payload_len(), &cmd)) {
        gate.command(cmd, millis());  // ignored until the first HEARTBEAT
      }
      break;
    }
    case aapi::serial::CONFIG:
      aapi::decode_config(decoder.payload(), decoder.payload_len(), &identity);  // bad: keep old
      break;
    default:
      break;  // SERVO, PROBE, ...: not used yet
  }
}

// Send a received LoRa packet to the Pi with its signal readings.
void forward_packet(const aapi::RadioPacket& pkt) {
  uint8_t payload[aapi::MAX_PAYLOAD_LEN];
  size_t n = aapi::encode_lora_rx(pkt.rssi_dbm, pkt.snr_qdb, pkt.data, pkt.len, payload,
                                  sizeof(payload));
  uint8_t frame[aapi::MAX_FRAME_LEN];
  size_t m = aapi::encode_frame(aapi::serial::LORA_RX, payload, n, frame, sizeof(frame));
  if (n > 0 && m > 0) {
    Serial.write(frame, m);
  }
}

// A LoRa packet arrived: decide from the header alone
void handle_packet(const aapi::RadioPacket& pkt) {
  aapi::LoraHeader h;
  if (!aapi::parse_header(pkt.data, pkt.len, &h)) {
    return; 
  }

  switch (aapi::classify(h, identity)) {
    case aapi::Action::DROP:
      return;  // not our network
    case aapi::Action::STOP:
      latch.trip(0);
      gate.drop();  // clearing the latch must not bring the old command back
      stop_motors();
      break;
    case aapi::Action::FORWARD:
      break;
  }
  forward_packet(pkt);
}

void loop() {
  // --- serial -> LoRa ---
  while (Serial.available() > 0) {
    if (decoder.feed(static_cast<uint8_t>(Serial.read()))) {
      handle_frame();
    }
  }

  // --- LoRa -> serial ---
  static aapi::RadioPacket pkt;  // static: 260 B off the loop stack
  if (aapi::radio_poll(pkt)) {
    handle_packet(pkt);
  }

  // Safety rule 1: no Pi heartbeat -> stop. Repeated every pass (harmless); no delay() so the
  // loop keeps reading serial and radio.
  unsigned long now = millis();
  if (watchdog.lost(now)) {
    gate.drop();  // heartbeats returning must not bring the old command back
    stop_motors();
    digitalWrite(LED_PIN, (now / PI_LOST_BLINK_MS) % 2 ? HIGH : LOW);  // slow blink
  } else {
    digitalWrite(LED_PIN, latch.active() ? HIGH : LOW);
  }

  // The gate gives {0, 0} unless every §5 rule allows driving; mix() caps each wheel.
  apply(aapi::mix(gate.output(now, latch, watchdog), aapi::ROVER_DRIVE));
}
