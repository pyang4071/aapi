import pytest

from aapi.apps.chat import (
    I8_MAX,
    I8_MIN,
    SPEED_STEP_CM_S,
    TURN_STEP_DEG_S,
    DriveCommand,
    SeqCounter,
    build_frame,
    parse_drive,
    wasd_step,
)
from aapi.protocol.framing import FrameDecoder
from aapi.protocol.ids import Address, SerialType
from aapi.protocol.messages import Packet, Resume, Stop, Text, decode_packet

NET, SRC, SEQ = 0x11, 7, 42


def frame_of(line: str) -> tuple[int, bytes]:
    frames = FrameDecoder().feed(build_frame(line, net_id=NET, src=SRC, seq=SEQ))
    assert len(frames) == 1
    return frames[0]


def packet_of(line: str) -> Packet:
    msg_type, payload = frame_of(line)
    assert msg_type == SerialType.LORA_TX
    return decode_packet(payload)


def test_plain_line_is_text_packet() -> None:
    assert packet_of("hi") == Text(NET, SRC, Address.BROADCAST, SEQ, b"hi")


def test_stop_defaults_to_broadcast_and_takes_rover() -> None:
    assert packet_of("/stop") == Stop(NET, SRC, Address.BROADCAST, SEQ, 0)
    assert packet_of("/stop 3") == Stop(NET, SRC, 3, SEQ, 0)


def test_resume() -> None:
    assert packet_of("/resume 3") == Resume(NET, SRC, 3, SEQ)


def test_clear_is_local_serial_frame() -> None:
    assert frame_of("/clear") == (SerialType.STOP_CLEAR, b"")


@pytest.mark.parametrize("line", ["/bogus", "/stop x", "/stop 256", "/clear 1"])
def test_bad_command_raises(line: str) -> None:
    with pytest.raises(ValueError):
        build_frame(line, net_id=NET, src=SRC, seq=SEQ)


def test_parse_drive() -> None:
    assert parse_drive(["30", "-10"]) == (30, -10, Address.BROADCAST)
    assert parse_drive(["-5", "20", "3"]) == (-5, 20, 3)
    assert parse_drive([]) is None


@pytest.mark.parametrize(
    "args", [["30"], ["x", "0"], ["30", "1.5"], ["1", "2", "3", "4"]]
)
def test_parse_drive_rejects(args: list[str]) -> None:
    with pytest.raises(ValueError):
        parse_drive(args)


def test_drive_command_resends_then_owes_one_zero() -> None:
    drive = DriveCommand()
    assert drive.take() is None
    drive.set((30, -10, 3))
    assert drive.take() == drive.take() == (30, -10, 3)
    drive.set(None)
    assert drive.take() == (0, 0, 3)
    assert drive.take() is None
    drive.set(None)  # already stopped: nothing more owed
    assert drive.take() is None


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        ("w", (5 + SPEED_STEP_CM_S, -3)),
        ("W", (5 + SPEED_STEP_CM_S, -3)),
        ("s", (5 - SPEED_STEP_CM_S, -3)),
        ("a", (5, -3 + TURN_STEP_DEG_S)),
        ("d", (5, -3 - TURN_STEP_DEG_S)),
        (" ", (0, 0)),
        ("x", (5, -3)),
        ("q", None),
        ("Q", None),
    ],
)
def test_wasd_step(key: str, expected: tuple[int, int] | None) -> None:
    assert wasd_step(key, 5, -3) == expected


def test_wasd_step_clamps_to_i8() -> None:
    assert wasd_step("w", I8_MAX, 0) == (I8_MAX, 0)
    assert wasd_step("s", I8_MIN, 0) == (I8_MIN, 0)
    assert wasd_step("a", 0, I8_MAX) == (0, I8_MAX)
    assert wasd_step("d", 0, I8_MIN) == (0, I8_MIN)


def test_seq_counter_counts_and_wraps() -> None:
    seq = SeqCounter()
    values = [seq.next() for _ in range(0x100 + 2)]
    assert values[:3] == [0, 1, 2]
    assert values[0xFF:] == [0xFF, 0, 1]
