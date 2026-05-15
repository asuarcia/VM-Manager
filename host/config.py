"""
Host-side configuration: persists NUC connection profiles and favorite VM configs
to %APPDATA%/VMManager/config.json on Windows.
"""
import json
import os
from pathlib import Path
from typing import Any

_CONFIG_DIR = Path(os.environ.get("APPDATA", Path.home())) / "VMManager"
_CONFIG_FILE = _CONFIG_DIR / "config.json"

DEFAULT_PROFILE = {
    "name": "Intel NUC",
    "host": "",
    "port": 22,
    "username": "",
    "key_path": str(Path.home() / ".ssh" / "id_rsa"),
    "remote_script": "/opt/vm_manager/vm_manager.py",
    "python_path": "/usr/bin/python3",
}

_DEFAULTS: dict[str, Any] = {
    "profiles": [DEFAULT_PROFILE.copy()],
    "last_profile": "Intel NUC",
    "favorites": [],
}


def load() -> dict:
    if _CONFIG_FILE.exists():
        with open(_CONFIG_FILE) as f:
            data = json.load(f)
        # Merge missing top-level keys from defaults
        for k, v in _DEFAULTS.items():
            data.setdefault(k, v)
        return data
    return {k: (v.copy() if isinstance(v, (dict, list)) else v) for k, v in _DEFAULTS.items()}


def save(config: dict) -> None:
    _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with open(_CONFIG_FILE, "w") as f:
        json.dump(config, f, indent=2)


def get_profile(config: dict, name: str) -> dict:
    for p in config.get("profiles", []):
        if p["name"] == name:
            return p
    return DEFAULT_PROFILE.copy()


def upsert_profile(config: dict, profile: dict) -> None:
    profiles = config.setdefault("profiles", [])
    for i, p in enumerate(profiles):
        if p["name"] == profile["name"]:
            profiles[i] = profile
            return
    profiles.append(profile)


def add_favorite(config: dict, name: str, vm_cfg: dict) -> None:
    config.setdefault("favorites", [])
    config["favorites"] = [f for f in config["favorites"] if f.get("name") != name]
    config["favorites"].append({"name": name, **vm_cfg})


def remove_favorite(config: dict, name: str) -> None:
    config["favorites"] = [f for f in config.get("favorites", []) if f.get("name") != name]
