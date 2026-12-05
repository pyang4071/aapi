"""Rover Pi app: serial port <-> rover core (core/rover). Replaces aapi-chat on the rover.

Run: `uv run aapi-rover --port /dev/ttyUSB0` (ids come from --config, default rover1.toml).
One thread: read serial (short timeout) -> core.on_lora; core.tick(now); carry out actions.
"""

import argparse
import time
import tomllib
from pathlib import Path
from typing import Any

import serial

from aapi.core.rover.rover import (
    Action,
    ClearStopLatch,
    ModeChanged,
    Rover,
    SendConfig,
    SendDrive,
    SendHeartbeat,
    ShowText,
)
from aapi.protocol import ids
from aapi.protocol.errors import DecodeError
from aapi.protocol.framing import FrameDecoder, encode_frame
from aapi.protocol.serial_msgs import Config, Drive, LoraRx

BAUD = 460800  # must match the rover firmware
TICK_S = 0.02  # serial read timeout: bounds heartbeat lateness (period 100 ms, ESP limit 300)
DEFAULT_CONFIG = Path("config/rover1.toml")


def _read_config(path: Path) -> dict[str, Any]:
    with path.open("rb") as f:
        return tomllib.load(f)


def load_ids(path: Path) -> tuple[int, int]:
    """(net_id, rover_id) from a rover TOML config (top-level keys)."""
    cfg = _read_config(path)
    return int(cfg["net_id"]), int(cfg["rover_id"])


def frame_for(action: Action) -> bytes | None:
    """The serial frame to write for an action, or None if it isn't sent to the ESP32.

    ClearStopLatch -> encode_frame(SerialType.STOP_CLEAR); SendHeartbeat ->
    encode_frame(SerialType.HEARTBEAT); SendConfig -> CONFIG frame with Config(...).encode();
    SendDrive -> DRIVE frame with Drive(...).encode(); ShowText / ModeChanged -> None (printed).
    """
    match action:
        case ClearStopLatch():
            return encode_frame(ids.SerialType.STOP_CLEAR)
        case SendHeartbeat():
            return encode_frame(ids.SerialType.HEARTBEAT)
        case SendConfig(net_id=net_id, rover_id=rover_id):
            return encode_frame(
                ids.SerialType.CONFIG, Config(net_id, rover_id).encode()
            )
        case SendDrive(speed_cm_s=speed, turn_cdeg_s=turn):
            return encode_frame(ids.SerialType.DRIVE, Drive(speed, turn).encode())
        case _:
            return None


def show(action: Action) -> None:
    """Print the actions a person should see."""
    if isinstance(action, ShowText):
        text = action.text.decode(errors="replace")
        print(
            f"from {action.src}: {text}  "
            f"(RSSI {action.rssi_dbm} dBm, SNR {action.snr_db:.2f} dB)"
        )
    elif isinstance(action, ModeChanged):
        print(f"{action.old.name} -> {action.new.name}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument(
        "--port", help="serial device of the ESP32 (overrides the config)"
    )
    args = parser.parse_args()

    net_id, rover_id = load_ids(args.config)
    port_name = args.port or _read_config(args.config)["serial"]["port"]
    try:
        port = serial.Serial(port_name, BAUD, timeout=TICK_S)
    except serial.SerialException as e:
        raise SystemExit(f"can't open {port_name}: {e}") from None

    rover = Rover(net_id, rover_id)
    decoder = FrameDecoder()
    print(f"Rover {rover_id} (net 0x{net_id:02X}) on {port_name}. Ctrl+C to quit")
    try:
        while True:
            actions: list[Action] = []
            now_ms = int(time.monotonic() * 1000)
            for msg_type, payload in decoder.feed(port.read(256)):
                if msg_type != ids.SerialType.LORA_RX:
                    continue
                try:
                    rx = LoraRx.decode(payload)
                except DecodeError:
                    continue
                actions += rover.on_lora(rx, now_ms)
            actions += rover.tick(now_ms)
            for action in actions:
                frame = frame_for(action)
                if frame is not None:
                    port.write(frame)
                show(action)
    except KeyboardInterrupt:
        print()
    finally:
        port.close()


if __name__ == "__main__":
    main()
