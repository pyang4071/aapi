from pathlib import Path

from aapi.apps.rover_main import frame_for, load_ids
from aapi.core.rover.mission import Mode
from aapi.core.rover.rover import (
    ClearStopLatch,
    ModeChanged,
    SendConfig,
    SendDrive,
    SendHeartbeat,
    ShowText,
)
from aapi.protocol.framing import FrameDecoder
from aapi.protocol.ids import SerialType
from aapi.protocol.serial_msgs import Config, Drive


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


def test_config_action_becomes_config_frame() -> None:
    msg_type, payload = decode_one(frame_for(SendConfig(0x12, 7)))
    assert msg_type == SerialType.CONFIG
    # Config's wire order, checked independently of Config.encode
    assert payload == bytes([0x12, 7])
    assert Config.decode(payload) == Config(0x12, 7)


def test_drive_action_becomes_drive_frame() -> None:
    msg_type, payload = decode_one(frame_for(SendDrive(30, -1500)))
    assert msg_type == SerialType.DRIVE
    assert Drive.decode(payload) == Drive(30, -1500)
