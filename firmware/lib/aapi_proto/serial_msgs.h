// Serial-link message payloads (architecture.md §5). Twin of src/aapi/protocol/serial_msgs.py.
// No Arduino, no heap.
#pragma once

#include <stddef.h>
#include <stdint.h>

#include "aapi_ids.h"
#include "lora_header.h"

namespace aapi {

// LORA_RX payload: rssi i16 (dBm) | snr i8 (0.25 dB steps) | packet. Little-endian.
// Writes into out and returns the payload length, or 0 if len > MAX_LORA_PACKET or out_cap is
// too small. out_cap >= MAX_PAYLOAD_LEN always fits.
size_t encode_lora_rx(int16_t rssi_dbm, int8_t snr_qdb, const uint8_t* pkt, size_t len,
                      uint8_t* out, size_t out_cap);

// CONFIG payload: net_id u8 | rover_id u8. On success fills out (configured = true) and returns
// true. Wrong length -> false and out is left untouched (a bad frame can't un-configure).
bool decode_config(const uint8_t* payload, size_t len, Identity* out);

// One DRIVE command (§5): speed cm/s, turn rate centi-deg/s (+ = left).
struct DriveCmd {
  int16_t speed_cm_s = 0;
  int16_t turn_cdeg_s = 0;
};

// DRIVE payload: speed i16 | turn i16, little-endian. Wrong length -> false, out untouched.
bool decode_drive(const uint8_t* payload, size_t len, DriveCmd* out);

// RadioLib gives floats; these round and clamp them to the wire types.
int16_t rssi_to_dbm(float rssi_dbm);
int8_t snr_to_qdb(float snr_db);  // 7.5 dB -> 30

}  // namespace aapi
