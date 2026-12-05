from aapi.core.rover.mission import Mission, Mode
from aapi.core.rover.rover import (
    CONFIG_PERIOD_MS,
    STOP_DRIVE,
    Action,
    ClearStopLatch,
    ModeChanged,
    Rover,
    SendConfig,
    SendDrive,
    SendHeartbeat,
    ShowText,
)
from aapi.protocol.ids import (
    DRIVE_PERIOD_MS,
    HEARTBEAT_PERIOD_MS,
    TELEOP_DEADMAN_MS,
    Address,
)
from aapi.protocol.messages import Packet, Resume, Stop, Teleop, Text
from aapi.protocol.serial_msgs import LoraRx

NET, ME, BASE = 0xA7, 3, Address.BASE


def rx(pkt: Packet, rssi: int = -40, snr_qdb: int = 8) -> LoraRx:
    return LoraRx(rssi, snr_qdb, pkt.encode())


def test_mission_starts_idle() -> None:
    assert Mission().mode is Mode.IDLE


def test_stop_then_resume_clears_latch_after_leaving_stopped() -> None:
    rover = Rover(NET, ME)
    assert rover.on_lora(rx(Stop(NET, BASE, ME, 1, 0)), 0) == [
        ModeChanged(Mode.IDLE, Mode.STOPPED)
    ]
    assert rover.on_lora(rx(Resume(NET, BASE, ME, 2)), 0) == [
        ModeChanged(Mode.STOPPED, Mode.IDLE),
        ClearStopLatch(),
    ]
    assert rover.mission.mode is Mode.IDLE


def test_resume_when_not_stopped_is_ignored() -> None:
    assert Rover(NET, ME).on_lora(rx(Resume(NET, BASE, ME, 1)), 0) == []


def test_repeat_stop_keeps_previous_mode() -> None:
    rover = Rover(NET, ME)
    rover.on_lora(rx(Stop(NET, BASE, ME, 1, 0)), 0)
    assert (
        rover.on_lora(rx(Stop(NET, BASE, ME, 2, 0)), 0) == []
    )  # new seq, still STOPPED
    rover.on_lora(rx(Resume(NET, BASE, ME, 3)), 0)
    assert rover.mission.mode is Mode.IDLE


def test_text_is_shown_with_signal() -> None:
    actions = Rover(NET, ME).on_lora(rx(Text(NET, BASE, ME, 1, b"hi"), -55, 6), 0)
    assert actions == [ShowText(BASE, b"hi", -55, 1.5)]


def test_filtered_packet_gives_no_actions() -> None:
    assert Rover(NET, ME).on_lora(rx(Stop(NET + 1, BASE, ME, 1, 0)), 0) == []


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


T0 = 10_000  # any start time; the tests only use offsets from it


def mode_of(rover: Rover) -> Mode:
    """Read the mode fresh (mypy narrows an attribute after an `is` assert)."""
    return rover.mission.mode


def teleop(seq: int, speed: int = 30, turn: int = -15) -> LoraRx:
    return rx(Teleop(NET, BASE, ME, seq, speed, turn))


def drives(actions: list[Action]) -> list[SendDrive]:
    return [a for a in actions if isinstance(a, SendDrive)]


def test_teleop_enters_teleop_once() -> None:
    rover = Rover(NET, ME)
    assert rover.on_lora(teleop(1), T0) == [ModeChanged(Mode.IDLE, Mode.TELEOP)]
    assert rover.on_lora(teleop(2), T0 + 1) == []
    assert rover.mission.mode is Mode.TELEOP


def test_teleop_ignored_while_stopped() -> None:
    rover = Rover(NET, ME)
    rover.on_lora(rx(Stop(NET, BASE, ME, 1, 0)), T0)
    assert rover.on_lora(teleop(2), T0) == []
    assert rover.mission.mode is Mode.STOPPED
    assert drives(rover.tick(T0)) == []


def test_drive_on_first_tick_then_every_period_in_drive_units() -> None:
    rover = Rover(NET, ME)
    rover.on_lora(teleop(1, speed=30, turn=-15), T0)
    assert drives(rover.tick(T0)) == [SendDrive(30, -1500)]
    assert drives(rover.tick(T0 + DRIVE_PERIOD_MS - 1)) == []
    assert drives(rover.tick(T0 + DRIVE_PERIOD_MS)) == [SendDrive(30, -1500)]


def test_newer_teleop_changes_the_drive() -> None:
    rover = Rover(NET, ME)
    rover.on_lora(teleop(1, speed=30, turn=0), T0)
    rover.tick(T0)
    rover.on_lora(teleop(2, speed=-20, turn=10), T0 + 1)
    assert drives(rover.tick(T0 + DRIVE_PERIOD_MS)) == [SendDrive(-20, 1000)]


def test_deadman_returns_to_idle_with_one_zero_drive() -> None:
    rover = Rover(NET, ME)
    rover.on_lora(teleop(1), T0)
    rover.tick(T0)
    assert rover.tick(T0 + TELEOP_DEADMAN_MS - 1) != []  # still driving
    assert mode_of(rover) is Mode.TELEOP
    actions = rover.tick(T0 + TELEOP_DEADMAN_MS)
    assert ModeChanged(Mode.TELEOP, Mode.IDLE) in actions
    assert drives(actions) == [STOP_DRIVE]
    assert mode_of(rover) is Mode.IDLE
    assert drives(rover.tick(T0 + TELEOP_DEADMAN_MS + DRIVE_PERIOD_MS)) == []


def test_each_teleop_restarts_the_deadman() -> None:
    rover = Rover(NET, ME)
    rover.on_lora(teleop(1), T0)
    later = T0 + TELEOP_DEADMAN_MS - 1
    rover.on_lora(teleop(2), later)
    rover.tick(T0 + TELEOP_DEADMAN_MS)
    assert mode_of(rover) is Mode.TELEOP
    rover.tick(later + TELEOP_DEADMAN_MS)
    assert mode_of(rover) is Mode.IDLE


def test_stop_in_teleop_zeroes_drive_and_resumes_to_idle() -> None:
    rover = Rover(NET, ME)
    rover.on_lora(teleop(1), T0)
    assert rover.on_lora(rx(Stop(NET, BASE, ME, 2, 0)), T0 + 1) == [
        ModeChanged(Mode.TELEOP, Mode.STOPPED),
        STOP_DRIVE,
    ]
    assert drives(rover.tick(T0 + 2)) == []
    rover.on_lora(rx(Resume(NET, BASE, ME, 3)), T0 + 3)
    assert rover.mission.mode is Mode.IDLE


def test_no_drive_when_idle() -> None:
    assert drives(Rover(NET, ME).tick(T0)) == []


APP_TICK_MS = (
    20  # fixture: how often aapi-rover ticks; not a multiple of DRIVE_PERIOD_MS
)


def test_drive_rate_is_exact_with_coarse_ticks() -> None:
    rover = Rover(NET, ME)
    rover.on_lora(teleop(1), T0)
    periods = 8  # well inside the deadman
    sent = sum(
        len(drives(rover.tick(t)))
        for t in range(T0, T0 + periods * DRIVE_PERIOD_MS + 1, APP_TICK_MS)
    )
    assert sent == periods + 1


def test_drive_after_a_stall_restarts_instead_of_bursting() -> None:
    rover = Rover(NET, ME)
    rover.on_lora(teleop(1), T0)
    rover.tick(T0)
    late = T0 + 5 * DRIVE_PERIOD_MS
    rover.on_lora(teleop(2), late)  # keep the deadman away
    assert len(drives(rover.tick(late))) == 1
    assert drives(rover.tick(late + 1)) == []
    assert drives(rover.tick(late + DRIVE_PERIOD_MS - 1)) == []
    assert len(drives(rover.tick(late + DRIVE_PERIOD_MS))) == 1
