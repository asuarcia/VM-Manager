import json
from pathlib import Path

CONFIG_PATH = Path("/etc/vm_manager/config.json")

DEFAULTS = {
    "vm_base_dir": "/opt/vms",
    "template_dir": "/opt/vm_templates",
    "vmrun_path": "/usr/bin/vmrun",
    "vdiskmanager_path": "/usr/bin/vmware-vdiskmanager",
    "log_file": "/var/log/vm_manager.log",
    "python_path": "/usr/bin/python3",
}


def load_config() -> dict:
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH) as f:
            overrides = json.load(f)
        return {**DEFAULTS, **overrides}
    return DEFAULTS.copy()


def save_config(config: dict) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        json.dump(config, f, indent=2)
