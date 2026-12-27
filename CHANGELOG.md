# Changelog

## Unreleased

- Russian (Cyrillic) letters in the big font, including Ё and Й, and syllable counting for
  Cyrillic words so the line timing follows the singing.

## 0.1.0 - 2026-11-30

First release.

- Lyrics of whatever is playing through MPRIS (playerctl), word by word, in giant pixel letters.
- Per-word timing from NetEase Cloud Music when available, per-line timing from LRCLIB
  otherwise, and a `.lrc` file next to the audio file before both.
- Own song clock that smooths over players reporting the position late.
- Accented letters (Ç, Ã, É, Ü, Ñ, ¿, ...).
- `config.toml` with the command line options and colors for each part of the screen.
- `--list-players`, `--version`, live offset keys, `--debug`.
