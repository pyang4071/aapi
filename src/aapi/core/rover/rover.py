"""Rover Pi logic, sans-IO: LoRa packets and time in, actions out.

The app (aapi-rover) feeds it and carries out the actions; the simulator can do the same with
no serial port.
"""

from dataclasses import dataclass

from aapi.core.rover.link import Link
from aapi.core.rover.mission import Mission, Mode
from aapi.protocol.ids import HEARTBEAT_PERIOD_MS
from aapi.protocol.messages import Resume, Stop, Text
from aapi.protocol.serial_msgs import LoraRx

# Resend CONFIG so an ESP32 that reset on its own is configured again.
CONFIG_PERIOD_MS = 1000


@dataclass(frozen=True)
class ModeChanged:
    old: Mode
    new: Mode


@dataclass(frozen=True)
class ClearStopLatch:
    """Send STOP_CLEAR to the ESP32: the Pi has handled RESUME."""


@dataclass(frozen=True)
class SendHeartbeat:
    """Send HEARTBEAT to the ESP32 (§5 rule 1)."""


@dataclass(frozen=True)
class SendConfig:
    """Send CONFIG (who this rover is) to the ESP32."""

    net_id: int
    rover_id: int


@dataclass(frozen=True)
class ShowText:
    src: int
    text: bytes
    rssi_dbm: int
    snr_db: float


Action = ModeChanged | ClearStopLatch | SendHeartbeat | SendConfig | ShowText


class Rover:
    def __init__(self, net_id: int, rover_id: int) -> None:
        self.link = Link(net_id, rover_id)
        self.mission = Mission()
        self._last_heartbeat_ms: int | None = None  # None: none sent yet
        self._last_config_ms: int | None = None  # None: none sent yet

    def on_lora(self, rx: LoraRx) -> list[Action]:
        """One packet from a LORA_RX frame.

        Not accepted by the link -> [].
        Stop   -> [ModeChanged] if the mode changed, else [].
        Resume -> [ModeChanged, ClearStopLatch] if the mode changed (the latch is released only
                  after the Pi has left STOPPED), else [].
        Text   -> [ShowText] with the packet's src and text and rx's signal readings.
        Other types -> [].
        """
        pkt = self.link.accept(rx.packet)
        old = self.mission.mode
        if isinstance(pkt, Stop):
            if self.mission.stop():
                return [ModeChanged(old, self.mission.mode)]
        elif isinstance(pkt, Resume):
            if self.mission.resume():
                return [ModeChanged(old, self.mission.mode), ClearStopLatch()]
        elif isinstance(pkt, Text):
            return [ShowText(pkt.src, pkt.text, rx.rssi_dbm, rx.snr_db)]
        return []

    def tick(self, now_ms: int) -> list[Action]:
        """Call often. Periodic messages to the ESP32, each on its own timer:
        SendHeartbeat on the first call and every HEARTBEAT_PERIOD_MS;
        SendConfig on the first call and every CONFIG_PERIOD_MS."""
        return self._heartbeat(now_ms) + self._config(now_ms)

    def _heartbeat(self, now_ms: int) -> list[Action]:
        last = self._last_heartbeat_ms
        if last is not None and now_ms - last < HEARTBEAT_PERIOD_MS:
            return []
        self._last_heartbeat_ms = now_ms
        return [SendHeartbeat()]

    def _config(self, now_ms: int) -> list[Action]:
        last = self._last_config_ms
        if last is not None and now_ms - last < CONFIG_PERIOD_MS:
            return []
        self._last_config_ms = now_ms
        return [SendConfig(self.link.net_id, self.link.rover_id)]
