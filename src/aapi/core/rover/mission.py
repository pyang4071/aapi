"""Rover modes (§2). For now only IDLE and STOPPED; the rest of §2 grows here."""

from enum import Enum, auto


class Mode(Enum):
    IDLE = auto()
    STOPPED = auto()


class Mission:
    """Current mode. Methods return True if the mode changed, so callers can act on it."""

    def __init__(self) -> None:
        self.mode = Mode.IDLE  # BOOT -> IDLE: there's no charge detection yet
        self._previous = Mode.IDLE  # where RESUME returns to

    def stop(self) -> bool:
        """Remote STOP: enter STOPPED from any mode.

        Remember the previous mode only when not already STOPPED, so a repeat STOP doesn't
        make RESUME "return" to STOPPED. Already STOPPED -> False.
        """
        if self.mode is Mode.STOPPED:
            return False
        self._previous = self.mode
        self.mode = Mode.STOPPED
        return True

    def resume(self) -> bool:
        """RESUME: STOPPED -> the previous mode. In any other mode it's ignored -> False."""
        if self.mode is not Mode.STOPPED:
            return False
        self.mode = self._previous
        return True
