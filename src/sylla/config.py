"""Settings: built-in defaults < config.toml < command line options.

The file lives at $XDG_CONFIG_HOME/sylla/config.toml (usually
~/.config/sylla/config.toml); every key is optional:

    player = "spotify"   # follow only players whose name starts with this
    offset = 0.0         # seconds to shift the lyrics (positive = earlier)
    line = true          # show the whole line under the big word
    letters = 14         # letter size: a word with this many letters fits
    size = 0             # 1-12 forces a fixed letter size, 0 = automatic
    wide = 1.5           # letter shape: higher = wider, lower = taller

    [colors]             # "default", a terminal color name ("blue",
    word = "blue"        # "bright-magenta"...), 0-255 or "#rrggbb"
    line = "default"     # the rest of the line (always dimmed)
    current = "default"  # the current word in the line (reversed)
    status = "default"   # the bottom status line (always dimmed)
"""
import os
import tomllib

DEFAULTS = {"player": None, "offset": 0.0, "line": True, "letters": 14, "size": 0,
            "wide": 1.5}
COLOR_KEYS = ("word", "line", "current", "status")
NAMES = ("black", "red", "green", "yellow", "blue", "magenta", "cyan", "white")


class ConfigError(Exception):
    pass


def config_path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "sylla", "config.toml")


def color_sgr(value):
    """A color setting -> the SGR parameters that set it as the foreground
    ("" for the terminal's default)."""
    v = str(value).strip().lower()
    if v in ("", "default"):
        return ""
    if v.startswith("bright-") and v[7:] in NAMES:
        return str(90 + NAMES.index(v[7:]))
    if v in NAMES:
        return str(30 + NAMES.index(v))
    if v.isdigit() and int(v) <= 255:
        return f"38;5;{int(v)}"
    if len(v) == 7 and v[0] == "#":
        try:
            r, g, b = (int(v[i:i + 2], 16) for i in (1, 3, 5))
        except ValueError:
            pass
        else:
            return f"38;2;{r};{g};{b}"
    raise ConfigError(f"unknown color {value!r} (use default, a name like blue or "
                      "bright-blue, 0-255 or #rrggbb)")


def check(key, value):
    """Validates one top-level setting from the file."""
    def number(lo, hi):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= value <= hi:
            raise ConfigError(f"{key} must be a number from {lo} to {hi}")
        return value

    if key == "player":
        if not isinstance(value, str):
            raise ConfigError("player must be a string")
        return value or None
    if key == "line":
        if not isinstance(value, bool):
            raise ConfigError("line must be true or false")
        return value
    if key == "offset":
        return float(number(-60, 60))
    if key == "letters":
        return int(number(1, 100))
    if key == "size":
        return int(number(0, 12))
    if key == "wide":
        return float(number(0.1, 10))
    raise ConfigError(f"unknown setting {key!r}")


def load(path):
    """Reads a config file. Returns (settings, colors); a missing file is
    the same as an empty one. Raises ConfigError on bad content."""
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    except FileNotFoundError:
        return {}, {}
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise ConfigError(str(e)) from e
    colors = data.pop("colors", {})
    if not isinstance(colors, dict):
        raise ConfigError("colors must be a table ([colors])")
    settings = {k: check(k, v) for k, v in data.items()}
    for k, v in colors.items():
        if k not in COLOR_KEYS:
            raise ConfigError(f"unknown color {k!r} in [colors] (use {', '.join(COLOR_KEYS)})")
        try:
            color_sgr(v)  # validate now, not in the middle of drawing
        except ConfigError as e:
            raise ConfigError(f"colors.{k}: {e}") from None
    return settings, colors


def resolve(args, settings, colors):
    """Fills every option the command line left unset (None) from the file,
    then from the defaults, and adds args.colors: key -> SGR parameters."""
    for key, default in DEFAULTS.items():
        if getattr(args, key, None) is None:
            setattr(args, key, settings.get(key, default))
    args.size = args.size or None  # 0 = automatic
    args.colors = {k: color_sgr(colors.get(k, "default")) for k in COLOR_KEYS}
    return args
