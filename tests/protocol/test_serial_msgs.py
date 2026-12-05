import pytest
from hypothesis import given
from hypothesis import strategies as st

from aapi.protocol.errors import DecodeError, EncodeError
from aapi.protocol.framing import LORA_RX_HEADER_LEN, MAX_LORA_PACKET
from aapi.protocol.serial_msgs import Config, Drive, LoraRx


@given(
    rssi=st.integers(-0x8000, 0x7FFF),
    snr=st.integers(-0x80, 0x7F),
    packet=st.binary(max_size=MAX_LORA_PACKET),
)
def test_lora_rx_round_trip(rssi: int, snr: int, packet: bytes) -> None:
    msg = LoraRx(rssi, snr, packet)
    encoded = msg.encode()
    assert len(encoded) == LORA_RX_HEADER_LEN + len(packet)
    assert LoraRx.decode(encoded) == msg


@pytest.mark.parametrize(
    "msg",
    [
        LoraRx(0x8000, 0, b""),
        LoraRx(-0x8001, 0, b""),
        LoraRx(0, 0x80, b""),
        LoraRx(0, -0x81, b""),
        LoraRx(0, 0, bytes(MAX_LORA_PACKET + 1)),
    ],
)
def test_lora_rx_encode_rejects_out_of_range(msg: LoraRx) -> None:
    with pytest.raises(EncodeError):
        msg.encode()


@pytest.mark.parametrize(
    "payload",
    [bytes(LORA_RX_HEADER_LEN - 1), bytes(LORA_RX_HEADER_LEN + MAX_LORA_PACKET + 1)],
)
def test_lora_rx_decode_rejects_bad_length(payload: bytes) -> None:
    with pytest.raises(DecodeError):
        LoraRx.decode(payload)


@given(net=st.integers(0, 0xFF), rover=st.integers(0, 0xFF))
def test_config_round_trip(net: int, rover: int) -> None:
    assert Config.decode(Config(net, rover).encode()) == Config(net, rover)


def test_config_byte_order() -> None:
    assert Config(0x12, 0x07).encode() == bytes([0x12, 0x07])


@pytest.mark.parametrize("payload", [b"\x01", b"\x01\x02\x03"])
def test_config_rejects_wrong_length(payload: bytes) -> None:
    with pytest.raises(DecodeError):
        Config.decode(payload)


@pytest.mark.parametrize("cfg", [Config(0x100, 1), Config(1, -1)])
def test_config_rejects_out_of_range(cfg: Config) -> None:
    with pytest.raises(EncodeError):
        cfg.encode()


i16 = st.integers(-0x8000, 0x7FFF)


@given(i16, i16)
def test_drive_round_trip(speed: int, turn: int) -> None:
    assert Drive.decode(Drive(speed, turn).encode()) == Drive(speed, turn)


def test_drive_byte_order() -> None:
    # little-endian i16 speed, then turn; checked independently of decode
    assert Drive(-2, 0x0102).encode() == bytes([0xFE, 0xFF, 0x02, 0x01])


@pytest.mark.parametrize("payload", [b"", bytes(Drive.LEN - 1), bytes(Drive.LEN + 1)])
def test_drive_rejects_wrong_length(payload: bytes) -> None:
    with pytest.raises(DecodeError):
        Drive.decode(payload)


@pytest.mark.parametrize("msg", [Drive(0x8000, 0), Drive(0, -0x8001)])
def test_drive_rejects_out_of_range(msg: Drive) -> None:
    with pytest.raises(EncodeError):
        msg.encode()
