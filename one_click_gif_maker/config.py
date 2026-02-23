"""Application settings and persistence."""

from __future__ import annotations

import json
import logging
import platform
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from .constants import APP_ID, APP_NAME

logger = logging.getLogger(__name__)

# Max number of recent GIFs to store in config
MAX_RECENT_GIFS = 5


@dataclass
class Config:
    """Application configuration and user preferences."""

    hotkey: str = "<ctrl>+<shift>+g"
    output_dir: str = str(Path.home() / "Pictures" / APP_NAME)
    fps: int = 15
    max_duration: int = 60
    quality_preset: str = "balanced"  # "quick", "balanced", "high"
    capture_cursor: bool = True
    auto_copy_clipboard: bool = True
    max_file_size_mb: int = 15
    countdown_seconds: int = 3
    filename_pattern: str = "gif_{date}_{time}"
    theme: str = "system"
    show_in_tray_on_close: bool = True
    recent_gifs: list[str] = field(default_factory=list)

    @classmethod
    def load(cls) -> Config:
        """Load configuration from disk or return defaults if missing/corrupt."""
        config_path = cls._get_config_path()
        if not config_path.exists():
            logger.info("No config file found, using defaults")
            return cls()

        try:
            with open(config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            # Filter out unknown keys to prevent dataclass init errors
            valid_keys = {k for k in cls.__dataclass_fields__}
            filtered_data = {k: v for k, v in data.items() if k in valid_keys}
            return cls(**filtered_data)
        except Exception:
            logger.exception("Failed to load config from %s, using defaults", config_path)
            return cls()

    def save(self) -> None:
        """Persist current configuration to disk."""
        config_path = self._get_config_path()
        try:
            config_path.parent.mkdir(parents=True, exist_ok=True)
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump(asdict(self), f, indent=4)
            logger.debug("Configuration saved to %s", config_path)
        except Exception:
            logger.exception("Failed to save config to %s", config_path)

    # ------------------------------------------------------------------
    # Paths & History
    # ------------------------------------------------------------------

    def get_output_dir(self) -> Path:
        """Resolve the output directory, expanding user '~' if needed."""
        return Path(self.output_dir).expanduser()

    def get_output_path(self) -> Path:
        """Generate a unique file path for the next GIF based on the pattern."""
        out_dir = self.get_output_dir()
        out_dir.mkdir(parents=True, exist_ok=True)

        now = datetime.now()
        date_str = now.strftime("%Y-%m-%d")
        time_str = now.strftime("%H-%M-%S")

        base_name = self.filename_pattern.replace("{date}", date_str).replace("{time}", time_str)
        # Ensure it ends with .gif
        if not base_name.lower().endswith(".gif"):
            base_name += ".gif"

        # Handle collisions (e.g. if generated twice in the same second)
        candidate = out_dir / base_name
        counter = 1
        while candidate.exists():
            name_without_ext = base_name[:-4]
            candidate = out_dir / f"{name_without_ext}_{counter}.gif"
            counter += 1

        return candidate

    def add_recent_gif(self, path: str | Path) -> None:
        """Add a newly saved GIF to the history and save config."""
        path_str = str(path)
        if path_str in self.recent_gifs:
            self.recent_gifs.remove(path_str)
        
        self.recent_gifs.append(path_str)
        
        # Keep only the last N items
        if len(self.recent_gifs) > MAX_RECENT_GIFS:
            self.recent_gifs = self.recent_gifs[-MAX_RECENT_GIFS:]
            
        self.save()

    # ------------------------------------------------------------------
    # OS specifics
    # ------------------------------------------------------------------

    @staticmethod
    def _get_config_path() -> Path:
        """Return the platform-specific path for the config.json file."""
        system = platform.system()
        if system == "Windows":
            base = Path.home() / "AppData" / "Roaming" / APP_ID
        elif system == "Darwin":  # macOS
            base = Path.home() / "Library" / "Application Support" / APP_ID
        else:  # Linux / Unix
            base = Path.home() / ".config" / APP_ID
        return base / "config.json"
