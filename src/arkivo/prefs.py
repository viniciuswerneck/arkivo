"""Persistência de preferências do usuário (JSON em ~/.config/arkivo)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

CONFIG_DIR = Path.home() / ".config" / "arkivo"
CONFIG_FILE = CONFIG_DIR / "config.json"

DEFAULTS: dict[str, Any] = {
    "version": 1,
    "large_icons": True,
    "visible_columns": {
        "Nome": True,
        "Tamanho": True,
        "Compactado": True,
        "Modificado": True,
        "CRC32": True,
        "Método": False,
    },
    "window_width": 1000,
    "window_height": 660,
}


def load() -> dict[str, Any]:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if CONFIG_FILE.is_file():
        try:
            data: dict[str, Any] = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            # Merge com defaults para chaves novas
            merged = dict(DEFAULTS)
            merged.update(data)
            if "visible_columns" in data:
                merged["visible_columns"] = {
                    **DEFAULTS["visible_columns"],
                    **data["visible_columns"],
                }
            return merged
        except (json.JSONDecodeError, OSError):
            pass
    return dict(DEFAULTS)


def save(prefs: dict[str, Any]) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(prefs, indent=2, ensure_ascii=False), encoding="utf-8")
