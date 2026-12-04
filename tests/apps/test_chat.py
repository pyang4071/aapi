import pytest

from aapi.apps.chat import build_frame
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
