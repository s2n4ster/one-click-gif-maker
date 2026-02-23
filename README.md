# one-click-gif-maker

Desktop utility for quick screen GIF capture with a global hotkey.

The flow is simple:

1. Press hotkey
2. Select screen area
3. Confirm (Enter or double-click)
4. Countdown
5. Recording starts
6. GIF is encoded in background, saved, and copied to clipboard

No ffmpeg. No ImageMagick. No external CLI tools.

## What It Does

- Global hotkey trigger (`<ctrl>+<shift>+g` by default)
- Multi-monitor region selection overlay
- Adjustable selection with handles
- Keyboard fine-tuning (Arrow / Shift+Arrow)
- 3-2-1 countdown before recording
- Floating control bar during recording (pause/resume, stop, cancel)
- Background GIF encoding (UI stays responsive)
- Encoding progress in floating bar
- Toast notification with preview and quick actions
- Auto-copy final GIF to clipboard

## Stack

- Python 3.11+
- PyQt6
- mss
- Pillow
- pynput

## Dependencies

- `PyQt6>=6.7`
- `mss>=9.0.1`
- `Pillow>=10.4.0`
- `pynput>=1.7.7`

## Quick Start (Windows)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Run

```powershell
python main.py
```

Alternative package entrypoint:

```powershell
pip install .
one-click-gif-maker
```

## Default Settings

Current defaults are defined in `one_click_gif_maker/config.py`:

- Hotkey: `<ctrl>+<shift>+g`
- FPS: `15`
- Max recording duration: `60s`
- Countdown: `3s`
- Capture cursor: `true`
- Auto-copy to clipboard: `true`
- Quality preset: `balanced`
- Output folder: `~/Pictures/SnapGIF`

## Project Layout

- `main.py` - app launcher
- `one_click_gif_maker/app.py` - controller and flow orchestration
- `one_click_gif_maker/overlay.py` + `selection.py` - region selection UX
- `one_click_gif_maker/recorder.py` - frame capture worker
- `one_click_gif_maker/encoder.py` - background GIF encoding worker
- `one_click_gif_maker/floating_bar.py` - recording/encoding controls
- `one_click_gif_maker/notification.py` - save notification toast

## Notes

- On macOS, grant Screen Recording + Accessibility permissions.
- On Linux, behavior depends on desktop environment and tray support.
- First launch may require permission prompts for global input hooks.

## License

Private/internal by default. Add a license file before public distribution.
