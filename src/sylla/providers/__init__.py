"""Places the lyrics come from.

A provider is a module with a NAME and a `find(query)` function that returns
LRC text (with per-word <mm:ss> tags when it has them), or None when it has
nothing for the song. It may raise net.Offline when its server can't be
reached. Providers are tried in the order of `lyrics.PROVIDERS`."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Query:
    artist: str        # as the player reports them
    title: str
    length: float      # seconds, 0 when unknown
    clean_artist: str  # without "VEVO", "- Topic"...
    clean_title: str   # without "(Official Video)"...
    pairs: tuple       # (artist, track) guesses, best first
    url: str = ""      # what is playing (file:// for local files)
