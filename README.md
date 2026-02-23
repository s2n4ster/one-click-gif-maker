# one-click-gif-maker

Production-ready Python desktop app for making GIFs in one flow:

1. Press global hotkey (`Ctrl+Shift+G`)
2. Drag to select a screen region
3. Countdown `3-2-1`, then auto-record
4. Optimized GIF is saved and copied to clipboard

## Tech

- Python 3.11+
- PyQt6 (UI, overlays, tray, clipboard, notifications)
- mss (screen capture)
- Pillow (GIF encoding/optimization)
- pynput (global hotkey)

No ffmpeg, ImageMagick, tkinter, or external CLI tools.

## Dependencies (exhaustive)

- `PyQt6>=6.7`
- `mss>=9.0.1`
- `Pillow>=10.4.0`
- `pynput>=1.7.7`

## Install

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Run

```bash
python main.py
```

Or install as a package:

```bash
pip install .
one-click-gif-maker
```

## Defaults

- Hotkey: `<ctrl>+<shift>+g`
- Countdown: `3s`
- Capture duration: `4s`
- FPS: `12`
- Output folder: `~/Pictures/one-click-gif-maker`

Edit `one_click_gif_maker/config.py` to change defaults.

## Notes

- On macOS, grant Accessibility/Screen Recording permissions.
- System tray must be available in the desktop environment.
