"""Where the app keeps its files, and the settings it remembers."""

import json
import logging
import os
import re
import sys
from dataclasses import asdict, dataclass, field
from logging.handlers import RotatingFileHandler
from pathlib import Path

APP_NAME = "TelegramMessageForwarder"
logger = logging.getLogger(__name__)


def data_dir() -> Path:
    """Per-user folder for the session, settings and log, outside the app folder."""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    folder = base / APP_NAME
    folder.mkdir(parents=True, exist_ok=True)
    if sys.platform != "win32":
        folder.chmod(0o700)
    return folder


@dataclass
class Settings:
    api_id: int = 0
    api_hash: str = ""
    sources: list[int] = field(default_factory=list)
    destinations: list[int] = field(default_factory=list)
    keep_author: bool = False

    @property
    def has_credentials(self) -> bool:
        return bool(self.api_id and self.api_hash)

    @classmethod
    def load(cls, path: Path) -> "Settings":
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            return cls(
                api_id=int(saved.get("api_id", 0)),
                api_hash=str(saved.get("api_hash", "")),
                sources=[int(i) for i in saved.get("sources", [])],
                destinations=[int(i) for i in saved.get("destinations", [])],
                keep_author=bool(saved.get("keep_author", False)),
            )
        except FileNotFoundError:
            return cls()
        except (OSError, ValueError, TypeError, AttributeError):
            logger.exception("Could not read %s, starting with empty settings", path)
            return cls()

    def save(self, path: Path) -> None:
        # Write to a second file first so a crash can't leave half a file behind.
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        temporary.replace(path)


def parse_credentials(api_id: str, api_hash: str) -> tuple[int, str]:
    """Check the values copied from my.telegram.org before they are used."""
    api_id, api_hash = api_id.strip(), api_hash.strip().lower()
    if not re.fullmatch(r"[0-9]{1,10}", api_id) or int(api_id) == 0:
        raise ValueError("The API ID should be a number.")
    if not re.fullmatch(r"[0-9a-f]{32}", api_hash):
        raise ValueError("The API hash should be 32 letters and numbers.")
    return int(api_id), api_hash


def setup_logging(folder: Path) -> None:
    handler = RotatingFileHandler(
        folder / "app.log", maxBytes=500_000, backupCount=1, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    logging.getLogger("telethon").setLevel(logging.WARNING)
