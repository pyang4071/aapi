"""ID numbers for message type numbers and addresses.

The 16 codewords: 0x00 1E 27 39 4B 55 6C 72 8D 93 AA B4 C6 D8 E1 FF.
"""

from enum import IntEnum


class SerialType(IntEnum):
    """Byte 0 of a serial frame on the Pi <-> ESP32 cable (§5). Spare: B4 C6 D8 E1 FF."""

    HEARTBEAT = 0x1E
    DRIVE = 0x27
    SERVO = 0x39
    PROBE = 0x4B
    LORA_TX = 0x55
    CONFIG = 0x6C
    ODOM = 0x72
    LORA_RX = 0x8D
    HW_STATUS = 0x93
    STOP_CLEAR = 0xAA  # Pi -> ESP: release the STOP latch (Pi decides, after RESUME)


class LoraType(IntEnum):
    """Byte 1 of a LoRa packet header, over the air (§4). Spare: FF."""

    # base -> rover
    BEACON = 0x1E
    STOP = 0x27
    RESUME = 0x39
    MISSION_LOAD = 0x4B
    WAYPOINTS = 0x55
    MISSION_START = 0x6C
    MISSION_ABORT = 0x72
    RETURN_HOME = 0x8D
    TELEOP = 0x93
    SET_PARAM = 0xAA
    TEXT = 0xB4  # debug chat text, either direction
    # rover -> base
    STATUS = 0xC6
    ACK = 0xD8
    EVENT = 0xE1


class Address(IntEnum):
    """src/dst values in the LoRa header. Rovers are 0x01-0xFE."""

    BASE = 0x00
    BROADCAST = 0xFF


# Safety timing (§5). Generated into aapi_ids.h so the Pi and the ESP32 agree.
HEARTBEAT_PERIOD_MS = 100  # Pi -> ESP HEARTBEAT, 10 Hz
PI_HEARTBEAT_TIMEOUT_MS = 300  # ESP32: no HEARTBEAT for longer than this -> PI_LOST
MAX_SPEED_CM_S = 100  # §5 rule 4: no wheel faster than 1 m/s, whatever the Pi asks
# §5 rule 6: no DRIVE for longer than this -> motors stop. Placeholder, untuned; must stay
# >= 2 DRIVE periods and under the TELEOP deadman (tests/protocol/test_ids.py).
DRIVE_TIMEOUT_MS = 200

# Base Pi only (not generated): resend TELEOP this often while driving. Placeholder, untuned;
# keep it well under the rover's 1 s TELEOP deadman (§2) so a few lost packets don't stop it.
TELEOP_PERIOD_MS = 250

# Rover Pi only (not generated yet). §2: no TELEOP for this long -> stop, back to IDLE.
TELEOP_DEADMAN_MS = 1000
# §5: DRIVE to the ESP32 at 20 Hz while in TELEOP.
DRIVE_PERIOD_MS = 50
