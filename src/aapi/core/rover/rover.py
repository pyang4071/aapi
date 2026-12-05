"""Rover Pi logic, sans-IO: LoRa packets and time in, actions out.

The app (aapi-rover) feeds it and carries out the actions; the simulator can do the same with
no serial port.
"""

from dataclasses import dataclass

from aapi.core.rover.link import Link
from aapi.core.rover.mission import Mission, Mode
from aapi.protocol.ids import DRIVE_PERIOD_MS, HEARTBEAT_PERIOD_MS, TELEOP_DEADMAN_MS
from aapi.protocol.messages import Resume, Stop, Teleop, Text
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


@dataclass(frozen=True)
class SendDrive:
    """Send DRIVE to the ESP32 (§5): speed cm/s, turn centi-deg/s (+ = left)."""

    speed_cm_s: int
    turn_cdeg_s: int


STOP_DRIVE = SendDrive(
    0, 0
)  # sent once whenever TELEOP ends: the ESP32 keeps the last DRIVE

Action = (
    ModeChanged | ClearStopLatch | SendHeartbeat | SendConfig | ShowText | SendDrive
)


class Rover:
    def __init__(self, net_id: int, rover_id: int) -> None:
        self.link = Link(net_id, rover_id)
        self.mission = Mission()
        self._last_heartbeat_ms: int | None = None  # None: none sent yet
        self._last_config_ms: int | None = None  # None: none sent yet
        self._drive = STOP_DRIVE  # the latest TELEOP, in DRIVE units
        self._last_teleop_ms = 0  # when it arrived (deadman)
        self._last_drive_ms: int | None = None  # None: none sent in this TELEOP yet

    def on_lora(self, rx: LoraRx, now_ms: int) -> list[Action]:
        """One packet from a LORA_RX frame, received at now_ms.

        Not accepted by the link -> [].
        Stop   -> [ModeChanged] if the mode changed (+ STOP_DRIVE if it left TELEOP), else [].
        Teleop -> ignored while STOPPED. Otherwise store the command, restart the deadman, and
                  [ModeChanged] if this entered TELEOP, else []. tick() sends the DRIVEs.
        Resume -> [ModeChanged, ClearStopLatch] if the mode changed (the latch is released only
                  after the Pi has left STOPPED), else [].
        Text   -> [ShowText] with the packet's src and text and rx's signal readings.
        Other types -> [].
        """
        pkt = self.link.accept(rx.packet)
        old = self.mission.mode
        if isinstance(pkt, Stop):
            if self.mission.stop():
                changed: list[Action] = [ModeChanged(old, self.mission.mode)]
                return changed + [STOP_DRIVE] if old is Mode.TELEOP else changed
        elif isinstance(pkt, Teleop):
            if self.mission.mode is Mode.STOPPED:
                return []
            self._drive = SendDrive(pkt.speed_cm_s, pkt.turn_deg_s * 100)
            self._last_teleop_ms = now_ms
            if self.mission.teleop():
                self._last_drive_ms = None  # first tick in TELEOP sends at once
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
        SendConfig on the first call and every CONFIG_PERIOD_MS;
        in TELEOP, SendDrive on the first tick and every DRIVE_PERIOD_MS, until no TELEOP has
        come for TELEOP_DEADMAN_MS -> [ModeChanged(TELEOP, IDLE), STOP_DRIVE]."""
        return self._heartbeat(now_ms) + self._config(now_ms) + self._teleop(now_ms)

    def _teleop(self, now_ms: int) -> list[Action]:
        if self.mission.mode is not Mode.TELEOP:
            return []
        if now_ms - self._last_teleop_ms >= TELEOP_DEADMAN_MS:
            self.mission.end_teleop()
            return [ModeChanged(Mode.TELEOP, Mode.IDLE), STOP_DRIVE]
        last = self._last_drive_ms
        if last is not None and now_ms - last < DRIVE_PERIOD_MS:
            return []
        # Count from when this DRIVE was due, not when the tick came, so the average rate is
        # exact (ticks are coarse); after a stall of over a period, restart rather than burst.
        if last is not None and now_ms - last < 2 * DRIVE_PERIOD_MS:
            self._last_drive_ms = last + DRIVE_PERIOD_MS
        else:
            self._last_drive_ms = now_ms
        return [self._drive]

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
