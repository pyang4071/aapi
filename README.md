# AAPI — Autonomous Agricultural Probing Interface

Rover + base station over LoRa, with a multi-rover simulator:

## Environment setup 

### Laptop setup

```sh
uv sync --all-extras                 # Python 3.13 + everything
uv run pytest                        # protocol, core, smoke tests
```

### Raspberry Pi setup (64-bit Raspberry Pi OS Lite)

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
sudo apt install python3-picamera2               # rover only; not on PyPI
```

## Communication Tests 

### Blink LED
To complile and upload:
```
uv run --group firmware pio run -d firmware -e blink -t upload
```

To monitor:
```
uv run --group firmware pio device monitor -b 115200
```

### Chat demo (two Pi + ESP32 pairs, over LoRa)
Flash the gateway firmware to ESP32 (from its Pi):
```
uv run --group firmware pio run -d firmware -e gateway -t upload
```

Flash the rover firmware to ESP32:
```
uv run --group firmware pio run -d firmware -e rover -t upload
```

Then on each Pi (the rover side with `--id 1`):
```
uv run aapi-chat --port /dev/ttyUSB0
uv run aapi-chat --port /dev/ttyUSB0 --id 1
```
Type a line and it appears on the other Pi. Close any `pio device monitor` first: only one program can hold the port.

Commands:
- `/stop [rover]`: STOP packet (default: every rover). The rover ESP32 stops and latches (LED on).
- `/resume [rover]`: RESUME packet. The rover ESP32 only forwards it; the LED stays on.
- `/clear`: tells *this* ESP32 to release its latch (LED off). Never sent over the air; type it on the rover side.
- `/drive <speed> <turn> [rover]`: TELEOP packet, speed in cm/s and turn rate in deg/s (+ = left), both -128..127 (default: every rover). It is resent 4 times a second until `/drive` on its own (sends one zero command, then stops) or `/stop`. A rover running `aapi-rover` drives on it (a rover running the chat only prints it).
- `/wasd [rover]`: keyboard driving. Each tap changes the command by one step: `w`/`s` speed up/down, `a`/`d` turn left/right, space sets both to zero (the rover holds still), `q` goes back to the chat (sends one zero command, then stops). The current speed and turn show on one line.

The chat also sends a heartbeat 10 times a second. On the rover it stands in for the Pi software: quit it and the rover ESP32 reports the Pi as lost (LED slow-blinks) until a chat starts again.

### Run the rover

On the rover Pi, instead of the chat (ids come from `config/rover1.toml`; `--port` overrides its serial port):
```
uv run aapi-rover --port /dev/ttyUSB0
```
It prints text from the base and mode changes (`IDLE -> STOPPED`). A `/resume` from the base releases the rover's stop by itself, and it sends the heartbeat, so stopping it makes the rover ESP32 report the Pi as lost. It also tells the ESP32 which network and rover it is (every second), so `/stop 2` only stops rover 2 and another network's packets are ignored; with only the chat running, the ESP32 doesn't know its id and any STOP stops it.

A `/drive` or `/wasd` from the base puts it in TELEOP (`IDLE -> TELEOP`) and it sends the drive command to its ESP32 20 times a second. If no command comes for 1 s (`/drive` on its own, `q` in `/wasd`, the base chat quit, or out of range) it goes back to IDLE and sends a zero command. A `/stop` while driving gives `TELEOP -> STOPPED`, and `/resume` returns to IDLE, not to driving. The ESP32 drives the L298N (left = channel A, right = channel B) once its watchdog is armed, capped at the max speed, and brakes on a STOP, PI_LOST, or when DRIVE frames stop coming (`DRIVE_TIMEOUT_MS`).

## Codebase stuff

### Generate framing and id in cpp

Uses the same framing and id on both the firmware and rpi so we generate the cpp version via the python version. Generates to 
`./firmware/lib/aapi-proto/`. To generate, run
```
uv run python tools/gen_ids.py
```

### Tests 

To run the python tests 
```
uv run pytest
```

To run the the firnware tests 
```
uv run --group firmware pio test -d firmware -e native
```

