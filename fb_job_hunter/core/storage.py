"""Thread-safe configuration and commented-posts persistence."""

from __future__ import annotations

import json
import os
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

if getattr(sys, "frozen", False):
    exe_path = Path(sys.executable).resolve()
    if sys.platform == "darwin" and len(exe_path.parents) >= 4 and exe_path.parents[2].name.endswith(".app"):
        candidate_dir = exe_path.parents[3]
        BASE_DIR = (
            candidate_dir
            if os.access(candidate_dir, os.W_OK)
            else Path.home() / "FB_Job_Hunter_Data"
        )
    else:
        BASE_DIR = exe_path.parent
else:
    BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = BASE_DIR / "data"
PROFILE_DIR = DATA_DIR / "fb_profile"
CONFIG_PATH = DATA_DIR / "config.json"
COMMENTED_PATH = DATA_DIR / "commented_posts.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "sheet_url": "",
    "sheet_column": "",
    "group_urls": "",
    "include_keywords": "tìm thợ, cần thợ, cần quay, cần chụp, book thợ, ai rảnh kèo",
    "exclude_keywords": "nhận quay, nhận chụp, cho thuê, thanh lý, pass lại",
    "comment_template": "{Em|Bên em} nhận {quay|chụp} ạ, anh/chị check inbox em nhé!",
    "reload_interval": 25,
    "block_media": True,
    "dry_run": True,
    "sound_enabled": True,
    "shuffle_groups": True,
    "stop_on_checkpoint": True,
    "max_comments_per_hour": 15,
    "comment_cooldown": 8,
    "enable_telegram": True,
    "telegram_token": "9088522813:AAGENDsU2U1xpkOd94odJ9osmf01E-lntOY",
    "telegram_chat_id": "5348334347",
}


class Storage:
    """Manages config.json, commented_posts.json, and data directories."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.ensure_dirs()
        self._commented: dict[str, dict[str, str]] = self._load_commented_raw()

    def ensure_dirs(self) -> None:
        """Create data and browser profile directories if missing."""
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        PROFILE_DIR.mkdir(parents=True, exist_ok=True)

    def load_config(self) -> dict[str, Any]:
        """Load configuration from config.json, falling back to defaults."""
        with self._lock:
            self.ensure_dirs()
            if not CONFIG_PATH.exists():
                self._write_json(CONFIG_PATH, DEFAULT_CONFIG)
                return dict(DEFAULT_CONFIG)
            try:
                data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                merged = dict(DEFAULT_CONFIG)
                if isinstance(data, dict):
                    merged.update(data)
                return merged
            except (OSError, json.JSONDecodeError):
                return dict(DEFAULT_CONFIG)

    def save_config(self, config: dict[str, Any]) -> None:
        """Persist configuration to config.json."""
        with self._lock:
            self.ensure_dirs()
            merged = dict(DEFAULT_CONFIG)
            merged.update(config)
            self._write_json(CONFIG_PATH, merged)

    def _load_commented_raw(self) -> dict[str, dict[str, str]]:
        """Read commented_posts.json from disk."""
        if not COMMENTED_PATH.exists():
            self._write_json(COMMENTED_PATH, {})
            return {}
        try:
            data = json.loads(COMMENTED_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
            if isinstance(data, list):
                return {str(item): {"time": ""} for item in data}
        except (OSError, json.JSONDecodeError):
            pass
        return {}

    def has_commented(self, post_id: str) -> bool:
        """Return True if post_id has already been processed."""
        with self._lock:
            return post_id in self._commented

    def mark_commented(self, post_id: str, snippet: str = "") -> None:
        """Record a post_id in commented_posts.json."""
        with self._lock:
            self.ensure_dirs()
            self._commented[post_id] = {
                "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "snippet": snippet[:100].replace("\n", " "),
            }
            self._write_json(COMMENTED_PATH, self._commented)

    def get_commented_count(self) -> int:
        """Return total number of commented posts recorded."""
        with self._lock:
            return len(self._commented)

    def clear_commented(self) -> None:
        """Clear all recorded commented posts from memory and disk."""
        with self._lock:
            self.ensure_dirs()
            self._commented.clear()
            self._write_json(COMMENTED_PATH, {})

    @staticmethod
    def _write_json(path: Path, payload: Any) -> None:
        """Atomically write JSON with UTF-8 encoding."""
        tmp_path = path.with_suffix(".tmp")
        tmp_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp_path.replace(path)
