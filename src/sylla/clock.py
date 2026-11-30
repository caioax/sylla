"""Our own clock for the song position."""
import time


class SongClock:
    """Keeps its own clock for the song. Browsers (Firefox/YouTube) often report
    the position late or stuck, so we count the time ourselves and only
    correct it when the player reports a NEW value that disagrees (seek, lag)."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.anchor_pos = None
        self.anchor_t = 0.0
        self.last_reported = None
        self.playing = False

    def now(self):
        if self.anchor_pos is None:
            return None
        if not self.playing:
            return self.anchor_pos
        return self.anchor_pos + (time.monotonic() - self.anchor_t)

    def update(self, reported, playing):
        t = time.monotonic()
        current = self.now()
        if current is not None and playing != self.playing:  # play/pause: freeze or resume
            self.anchor_pos, self.anchor_t = current, t
        self.playing = playing
        if reported is None:
            return
        if self.anchor_pos is None:
            self.anchor_pos, self.anchor_t = reported, t
        elif reported != self.last_reported and abs(reported - self.now()) > 0.3:
            self.anchor_pos, self.anchor_t = reported, t
        self.last_reported = reported
