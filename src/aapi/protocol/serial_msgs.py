"""Serial-link message payloads"""

from dataclasses import dataclass

from aapi.protocol.errors import DecodeError, EncodeError
from aapi.protocol.framing import LORA_RX_HEADER_LEN, MAX_LORA_PACKET


@dataclass(frozen=True)
class LoraRx:
    """ESP32 → Pi: one LoRa packet as received. Wire: rssi i16 | snr i8 | packet."""

    rssi_dbm: int  # signal strength, dBm
    snr_qdb: int  # signal-to-noise ratio in 0.25 dB steps (the SX1262's resolution)
    packet: bytes  # the raw bytes that came over the air

    @property
    def snr_db(self) -> float:
        return self.snr_qdb / 4

    def encode(self) -> bytes:
        if not -0x8000 <= self.rssi_dbm <= 0x7FFF:
            raise EncodeError(f"rssi_dbm out of i16 range: {self.rssi_dbm}")
        if not -0x80 <= self.snr_qdb <= 0x7F:
            raise EncodeError(f"snr_qdb out of i8 range: {self.snr_qdb}")
        if len(self.packet) > MAX_LORA_PACKET:
            raise EncodeError(
                f"packet too long: {len(self.packet)} > {MAX_LORA_PACKET}"
            )
        return (
            self.rssi_dbm.to_bytes(2, "little", signed=True)
            + self.snr_qdb.to_bytes(1, "little", signed=True)
            + self.packet
        )

    @classmethod
    def decode(cls, payload: bytes) -> "LoraRx":
        if len(payload) < LORA_RX_HEADER_LEN:
            raise DecodeError(f"LORA_RX too short: {len(payload)} bytes")
        if len(payload) > LORA_RX_HEADER_LEN + MAX_LORA_PACKET:
            raise DecodeError(f"LORA_RX too long: {len(payload)} bytes")
        return cls(
            rssi_dbm=int.from_bytes(payload[0:2], "little", signed=True),
            snr_qdb=int.from_bytes(payload[2:3], "little", signed=True),
            packet=bytes(payload[LORA_RX_HEADER_LEN:]),
        )


@dataclass(frozen=True)
class Config:
    """Pi -> ESP32: who this rover is. Wire: net_id u8 | rover_id u8 (§5).

    Slot offset, LoRa settings and limits get added when something uses them.
    """

    net_id: int
    rover_id: int

    LEN = 2

    def encode(self) -> bytes:
        """[net_id, rover_id]; EncodeError if either is outside 0-255."""
        for name, value in (("net_id", self.net_id), ("rover_id", self.rover_id)):
            if not 0 <= value <= 0xFF:
                raise EncodeError(f"{name} out of u8 range: {value}")
        return bytes([self.net_id, self.rover_id])

    @classmethod
    def decode(cls, payload: bytes) -> "Config":
        """DecodeError unless the payload is exactly LEN bytes."""
        if len(payload) != cls.LEN:
            raise DecodeError(f"CONFIG must be {cls.LEN} bytes, got {len(payload)}")
        return cls(net_id=payload[0], rover_id=payload[1])


@dataclass(frozen=True)
class Drive:
    """Pi -> ESP32: drive now. Wire: speed cm/s i16 | turn centi-deg/s i16 (§5; + turn = left).

    The ESP32 caps the speed (§5 rule 4) and mixes speed + turn into left/right wheels.
    """

    speed_cm_s: int
    turn_cdeg_s: int

    LEN = 4

    def encode(self) -> bytes:
        """EncodeError if either field is outside the i16 range."""
        fields = (("speed_cm_s", self.speed_cm_s), ("turn_cdeg_s", self.turn_cdeg_s))
        for name, value in fields:
            if not -0x8000 <= value <= 0x7FFF:
                raise EncodeError(f"{name} out of i16 range: {value}")
        return b"".join(v.to_bytes(2, "little", signed=True) for _, v in fields)

    @classmethod
    def decode(cls, payload: bytes) -> "Drive":
        """DecodeError unless the payload is exactly LEN bytes."""
        if len(payload) != cls.LEN:
            raise DecodeError(f"DRIVE must be {cls.LEN} bytes, got {len(payload)}")
        return cls(
            speed_cm_s=int.from_bytes(payload[0:2], "little", signed=True),
            turn_cdeg_s=int.from_bytes(payload[2:4], "little", signed=True),
        )
