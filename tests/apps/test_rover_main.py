from pathlib import Path

from aapi.apps.rover_main import frame_for, load_ids
from aapi.core.rover.mission import Mode
from aapi.core.rover.rover import ClearStopLatch, ModeChanged, SendHeartbeat, ShowText
from aapi.protocol.framing import FrameDecoder
from aapi.protocol.ids import SerialType


def decode_one(frame: bytes | None) -> tuple[int, bytes]:
    assert frame is not None
    frames = FrameDecoder().feed(frame)
    assert len(frames) == 1
    return frames[0]


def test_latch_and_heartbeat_actions_become_empty_frames() -> None:
    assert decode_one(frame_for(ClearStopLatch())) == (SerialType.STOP_CLEAR, b"")
    assert decode_one(frame_for(SendHeartbeat())) == (SerialType.HEARTBEAT, b"")


def test_display_actions_send_nothing() -> None:
    assert frame_for(ShowText(0, b"hi", -40, 2.0)) is None
    assert frame_for(ModeChanged(Mode.IDLE, Mode.STOPPED)) is None


def test_load_ids(tmp_path: Path) -> None:
    cfg = tmp_path / "rover.toml"
    cfg.write_text('net_id = 0x12\nrover_id = 7\n\n[serial]\nport = "/dev/x"\n')
    assert load_ids(cfg) == (0x12, 7)
