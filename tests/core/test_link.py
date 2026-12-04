from aapi.core.rover.link import Link
from aapi.protocol.ids import Address
from aapi.protocol.messages import Stop, Text

NET, ME, OTHER, BASE = 0xA7, 3, 4, Address.BASE


def stop(dst: int = ME, seq: int = 1, src: int = BASE, net: int = NET) -> bytes:
    return Stop(net, src, dst, seq, 0).encode()


def test_accepts_packets_for_me_and_broadcast_only() -> None:
    link = Link(NET, ME)
    assert link.accept(stop(dst=ME, seq=1)) == Stop(NET, BASE, ME, 1, 0)
    assert link.accept(stop(dst=Address.BROADCAST, seq=2)) is not None
    assert link.accept(stop(dst=OTHER, seq=3)) is None


def test_rejects_other_network() -> None:
    assert Link(NET, ME).accept(stop(net=NET + 1)) is None


def test_exact_repeat_from_same_sender_is_dropped() -> None:
    link = Link(NET, ME)
    assert link.accept(stop(seq=5)) is not None
    assert link.accept(stop(seq=5)) is None  # STOP is sent 3 times with one seq
    assert link.accept(stop(seq=5, src=9)) is not None  # other sender, own seq memory
    assert link.accept(stop(seq=6)) is not None


def test_undecodable_is_counted_and_dropped() -> None:
    link = Link(NET, ME)
    assert link.accept(b"\x01\x02") is None
    assert link.undecodable == 1


def test_rejected_packet_does_not_touch_duplicate_memory() -> None:
    link = Link(NET, ME)
    assert link.accept(stop(dst=OTHER, seq=7)) is None
    assert link.accept(stop(dst=ME, seq=7)) is not None


def test_text_passes_through() -> None:
    pkt = Text(NET, BASE, ME, 1, b"hi")
    assert Link(NET, ME).accept(pkt.encode()) == pkt
