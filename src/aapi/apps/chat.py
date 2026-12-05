"""Chat demo: type a line, it goes Pi -> ESP32 -> LoRa -> ESP32 -> Pi and is printed there.

Run on the base Pi: `uv run aapi-chat --port /dev/ttyUSB0`, and on the rover Pi with `--id 1`.
Each line is sent as a Text packet (§4) inside a LORA_TX frame (§5). Commands:
  /stop [rover]    STOP packet (default: every rover); the rover ESP32 latches it
  /resume [rover]  RESUME packet; the rover ESP32 only forwards it to its Pi
  /clear           STOP_CLEAR frame to this ESP32 only (releases the latch; not sent over the air)
  /drive <speed> <turn> [rover]
                   TELEOP packet (cm/s, deg/s; default: every rover), resent every
                   TELEOP_PERIOD_MS until /drive on its own (one zero packet, then quiet) or /stop
  /wasd [rover]    keyboard drive: w/s speed, a/d turn (one step per tap), space zero, q leave
It also sends HEARTBEAT every HEARTBEAT_PERIOD_MS: to the rover ESP32 this program is the Pi,
and without heartbeats its watchdog reports PI_LOST (§5 rule 1). The gateway ignores them.
"""

import argparse
import readline
import sys
import termios
import threading
import tty

import serial

from aapi.protocol import ids
from aapi.protocol.errors import DecodeError, EncodeError
from aapi.protocol.framing import FrameDecoder, encode_frame
from aapi.protocol.messages import Resume, Stop, Teleop, Text, decode_packet
from aapi.protocol.serial_msgs import LoraRx

BAUD = 460800  # must match the gateway firmware
DEFAULT_NET_ID = 0xA7  # config/*.toml

# /wasd: change per key tap. Placeholders, untuned.
SPEED_STEP_CM_S = 10
TURN_STEP_DEG_S = 15
I8_MIN, I8_MAX = -128, 127  # TELEOP field range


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
    raise ValueError(
        f"unknown command {line!r} (try /stop, /resume, /clear, /drive, /wasd)"
    )


def parse_drive(args: list[str]) -> tuple[int, int, int] | None:
    """`/drive` arguments -> (speed cm/s, turn deg/s, dst), or None for a bare `/drive`.

    ValueError unless it's two signed integers and an optional rover number. The i8 range is
    checked later, when Teleop encodes.
    """
    if not args:
        return None
    if len(args) not in (2, 3):
        raise ValueError(
            f"expected /drive <speed> <turn> [rover], got {' '.join(args)!r}"
        )
    return int(args[0]), int(args[1]), _dst(args[2:])


class SeqCounter:
    """The LoRa seq for every packet this chat sends, shared by the input and teleop threads.

    The rover drops a packet whose seq repeats the last one from the same src (that's how STOP
    repeats are caught), so two counters could make it drop a STOP or RESUME.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._seq = 0

    def next(self) -> int:
        """The next seq, 0-255, wrapping."""
        with self._lock:
            seq = self._seq
            self._seq = (seq + 1) & 0xFF
            return seq


class DriveCommand:
    """The /drive command the teleop thread keeps resending; shared by two threads."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cmd: tuple[int, int, int] | None = None
        self._halt_dst: int | None = None  # rover owed one zero packet after a stop

    def set(self, cmd: tuple[int, int, int] | None) -> None:
        """A new command, or None to stop resending (the rover still gets one zero packet)."""
        with self._lock:
            if cmd is None and self._cmd is not None:
                self._halt_dst = self._cmd[2]
            self._cmd = cmd

    def take(self) -> tuple[int, int, int] | None:
        """What to send this period: the current command, a pending zero, or nothing."""
        with self._lock:
            if self._cmd is not None:
                return self._cmd
            if self._halt_dst is not None:
                dst, self._halt_dst = self._halt_dst, None
                return (0, 0, dst)
            return None


def wasd_step(key: str, speed: int, turn: int) -> tuple[int, int] | None:
    """One /wasd key -> the next (speed cm/s, turn deg/s), or None to leave (q).

    Tap-to-adjust: a terminal reports presses, never releases. + turn = left (§4.2).
    """
    key = key.lower()
    if key == "q":
        return None
    if key == " ":
        return 0, 0
    d_speed, d_turn = {
        "w": (SPEED_STEP_CM_S, 0),
        "s": (-SPEED_STEP_CM_S, 0),
        "a": (0, TURN_STEP_DEG_S),
        "d": (0, -TURN_STEP_DEG_S),
    }.get(key, (0, 0))

    def clamp(v: int) -> int:
        return max(I8_MIN, min(I8_MAX, v))

    return clamp(speed + d_speed), clamp(turn + d_turn)


def wasd_mode(drive: DriveCommand, dst: int) -> None:
    """Drive with single key taps until q. Always ends with drive stopped and the terminal restored."""
    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)
    speed, turn = 0, 0
    print("WASD: w/s speed, a/d turn, space zero, q leave")
    try:
        tty.setcbreak(fd)  # one key at a time, no echo; Ctrl+C still works
        while True:
            step = wasd_step(sys.stdin.read(1), speed, turn)
            if step is None:
                break
            speed, turn = step
            drive.set((speed, turn, dst))
            print(f"\r\033[K speed {speed} cm/s  turn {turn} deg/s", end="", flush=True)
    finally:
        drive.set(None)  # one zero packet, then the resends stop
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)
        print()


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


def teleop_loop(
    port: serial.Serial,
    write_lock: threading.Lock,
    drive: DriveCommand,
    stop: threading.Event,
    *,
    seq: SeqCounter,
    net_id: int,
    src: int,
) -> None:
    """Runs in a background thread: one TELEOP per TELEOP_PERIOD_MS while a /drive is active."""
    while not stop.wait(ids.TELEOP_PERIOD_MS / 1000):
        cmd = drive.take()
        if cmd is None:
            continue
        speed, turn, dst = cmd
        pkt = Teleop(
            net_id, src, dst, seq.next(), speed, turn
        )  # range checked when typed
        with write_lock:
            port.write(encode_frame(ids.SerialType.LORA_TX, pkt.encode()))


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
    drive = DriveCommand()
    seq = SeqCounter()
    threads = [
        threading.Thread(
            target=teleop_loop,
            args=(port, write_lock, drive, stop),
            kwargs={"seq": seq, "net_id": args.net_id, "src": args.id},
            daemon=True,
        ),
        threading.Thread(target=receive_loop, args=(port, stop), daemon=True),
        threading.Thread(
            target=heartbeat_loop, args=(port, write_lock, stop), daemon=True
        ),
    ]
    for t in threads:
        t.start()
    print(f"Connected to {args.port} as node {args.id}. Send messages here")

    try:
        while True:
            line = input("> ")
            if not line.strip():
                continue
            cmd, *cmd_args = line.split()
            if cmd == "/drive":
                try:
                    cmd_drive = parse_drive(cmd_args)
                    # check the i8 range here, where the error can be shown, not in the thread
                    if cmd_drive is not None:
                        speed, turn, dst = cmd_drive
                        Teleop(args.net_id, args.id, dst, 0, speed, turn).encode()
                except (ValueError, EncodeError) as e:
                    print(e)
                    continue
                drive.set(cmd_drive)
                continue
            if cmd == "/wasd":
                try:
                    wasd_dst = _dst(cmd_args)
                except ValueError as e:
                    print(e)
                    continue
                wasd_mode(drive, wasd_dst)
                continue
            if cmd == "/stop":
                drive.set(None)  # stop resending; the STOP below still goes out
            try:
                frame = build_frame(
                    line, net_id=args.net_id, src=args.id, seq=seq.next()
                )
            except (ValueError, EncodeError) as e:
                print(e)
                continue
            with write_lock:
                port.write(frame)
    except (KeyboardInterrupt, EOFError):  # Ctrl+C or Ctrl+D
        print()
    finally:
        stop.set()
        for t in threads:
            t.join(timeout=1)  # each returns within one read timeout / heartbeat period
        port.close()


if __name__ == "__main__":
    main()
