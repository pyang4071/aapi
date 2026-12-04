"""Chat demo: type a line, it goes Pi -> ESP32 -> LoRa -> ESP32 -> Pi and is printed there.

Run on the base Pi: `uv run aapi-chat --port /dev/ttyUSB0`, and on the rover Pi with `--id 1`.
Each line is sent as a Text packet (§4) inside a LORA_TX frame (§5). Commands:
  /stop [rover]    STOP packet (default: every rover); the rover ESP32 latches it
  /resume [rover]  RESUME packet; the rover ESP32 only forwards it to its Pi
  /clear           STOP_CLEAR frame to this ESP32 only (releases the latch; not sent over the air)
It also sends HEARTBEAT every HEARTBEAT_PERIOD_MS: to the rover ESP32 this program is the Pi,
and without heartbeats its watchdog reports PI_LOST (§5 rule 1). The gateway ignores them.
"""

import argparse
import readline
import threading

import serial

from aapi.protocol import ids
from aapi.protocol.errors import DecodeError, EncodeError
from aapi.protocol.framing import FrameDecoder, encode_frame
from aapi.protocol.messages import Resume, Stop, Text, decode_packet
from aapi.protocol.serial_msgs import LoraRx

BAUD = 460800  # must match the gateway firmware
DEFAULT_NET_ID = 0xA7  # config/*.toml


def _dst(args: list[str]) -> int:
    if not args:
        return ids.Address.BROADCAST
    if len(args) > 1 or not args[0].isdigit() or int(args[0]) > 0xFF:
        raise ValueError(f"expected one rover number 0-255, got {' '.join(args)!r}")
    return int(args[0])


def build_frame(line: str, *, net_id: int, src: int, seq: int) -> bytes:
    """Turn one typed line into the bytes to write to the port. ValueError on a bad command."""
    if not line.startswith("/"):
        pkt = Text(net_id, src, ids.Address.BROADCAST, seq, line.encode())
        return encode_frame(ids.SerialType.LORA_TX, pkt.encode())
    cmd, *args = line.split()
    if cmd == "/clear" and not args:
        return encode_frame(ids.SerialType.STOP_CLEAR)
    if cmd == "/stop":
        pkt_stop = Stop(net_id, src, _dst(args), seq, reason=0)
        return encode_frame(ids.SerialType.LORA_TX, pkt_stop.encode())
    if cmd == "/resume":
        pkt_resume = Resume(net_id, src, _dst(args), seq)
        return encode_frame(ids.SerialType.LORA_TX, pkt_resume.encode())
    raise ValueError(f"unknown command {line!r} (try /stop, /resume, /clear)")


def show(line: str) -> None:
    """Print a line from the reader thread"""
    typed = readline.get_line_buffer()
    print(f"\r\033[K Recieved: {line}\n> {typed}", end="", flush=True)


def describe(rx: LoraRx) -> str:
    """One display line for a received LoRa packet."""
    signal = f"(RSSI {rx.rssi_dbm} dBm, SNR {rx.snr_db:.2f} dB)"
    try:
        pkt = decode_packet(rx.packet)
    except DecodeError:
        return f"[undecodable packet, {len(rx.packet)} bytes] {signal}"
    if isinstance(pkt, Text):
        return f"{pkt.text.decode(errors='replace')}  {signal}"
    return f"[{pkt.TYPE.name} from {pkt.src} to {pkt.dst}] {signal}"


def heartbeat_loop(
    port: serial.Serial, write_lock: threading.Lock, stop: threading.Event
) -> None:
    """Runs in a background thread: one HEARTBEAT frame per period until told to stop."""
    frame = encode_frame(ids.SerialType.HEARTBEAT)
    while not stop.wait(ids.HEARTBEAT_PERIOD_MS / 1000):
        with write_lock:
            port.write(frame)


def receive_loop(port: serial.Serial, stop: threading.Event) -> None:
    """Runs in a background thread: read bytes until told to stop, print every message."""
    decoder = FrameDecoder()
    bad_seen = 0
    while not stop.is_set():
        chunk = port.read(256)  # waits at most the port timeout; b"" if nothing came
        for msg_type, payload in decoder.feed(chunk):
            if msg_type != ids.SerialType.LORA_RX:
                continue
            try:
                rx = LoraRx.decode(payload)
            except DecodeError:
                continue
            show(describe(rx))
        if decoder.bad_frames != bad_seen:
            bad_seen = decoder.bad_frames
            show(f"[dropped a corrupted frame, {bad_seen} so far]")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--port", default="/dev/ttyUSB0", help="serial device of the ESP32"
    )
    parser.add_argument(
        "--id", type=int, default=ids.Address.BASE, help="this node's address (src)"
    )
    parser.add_argument(
        "--net-id", type=lambda s: int(s, 0), default=DEFAULT_NET_ID, help="network id"
    )
    args = parser.parse_args()

    try:
        port = serial.Serial(args.port, BAUD, timeout=0.1)
    except serial.SerialException as e:
        raise SystemExit(f"can't open {args.port}: {e}") from None

    stop = threading.Event()
    # two threads write: one frame must not be split by the other's
    write_lock = threading.Lock()
    threads = [
        threading.Thread(target=receive_loop, args=(port, stop), daemon=True),
        threading.Thread(
            target=heartbeat_loop, args=(port, write_lock, stop), daemon=True
        ),
    ]
    for t in threads:
        t.start()
    print(f"Connected to {args.port} as node {args.id}. Send messages here")

    seq = 0
    try:
        while True:
            line = input("> ")
            if not line:
                continue
            try:
                frame = build_frame(line, net_id=args.net_id, src=args.id, seq=seq)
            except (ValueError, EncodeError) as e:
                print(e)
                continue
            with write_lock:
                port.write(frame)
            seq = (seq + 1) & 0xFF
    except (KeyboardInterrupt, EOFError):  # Ctrl+C or Ctrl+D
        print()
    finally:
        stop.set()
        for t in threads:
            t.join(timeout=1)  # each returns within one read timeout / heartbeat period
        port.close()


if __name__ == "__main__":
    main()
