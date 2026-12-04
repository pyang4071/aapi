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

The chat also sends a heartbeat 10 times a second. On the rover it stands in for the Pi software: quit it and the rover ESP32 reports the Pi as lost (LED slow-blinks) until a chat starts again.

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

