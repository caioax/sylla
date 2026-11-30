# sylla

Lyrics of whatever is playing, **word by word**, in **giant pixel letters** in your terminal.

> Work in progress: the first release (v0.1.0) is being prepared.

<!-- GIF goes here -->

- Works with any player that speaks MPRIS (Spotify, Firefox/YouTube, mpv, VLC, ...) through `playerctl`.
- Real per-word timing when the song has it, otherwise the words are spread over each line by syllables.
- Keeps its own clock, so browsers that report the position late don't make the lyrics stutter.
- No dependencies besides Python and `playerctl`.

## Requirements

- Linux (MPRIS)
- Python 3.11+
- [`playerctl`](https://github.com/altdesktop/playerctl)
- Internet access to fetch lyrics

## Running from source

```sh
PYTHONPATH=src python3 -m sylla
```

Options: `--player firefox`, `--offset 0.3`, `--no-line`, `--size 1-12`, `--debug` (see `--help`).
`--list-players` shows the players sylla can follow (and the names to use with `--player`).

Keys: `+`/`-` or the arrows shift the lyrics live, `0` resets the shift, `q` quits.

## Where the lyrics come from

1. **NetEase Cloud Music**: per-word timing for many songs. This is an unofficial API: it may
   change, break or be blocked in some regions; when it fails, sylla quietly moves on to the next source.
2. **[LRCLIB](https://lrclib.net)**: per-line timing.

Found lyrics are cached in `$XDG_CACHE_HOME/sylla` (usually `~/.cache/sylla`). Songs without
lyrics are not cached: sylla searches again two minutes later.

## Development

```sh
PYTHONPATH=src python3 -m unittest discover -s tests
```

Tests use only the standard library (`unittest`), like the rest of the project.

## License

[GPL-3.0-only](LICENSE)
