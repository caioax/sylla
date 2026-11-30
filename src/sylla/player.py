"""Reads the media players through playerctl (MPRIS)."""
import subprocess

SEP = "\x1f"
FMT = SEP.join(["{{playerInstance}}", "{{status}}", "{{artist}}", "{{title}}",
                "{{mpris:length}}", "{{position}}", "{{xesam:url}}"])


def to_sec(v):
    """playerctl gives microseconds; empty or odd values become None."""
    v = v.strip()
    return int(v) / 1e6 if v.isdigit() else None


def parse_players(out):
    """Parses the output of `playerctl -a metadata --format FMT`."""
    players = []
    for line in out.splitlines():
        parts = line.split(SEP)
        if len(parts) != 7:
            continue
        inst, status, artist, title, length, pos, url = parts
        players.append({"instance": inst, "status": status, "artist": artist,
                        "title": title, "length": to_sec(length) or 0.0,
                        "position": to_sec(pos), "url": url})
    return players


def list_players():
    """Reads ALL players at once (each Firefox tab with media is a separate one)."""
    try:
        out = subprocess.run(["playerctl", "-a", "metadata", "--format", FMT],
                             capture_output=True, text=True, timeout=2).stdout
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return []
    return parse_players(out)


def choose_player(players, wanted, previous):
    """Prefers the one that is PLAYING; otherwise stays on the one we were following."""
    if wanted:
        players = [p for p in players if p["instance"].startswith(wanted)]
    if not players:
        return None
    playing = [p for p in players if p["status"] == "Playing"]
    for group in (playing, players):
        for p in group:
            if p["instance"] == previous:
                return p
        if group:
            return group[0]
    return None
