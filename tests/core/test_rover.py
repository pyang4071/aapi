from aapi.core.rover.mission import Mission, Mode
from aapi.core.rover.rover import (
    CONFIG_PERIOD_MS,
    ClearStopLatch,
    ModeChanged,
    Rover,
    SendConfig,
    SendHeartbeat,
    ShowText,
)
from aapi.protocol.ids import HEARTBEAT_PERIOD_MS, Address
from aapi.protocol.messages import Packet, Resume, Stop, Text
from aapi.protocol.serial_msgs import LoraRx

NET, ME, BASE = 0xA7, 3, Address.BASE


def rx(pkt: Packet, rssi: int = -40, snr_qdb: int = 8) -> LoraRx:
    return LoraRx(rssi, snr_qdb, pkt.encode())


def test_mission_starts_idle() -> None:
    assert Mission().mode is Mode.IDLE


def test_stop_then_resume_clears_latch_after_leaving_stopped() -> None:
    rover = Rover(NET, ME)
    assert rover.on_lora(rx(Stop(NET, BASE, ME, 1, 0))) == [
        ModeChanged(Mode.IDLE, Mode.STOPPED)
    ]
    assert rover.on_lora(rx(Resume(NET, BASE, ME, 2))) == [
        ModeChanged(Mode.STOPPED, Mode.IDLE),
        ClearStopLatch(),
    ]
    assert rover.mission.mode is Mode.IDLE


def test_resume_when_not_stopped_is_ignored() -> None:
    assert Rover(NET, ME).on_lora(rx(Resume(NET, BASE, ME, 1))) == []


def test_repeat_stop_keeps_previous_mode() -> None:
    rover = Rover(NET, ME)
    rover.on_lora(rx(Stop(NET, BASE, ME, 1, 0)))
    assert rover.on_lora(rx(Stop(NET, BASE, ME, 2, 0))) == []  # new seq, still STOPPED
    rover.on_lora(rx(Resume(NET, BASE, ME, 3)))
    assert rover.mission.mode is Mode.IDLE


def test_text_is_shown_with_signal() -> None:
    actions = Rover(NET, ME).on_lora(rx(Text(NET, BASE, ME, 1, b"hi"), -55, 6))
    assert actions == [ShowText(BASE, b"hi", -55, 1.5)]


def test_filtered_packet_gives_no_actions() -> None:
    assert Rover(NET, ME).on_lora(rx(Stop(NET + 1, BASE, ME, 1, 0))) == []


def test_heartbeat_on_first_tick_then_every_period() -> None:
    rover = Rover(NET, ME)
    t = 1000
    assert SendHeartbeat() in rover.tick(t)
    assert SendHeartbeat() not in rover.tick(t + HEARTBEAT_PERIOD_MS - 1)
    assert SendHeartbeat() in rover.tick(t + HEARTBEAT_PERIOD_MS)


def test_config_on_first_tick_then_every_config_period() -> None:
    rover = Rover(NET, ME)
    t = 1000
    assert SendConfig(NET, ME) in rover.tick(t)
    # a heartbeat in between must not reset the config timer
    rover.tick(t + HEARTBEAT_PERIOD_MS)
    assert SendConfig(NET, ME) not in rover.tick(t + CONFIG_PERIOD_MS - 1)
    assert SendConfig(NET, ME) in rover.tick(t + CONFIG_PERIOD_MS)
