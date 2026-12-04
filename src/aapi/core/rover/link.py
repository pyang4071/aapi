"""Rover side of the LoRa link: which received packets the rover acts on (§4.4)."""

from aapi.protocol.errors import DecodeError
from aapi.protocol.ids import Address
from aapi.protocol.messages import Packet, decode_packet


class Link:
    """Filters raw LoRa packets for one rover.

    Order: decode -> net_id -> dst -> duplicate. A packet that fails an earlier check never
    touches the duplicate memory.
    """

    def __init__(self, net_id: int, rover_id: int) -> None:
        self.net_id = net_id
        self.rover_id = rover_id
        self.undecodable = 0  # packets decode_packet rejected
        # src -> seq of the last packet accepted from that src
        self._last_seq: dict[int, int] = {}

    def accept(self, packet: bytes) -> Packet | None:
        """The decoded packet if this rover should act on it, else None.

        - decode_packet raises DecodeError -> count it in `undecodable`, None
        - net_id isn't ours -> None
        - dst isn't rover_id or Address.BROADCAST -> None
        - same seq as the last packet accepted from that src (a repeat, e.g. STOP x3) -> None
        - otherwise remember seq for src and return the packet
        """
        try:
            pkt = decode_packet(packet)
        except DecodeError:
            self.undecodable += 1
            return None
        if pkt.net_id != self.net_id:
            return None
        if pkt.dst not in (self.rover_id, Address.BROADCAST):
            return None
        if self._last_seq.get(pkt.src) == pkt.seq:
            return None
        self._last_seq[pkt.src] = pkt.seq
        return pkt
